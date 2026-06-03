# Copyright (c) 2024-2026 MorCherlf
#
# Licensed under the MIT License. You may not use this file except in compliance
# with the License. You may obtain a copy of the License at:
#
#     https://opensource.org/licenses/MIT
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
from typing import Any

import pytest

from griffino._transport.codec import encode_json
from griffino._transport.envelopes import build_node_result_envelope
from griffino._transport.rabbitmq import RabbitMQTransport
from griffino.config import GriffinoConfig
from griffino.context import HandlerContext, context_from_message
from griffino.models import ConsumerRegistration, ProviderRegistration


def _config() -> GriffinoConfig:
    return GriffinoConfig(
        rabbitmq_host="localhost",
        rabbitmq_port=5672,
        rabbitmq_user="griffino.plugin.demo",
        rabbitmq_password="secret",
        plugin_id="demo.plugin",
        user_id="user_001",
    )


# ── context_from_message ──────────────────────────────────────────────────


def test_context_falls_back_to_default_plugin_id() -> None:
    context = context_from_message(
        {
            "userId": "user_001",
            "msgId": "msg_123",
            "event": "task.completed",
            "payload": {"value": 1},
        },
        default_plugin_id="demo.plugin",
    )

    assert context.plugin_id == "demo.plugin"
    assert context.payload == {"value": 1}
    assert context.node_id is None


def test_context_message_plugin_id_takes_precedence() -> None:
    context = context_from_message(
        {
            "userId": "user_001",
            "pluginId": "caller.plugin",
            "msgId": "msg_123",
            "payload": {},
        },
        default_plugin_id="demo.plugin",
    )

    assert context.plugin_id == "caller.plugin"


def test_context_missing_plugin_id_without_default_raises() -> None:
    with pytest.raises(ValueError):
        context_from_message({"userId": "user_001", "msgId": "msg_123"})


def test_context_task_node_uses_context_when_no_payload() -> None:
    context = context_from_message(
        {
            "taskId": "task_1",
            "userId": "user_001",
            "msgId": "msg_123",
            "nodeId": "node_2",
            "context": {"acc": 5},
        },
        default_plugin_id="demo.plugin",
    )

    assert context.node_id == "node_2"
    assert context.node_context == {"acc": 5}
    # Non-first node has no payload -> defaults to empty dict for Path A parity.
    assert context.payload == {}


# ── build_node_result_envelope ────────────────────────────────────────────


def test_node_result_envelope_success() -> None:
    envelope = build_node_result_envelope(
        task_id="task_1",
        msg_id="msg_1",
        user_id="user_001",
        plugin_id="demo.plugin",
        node_id="node_2",
        ok=True,
        output={"sum": 10},
    )

    assert envelope == {
        "taskId": "task_1",
        "msgId": "msg_1",
        "userId": "user_001",
        "pluginId": "demo.plugin",
        "nodeId": "node_2",
        "ok": True,
        "output": {"sum": 10},
    }
    assert "failReason" not in envelope


def test_node_result_envelope_failure_includes_reason() -> None:
    envelope = build_node_result_envelope(
        task_id="task_1",
        msg_id="msg_1",
        user_id="user_001",
        plugin_id="demo.plugin",
        node_id="node_2",
        ok=False,
        output={},
        fail_reason="boom",
    )

    assert envelope["ok"] is False
    assert envelope["failReason"] == "boom"


# ── dual-mode provider consumer ───────────────────────────────────────────


class _FakeExchange:
    def __init__(self) -> None:
        self.published: list[tuple[bytes, str]] = []

    async def publish(self, message: Any, routing_key: str) -> None:
        self.published.append((message.body, routing_key))


class _FakeIncomingMessage:
    def __init__(self, body: bytes, *, reply_to: str | None) -> None:
        self.body = body
        self.reply_to = reply_to
        self.correlation_id = "corr_1"

    @asynccontextmanager
    async def process(self) -> Any:
        yield


async def _passthrough_runner(handler: Any, context: HandlerContext) -> Any:
    return await handler(context)


def _make_transport() -> RabbitMQTransport:
    transport = RabbitMQTransport(_config())
    transport._router_exchange = _FakeExchange()  # type: ignore[assignment]
    return transport


class _FakeQueue:
    async def consume(self, _callback: Any) -> str:
        return "consumer-tag"


class _FakeChannel:
    def __init__(self) -> None:
        self.declared: list[tuple[str, dict[str, Any]]] = []

    async def declare_queue(self, name: str, **kwargs: Any) -> _FakeQueue:
        self.declared.append((name, kwargs))
        return _FakeQueue()


def test_event_consumer_queue_uses_underscores_and_is_durable() -> None:
    async def scenario() -> None:
        transport = RabbitMQTransport(_config())
        transport._started = True
        channel = _FakeChannel()
        transport._channel = channel  # type: ignore[assignment]

        async def handler(_ctx: HandlerContext) -> None:
            return None

        registration = ConsumerRegistration(event="task.completed", handler=handler)
        await transport.start_event_consumers((registration,), _passthrough_runner)

        assert len(channel.declared) == 1
        name, kwargs = channel.declared[0]
        assert name == "plugin.demo.plugin.consumer.task_completed"
        assert kwargs["passive"] is False
        assert kwargs["durable"] is True

    asyncio.run(scenario())


def test_task_node_dispatches_node_result_on_success() -> None:
    async def scenario() -> None:
        transport = _make_transport()
        exchange = transport._router_exchange
        assert isinstance(exchange, _FakeExchange)

        async def handler(ctx: HandlerContext) -> dict[str, Any]:
            assert ctx.node_context is not None
            return {"sum": ctx.node_context["acc"] + 1}

        registration = ProviderRegistration(
            capability_id="cap",
            capability_type="ai.chat.model",
            handler=handler,
        )
        consumer = transport._build_provider_consumer(
            registration, _passthrough_runner
        )

        body = encode_json(
            {
                "taskId": "task_1",
                "userId": "user_001",
                "msgId": "msg_1",
                "nodeId": "node_2",
                "context": {"acc": 9},
            }
        )
        await consumer(_FakeIncomingMessage(body, reply_to=None))  # type: ignore[arg-type]

        assert len(exchange.published) == 1
        raw, routing_key = exchange.published[0]
        assert routing_key == "dispatch.griffino.router.user_001.node.result.v1"
        payload = json.loads(raw)
        assert payload["ok"] is True
        assert payload["nodeId"] == "node_2"
        assert payload["pluginId"] == "demo.plugin"
        assert payload["output"] == {"sum": 10}
        assert "failReason" not in payload

    asyncio.run(scenario())


def test_task_node_dispatches_failure_on_exception() -> None:
    async def scenario() -> None:
        transport = _make_transport()
        exchange = transport._router_exchange
        assert isinstance(exchange, _FakeExchange)

        async def handler(_ctx: HandlerContext) -> dict[str, Any]:
            raise RuntimeError("handler exploded")

        registration = ProviderRegistration(
            capability_id="cap",
            capability_type="ai.chat.model",
            handler=handler,
        )
        consumer = transport._build_provider_consumer(
            registration, _passthrough_runner
        )

        body = encode_json(
            {
                "taskId": "task_1",
                "userId": "user_001",
                "msgId": "msg_1",
                "nodeId": "node_2",
                "context": {},
            }
        )
        await consumer(_FakeIncomingMessage(body, reply_to=None))  # type: ignore[arg-type]

        assert len(exchange.published) == 1
        payload = json.loads(exchange.published[0][0])
        assert payload["ok"] is False
        assert payload["output"] == {}
        assert payload["failReason"] == "handler exploded"

    asyncio.run(scenario())
