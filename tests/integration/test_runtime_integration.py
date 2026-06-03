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
import os
from typing import Any

import pytest

from griffino import Field, GriffinoClient, user_config
from griffino.config import GriffinoConfig
from griffino.redis_store import RedisUserConfigStore


def _integration_enabled() -> bool:
    return os.getenv("GRIFFINO_RUN_INTEGRATION_TESTS") == "1"


def _rabbitmq_config() -> dict[str, Any]:
    return {
        "host": os.getenv("TEST_RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("TEST_RABBITMQ_PORT", "5672")),
        "login": os.getenv("TEST_RABBITMQ_USER", "guest"),
        "password": os.getenv("TEST_RABBITMQ_PASSWORD", "guest"),
    }


def _redis_url() -> str:
    return os.getenv("TEST_REDIS_URL", "redis://localhost:6379/0")


async def _declare_runtime_exchanges(channel: Any) -> None:
    from aio_pika import ExchangeType

    await channel.declare_exchange("griffino.router", ExchangeType.TOPIC, durable=True)
    await channel.declare_exchange("griffino.plugins", ExchangeType.TOPIC, durable=True)


async def _get_next_message(queue: Any, *, timeout: float) -> Any:
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        message = await queue.get(fail=False)
        if message is not None:
            return message
        if asyncio.get_running_loop().time() >= deadline:
            raise TimeoutError("Timed out waiting for RabbitMQ message")
        await asyncio.sleep(0.05)


pytestmark = pytest.mark.skipif(
    not _integration_enabled(),
    reason="Set GRIFFINO_RUN_INTEGRATION_TESTS=1 to run integration tests",
)


@user_config
class IntegrationUserConfig:
    preferred_model: str = Field(
        key="PREFERRED_MODEL",
        type="options",
        name="Preferred Model",
        description="Model",
        optional=True,
        default="demo",
        values=[{"value": "demo", "display": "Demo"}],
    )


def test_dispatch_roundtrip() -> None:
    async def scenario() -> None:
        import aio_pika
        from aio_pika import ExchangeType

        connection = await aio_pika.connect_robust(**_rabbitmq_config())
        async with connection:
            channel = await connection.channel()
            await _declare_runtime_exchanges(channel)
            exchange = await channel.declare_exchange(
                "griffino.router", ExchangeType.TOPIC, durable=True
            )
            queue = await channel.declare_queue(auto_delete=True)
            await queue.bind(exchange, routing_key="dispatch.griffino.router.user_001.media.video_link.v1")

            client = GriffinoClient(
                config=GriffinoConfig(
                    rabbitmq_host=_rabbitmq_config()["host"],
                    rabbitmq_port=_rabbitmq_config()["port"],
                    rabbitmq_user=_rabbitmq_config()["login"],
                    rabbitmq_password=_rabbitmq_config()["password"],
                    plugin_id="com.example.integration",
                    user_id="user_001",
                ),
            )

            await client.dispatch(
                event="media.video_link",
                payload={"url": "https://example.com/video.mp4"},
            )

            incoming = await queue.get(timeout=5)
            async with incoming.process():
                body = incoming.body.decode("utf-8")
                assert '"event":"media.video_link"' in body
                assert '"pluginId":"com.example.integration"' in body

            await client.close()

    asyncio.run(scenario())


def test_invoke_roundtrip() -> None:
    async def scenario() -> None:
        import aio_pika
        from aio_pika import ExchangeType, Message

        connection = await aio_pika.connect_robust(**_rabbitmq_config())
        async with connection:
            channel = await connection.channel()
            await _declare_runtime_exchanges(channel)
            exchange = await channel.declare_exchange(
                "griffino.router", ExchangeType.TOPIC, durable=True
            )
            queue = await channel.declare_queue(auto_delete=True)
            await queue.bind(
                exchange,
                routing_key="invoke.griffino.router.user_001.ai.chat.model.v1",
            )

            async def replier() -> None:
                message = await _get_next_message(queue, timeout=5)
                async with message.process():
                    await channel.default_exchange.publish(
                        Message(
                            body=b'{"content":"ok"}',
                            correlation_id=message.correlation_id,
                            content_type="application/json",
                        ),
                        routing_key=message.reply_to or "",
                    )

            task = asyncio.create_task(replier())
            client = GriffinoClient(
                config=GriffinoConfig(
                    rabbitmq_host=_rabbitmq_config()["host"],
                    rabbitmq_port=_rabbitmq_config()["port"],
                    rabbitmq_user=_rabbitmq_config()["login"],
                    rabbitmq_password=_rabbitmq_config()["password"],
                    plugin_id="com.example.integration",
                    user_id="user_001",
                ),
            )

            result = await client.invoke(
                type="ai.chat.model",
                payload={"messages": [{"role": "user", "content": "hello"}]},
            )

            assert result == {"content": "ok"}
            await task
            await client.close()

    asyncio.run(scenario())


def test_redis_user_config_roundtrip() -> None:
    async def scenario() -> None:
        import json
        import redis.asyncio as redis

        redis_client = redis.from_url(_redis_url(), decode_responses=True)
        key = "user:user_001:plugin:com.example.integration:config"
        await redis_client.set(
            key,
            json.dumps({"PREFERRED_MODEL": "deepseek-chat"}),
        )
        try:
            client = GriffinoClient(
                id="com.example.integration",
                version="1.0.0",
                name="Integration Plugin",
                user_config_store=RedisUserConfigStore(
                    plugin_id="com.example.integration",
                    redis_client=redis_client,
                ),
            )
            user_cfg = await client.get_user_config(
                IntegrationUserConfig, user_id="user_001"
            )
            assert user_cfg.preferred_model == "deepseek-chat"
            await client.close()
        finally:
            await redis_client.delete(key)
            await redis_client.aclose()

    asyncio.run(scenario())


def test_provider_consumer_roundtrip() -> None:
    async def scenario() -> None:
        import aio_pika
        from aio_pika import Message

        connection = await aio_pika.connect_robust(**_rabbitmq_config())
        async with connection:
            channel = await connection.channel()
            await _declare_runtime_exchanges(channel)
            provider_queue = await channel.declare_queue(
                "plugin.com.example.integration.ai_chat_model",
                durable=False,
                auto_delete=True,
            )
            reply_queue = await channel.declare_queue(auto_delete=True)

            client = GriffinoClient(
                config=GriffinoConfig(
                    rabbitmq_host=_rabbitmq_config()["host"],
                    rabbitmq_port=_rabbitmq_config()["port"],
                    rabbitmq_user=_rabbitmq_config()["login"],
                    rabbitmq_password=_rabbitmq_config()["password"],
                    plugin_id="com.example.integration",
                    user_id="user_001",
                ),
            )

            @client.provider(id="ai_chat_model", type="ai.chat.model")
            async def handle_chat(ctx):
                return {"content": ctx.payload["messages"][0]["content"]}

            await client.start()

            await channel.default_exchange.publish(
                Message(
                    body=(
                        b'{"taskId":"task_123","msgId":"msg_123","userId":"user_001",'
                        b'"pluginId":"caller.plugin","payload":{"messages":[{"role":"user","content":"hello"}]}}'
                    ),
                    content_type="application/json",
                    correlation_id="msg_123",
                    reply_to=reply_queue.name,
                ),
                routing_key=provider_queue.name,
            )

            incoming = await _get_next_message(reply_queue, timeout=5)
            async with incoming.process():
                assert incoming.correlation_id == "msg_123"
                assert incoming.body.decode("utf-8") == '{"content":"hello"}'

            await client.close()

    asyncio.run(scenario())


def test_event_consumer_roundtrip() -> None:
    async def scenario() -> None:
        import aio_pika
        from aio_pika import Message

        connection = await aio_pika.connect_robust(**_rabbitmq_config())
        async with connection:
            channel = await connection.channel()
            await _declare_runtime_exchanges(channel)
            # The SDK declares the consumer queue with the event name's dots
            # replaced by underscores, durable. Match that exact name (durable)
            # so publishing directly to it reaches the SDK consumer.
            event_queue = await channel.declare_queue(
                "plugin.com.example.integration.consumer.task_completed",
                durable=True,
            )

            received: dict[str, str] = {}
            consumed = asyncio.Event()

            client = GriffinoClient(
                config=GriffinoConfig(
                    rabbitmq_host=_rabbitmq_config()["host"],
                    rabbitmq_port=_rabbitmq_config()["port"],
                    rabbitmq_user=_rabbitmq_config()["login"],
                    rabbitmq_password=_rabbitmq_config()["password"],
                    plugin_id="com.example.integration",
                    user_id="user_001",
                ),
            )

            @client.consumer(event="task.completed")
            async def on_completed(ctx):
                received["task_id"] = ctx.task_id or ""
                received["message"] = ctx.payload["message"]
                consumed.set()

            await client.start()

            await channel.default_exchange.publish(
                Message(
                    body=(
                        b'{"taskId":"task_456","msgId":"msg_456","userId":"user_001",'
                        b'"pluginId":"griffino.system","payload":{"message":"done"}}'
                    ),
                    content_type="application/json",
                ),
                routing_key=event_queue.name,
            )

            await asyncio.wait_for(consumed.wait(), timeout=5)
            assert received == {"task_id": "task_456", "message": "done"}

            await client.close()
            await event_queue.delete(if_unused=False, if_empty=False)

    asyncio.run(scenario())


def test_task_node_dispatch_roundtrip() -> None:
    """Path B: a task-node message (no reply_to, carries nodeId) drives the
    provider handler and dispatches a NodeResultEnvelope to the router."""

    async def scenario() -> None:
        import json

        import aio_pika
        from aio_pika import ExchangeType, Message

        connection = await aio_pika.connect_robust(**_rabbitmq_config())
        async with connection:
            channel = await connection.channel()
            await _declare_runtime_exchanges(channel)
            router_exchange = await channel.declare_exchange(
                "griffino.router", ExchangeType.TOPIC, durable=True
            )
            provider_queue = await channel.declare_queue(
                "plugin.com.example.integration.ai_chat_model",
                durable=False,
                auto_delete=True,
            )
            # Capture the dispatched NodeResultEnvelope.
            result_queue = await channel.declare_queue(auto_delete=True)
            await result_queue.bind(
                router_exchange,
                routing_key="dispatch.griffino.router.user_001.node.result.v1",
            )

            client = GriffinoClient(
                config=GriffinoConfig(
                    rabbitmq_host=_rabbitmq_config()["host"],
                    rabbitmq_port=_rabbitmq_config()["port"],
                    rabbitmq_user=_rabbitmq_config()["login"],
                    rabbitmq_password=_rabbitmq_config()["password"],
                    plugin_id="com.example.integration",
                    user_id="user_001",
                ),
            )

            @client.provider(id="ai_chat_model", type="ai.chat.model")
            async def handle_node(ctx):
                assert ctx.node_id == "node_1"
                # Task-node messages carry their input under ``context``.
                assert ctx.node_context is not None
                return {"content": ctx.node_context["text"]}

            await client.start()

            await channel.default_exchange.publish(
                Message(
                    body=(
                        b'{"taskId":"task_node","msgId":"msg_node","userId":"user_001",'
                        b'"nodeId":"node_1","context":{"text":"hi"}}'
                    ),
                    content_type="application/json",
                    message_id="msg_node",
                ),
                routing_key=provider_queue.name,
            )

            incoming = await _get_next_message(result_queue, timeout=5)
            async with incoming.process():
                envelope = json.loads(incoming.body.decode("utf-8"))
                assert envelope["taskId"] == "task_node"
                assert envelope["userId"] == "user_001"
                assert envelope["pluginId"] == "com.example.integration"
                assert envelope["nodeId"] == "node_1"
                assert envelope["ok"] is True
                assert envelope["output"] == {"content": "hi"}

            await client.close()

    asyncio.run(scenario())


def test_consumer_callback_roundtrip() -> None:
    """A message published with key ``plugin.{pluginId}.consumer.{event}`` is
    delivered to the durable SDK-declared consumer queue."""

    async def scenario() -> None:
        import aio_pika
        from aio_pika import ExchangeType, Message

        connection = await aio_pika.connect_robust(**_rabbitmq_config())
        async with connection:
            channel = await connection.channel()
            await _declare_runtime_exchanges(channel)
            plugins_exchange = await channel.declare_exchange(
                "griffino.plugins", ExchangeType.TOPIC, durable=True
            )

            received: dict[str, str] = {}
            consumed = asyncio.Event()

            client = GriffinoClient(
                config=GriffinoConfig(
                    rabbitmq_host=_rabbitmq_config()["host"],
                    rabbitmq_port=_rabbitmq_config()["port"],
                    rabbitmq_user=_rabbitmq_config()["login"],
                    rabbitmq_password=_rabbitmq_config()["password"],
                    plugin_id="com.example.integration",
                    user_id="user_001",
                ),
            )

            @client.consumer(event="task.completed")
            async def on_completed(ctx):
                received["message"] = ctx.payload["message"]
                consumed.set()

            await client.start()

            # The SDK declares ``plugin.{pluginId}.consumer.task_completed``
            # (durable). Bind it to the plugin exchange so the routed message
            # reaches it, then publish.
            queue_name = "plugin.com.example.integration.consumer.task_completed"
            routing_key = "plugin.com.example.integration.consumer.task.completed"
            queue = await channel.declare_queue(queue_name, durable=True)
            await queue.bind(plugins_exchange, routing_key=routing_key)

            await plugins_exchange.publish(
                Message(
                    body=(
                        b'{"taskId":"task_c","msgId":"msg_c","userId":"user_001",'
                        b'"pluginId":"griffino.system","payload":{"message":"done"}}'
                    ),
                    content_type="application/json",
                ),
                routing_key=routing_key,
            )

            await asyncio.wait_for(consumed.wait(), timeout=5)
            assert received == {"message": "done"}

            await client.close()
            await queue.delete(if_unused=False, if_empty=False)

    asyncio.run(scenario())


def test_action_roundtrip() -> None:
    """A message on ``griffino.actions`` with key
    ``action.{pluginId}.{userId}.{actionId}.v1`` runs the ``@action`` handler."""

    async def scenario() -> None:
        import aio_pika
        from aio_pika import ExchangeType, Message

        connection = await aio_pika.connect_robust(**_rabbitmq_config())
        async with connection:
            channel = await connection.channel()
            await _declare_runtime_exchanges(channel)
            actions_exchange = await channel.declare_exchange(
                "griffino.actions", ExchangeType.TOPIC, durable=True
            )
            # The platform provisions ``action.{pluginId}`` bound with
            # ``action.{pluginId}.#``; provision it here for the test.
            action_queue = await channel.declare_queue(
                "action.com.example.integration", durable=True
            )
            await action_queue.bind(
                actions_exchange, routing_key="action.com.example.integration.#"
            )

            received: dict[str, str] = {}
            consumed = asyncio.Event()

            client = GriffinoClient(
                config=GriffinoConfig(
                    rabbitmq_host=_rabbitmq_config()["host"],
                    rabbitmq_port=_rabbitmq_config()["port"],
                    rabbitmq_user=_rabbitmq_config()["login"],
                    rabbitmq_password=_rabbitmq_config()["password"],
                    plugin_id="com.example.integration",
                    user_id="user_001",
                ),
            )

            @client.action(id="restart", name="Restart", description="Restart it")
            async def on_restart(ctx):
                received["action_id"] = ctx.action_id or ""
                received["user_id"] = ctx.user_id
                consumed.set()

            await client.start()

            await actions_exchange.publish(
                Message(
                    body=(
                        b'{"taskId":"task_a","msgId":"msg_a","userId":"user_001",'
                        b'"pluginId":"griffino.system","payload":{}}'
                    ),
                    content_type="application/json",
                ),
                routing_key="action.com.example.integration.user_001.restart.v1",
            )

            await asyncio.wait_for(consumed.wait(), timeout=5)
            assert received == {"action_id": "restart", "user_id": "user_001"}

            await client.close()
            await action_queue.delete(if_unused=False, if_empty=False)

    asyncio.run(scenario())


def test_status_view_set_state_roundtrip() -> None:
    """``client.set_state`` writes the Redis key the platform reads for
    status views: ``plugin:{pluginId}:state:{userId}:{key}``."""

    async def scenario() -> None:
        import redis.asyncio as redis

        from griffino.state import RedisStateStore

        redis_client = redis.from_url(_redis_url(), decode_responses=True)
        key = "plugin:com.example.integration:state:user_001:progress"
        try:
            client = GriffinoClient(
                id="com.example.integration",
                version="1.0.0",
                name="Integration Plugin",
                state_store=RedisStateStore(
                    plugin_id="com.example.integration",
                    redis_client=redis_client,
                ),
            )
            await client.set_state(key="progress", value="42", user_id="user_001")
            stored = await redis_client.get(key)
            assert stored == "42"
            await client.close()
        finally:
            await redis_client.delete(key)
            await redis_client.aclose()

    asyncio.run(scenario())
