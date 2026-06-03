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
from typing import Any

import pytest

from griffino import GriffinoClient
from griffino._transport.codec import encode_json
from griffino._transport.rabbitmq import RabbitMQTransport
from griffino.config import GriffinoConfig
from griffino.context import HandlerContext
from griffino.exceptions import ConfigurationError
from griffino.models import ActionRegistration, i18n


async def _action_handler(_ctx: HandlerContext) -> None:
    return None


def _config() -> GriffinoConfig:
    return GriffinoConfig(
        rabbitmq_host="localhost",
        rabbitmq_port=5672,
        rabbitmq_user="griffino.plugin.demo",
        rabbitmq_password="secret",
        plugin_id="demo.plugin",
        user_id="user_001",
    )


# ── registration ──────────────────────────────────────────────────────────


def test_action_registration(config, transport) -> None:
    client = GriffinoClient(config=config, transport=transport)

    decorated = client.action(
        id="restart",
        name="Restart",
        description="Restart the service",
    )(_action_handler)

    assert decorated is _action_handler
    assert len(client.actions) == 1
    assert client.actions[0].action_id == "restart"


def test_duplicate_action_id_raises(config, transport) -> None:
    client = GriffinoClient(config=config, transport=transport)
    client.action(id="restart", name="Restart", description="d")(_action_handler)

    with pytest.raises(ConfigurationError):
        client.action(id="restart", name="Again", description="d")(_action_handler)


def test_action_handler_must_be_async(config, transport) -> None:
    client = GriffinoClient(config=config, transport=transport)

    with pytest.raises(ConfigurationError):
        client.action(id="sync", name="n", description="d")(lambda _ctx: None)


# ── manifest emission ─────────────────────────────────────────────────────


def test_manifest_emits_actions_minimal(config, transport) -> None:
    client = GriffinoClient(id="demo.plugin", config=config, transport=transport)
    client.action(id="restart", name="Restart", description="Restart it")(
        _action_handler
    )

    manifest = client.generate_manifest_data()

    assert manifest["actions"] == [
        {
            "id": "restart",
            "name": {"default": "Restart"},
            "description": {"default": "Restart it"},
            "confirmation": {"required": False},
        }
    ]
    # cooldownMs and confirmation.message omitted when not set.
    assert "cooldownMs" not in manifest["actions"][0]
    assert "message" not in manifest["actions"][0]["confirmation"]


def test_manifest_emits_actions_full(config, transport) -> None:
    client = GriffinoClient(id="demo.plugin", config=config, transport=transport)
    client.action(
        id="purge",
        name=i18n("Purge", key="actions.purge.name"),
        description="Purge everything",
        confirmation_required=True,
        confirmation_message="Are you sure?",
        cooldown_ms=5000,
    )(_action_handler)

    action = client.generate_manifest_data()["actions"][0]

    assert action == {
        "id": "purge",
        "name": {"default": "Purge", "_i18n_key": "actions.purge.name"},
        "description": {"default": "Purge everything"},
        "confirmation": {"required": True, "message": {"default": "Are you sure?"}},
        "cooldownMs": 5000,
    }


def test_manifest_omits_actions_when_none(config, transport) -> None:
    client = GriffinoClient(id="demo.plugin", config=config, transport=transport)

    assert "actions" not in client.generate_manifest_data()


# ── start wiring ──────────────────────────────────────────────────────────


def test_start_passes_actions_to_transport(config, transport) -> None:
    async def scenario() -> None:
        client = GriffinoClient(config=config, transport=transport)
        client.action(id="restart", name="Restart", description="d")(_action_handler)
        await client.start()
        assert len(transport.action_registrations) == 1
        assert transport.action_registrations[0].action_id == "restart"

    asyncio.run(scenario())


# ── transport consumer ────────────────────────────────────────────────────


class _FakeIncomingMessage:
    def __init__(self, body: bytes, *, routing_key: str | None) -> None:
        self.body = body
        self.routing_key = routing_key
        self.reply_to = None
        self.correlation_id = "corr_1"

    @asynccontextmanager
    async def process(self) -> Any:
        yield


class _FakeQueue:
    def __init__(self) -> None:
        self.callback: Any = None

    async def consume(self, callback: Any) -> str:
        self.callback = callback
        return "action-consumer-tag"


class _FakeChannel:
    def __init__(self) -> None:
        self.declared: list[tuple[str, dict[str, Any]]] = []
        self.queue = _FakeQueue()

    async def declare_queue(self, name: str, **kwargs: Any) -> _FakeQueue:
        self.declared.append((name, kwargs))
        return self.queue


async def _passthrough_runner(handler: Any, context: HandlerContext) -> Any:
    return await handler(context)


def test_action_consumer_declares_passive_queue_and_runs_handler() -> None:
    async def scenario() -> None:
        transport = RabbitMQTransport(_config())
        transport._started = True
        channel = _FakeChannel()
        transport._channel = channel  # type: ignore[assignment]

        seen: list[HandlerContext] = []

        async def handler(ctx: HandlerContext) -> None:
            seen.append(ctx)
            return None

        registration = ActionRegistration(
            action_id="restart",
            handler=handler,
            name="Restart",
            description="d",
        )
        await transport.start_action_consumers((registration,), _passthrough_runner)

        # Queue declared passively as action.{pluginId}.
        assert len(channel.declared) == 1
        name, kwargs = channel.declared[0]
        assert name == "action.demo.plugin"
        assert kwargs["passive"] is True
        assert transport._consumer_tags == ["action-consumer-tag"]

        body = encode_json(
            {
                "userId": "user_001",
                "msgId": "msg_1",
                "payload": {"foo": "bar"},
            }
        )
        message = _FakeIncomingMessage(
            body, routing_key="action.demo.plugin.user_001.restart.v1"
        )
        await channel.queue.callback(message)

        assert len(seen) == 1
        assert seen[0].action_id == "restart"
        assert seen[0].payload == {"foo": "bar"}

    asyncio.run(scenario())


def test_action_consumer_drops_unknown_action_id() -> None:
    async def scenario() -> None:
        transport = RabbitMQTransport(_config())
        transport._started = True
        channel = _FakeChannel()
        transport._channel = channel  # type: ignore[assignment]

        calls: list[HandlerContext] = []

        async def handler(ctx: HandlerContext) -> None:
            calls.append(ctx)

        registration = ActionRegistration(
            action_id="restart", handler=handler, name="Restart", description="d"
        )
        await transport.start_action_consumers((registration,), _passthrough_runner)

        body = encode_json({"userId": "user_001", "msgId": "msg_1", "payload": {}})
        message = _FakeIncomingMessage(
            body, routing_key="action.demo.plugin.user_001.unknown.v1"
        )
        await channel.queue.callback(message)

        assert calls == []

    asyncio.run(scenario())


def test_start_action_consumers_noop_when_empty() -> None:
    async def scenario() -> None:
        transport = RabbitMQTransport(_config())
        transport._started = True
        channel = _FakeChannel()
        transport._channel = channel  # type: ignore[assignment]

        await transport.start_action_consumers((), _passthrough_runner)

        assert channel.declared == []
        assert transport._consumer_tags == []

    asyncio.run(scenario())
