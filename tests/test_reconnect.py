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

"""Reconnect-resilience expectations for the RabbitMQ transport.

The transport relies on ``aio_pika.connect_robust``: RobustChannel/RobustQueue
record their declarations and consumers and replay them after a broker
reconnect, so consumers are re-established automatically. These tests pin the
SDK-side contract that the transport retains a queue reference and a consumer
tag per started consumer (the handles aio-pika uses to restore them), and that
those handles survive a simulated reconnect of the underlying robust objects.
"""

from __future__ import annotations

import asyncio
from typing import Any

from griffino._transport.rabbitmq import RabbitMQTransport
from griffino.config import GriffinoConfig
from griffino.context import HandlerContext
from griffino.models import (
    ActionRegistration,
    ConsumerRegistration,
    ProviderRegistration,
)


def _config() -> GriffinoConfig:
    return GriffinoConfig(
        rabbitmq_host="localhost",
        rabbitmq_port=5672,
        rabbitmq_user="griffino.plugin.demo",
        rabbitmq_password="secret",
        plugin_id="demo.plugin",
        user_id="user_001",
    )


class _FakeRobustQueue:
    """Mimics aio-pika RobustQueue: remembers the consumer callback so it can be
    "replayed" the way the real robust queue does after a reconnect."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.callback: Any = None
        self.consume_calls = 0

    async def consume(self, callback: Any) -> str:
        self.callback = callback
        self.consume_calls += 1
        return f"tag::{self.name}"

    async def replay_after_reconnect(self) -> None:
        # aio-pika re-issues the recorded consume on the restored channel.
        assert self.callback is not None
        await self.consume(self.callback)


class _FakeRobustChannel:
    def __init__(self) -> None:
        self.queues: dict[str, _FakeRobustQueue] = {}

    async def declare_queue(self, name: str, **_kwargs: Any) -> _FakeRobustQueue:
        queue = self.queues.get(name)
        if queue is None:
            queue = _FakeRobustQueue(name)
            self.queues[name] = queue
        return queue


async def _passthrough_runner(handler: Any, context: HandlerContext) -> Any:
    return await handler(context)


async def _noop_handler(_ctx: HandlerContext) -> None:
    return None


def test_consumer_tags_and_queues_retained_and_survive_reconnect() -> None:
    async def scenario() -> None:
        transport = RabbitMQTransport(_config())
        transport._started = True
        channel = _FakeRobustChannel()
        transport._channel = channel  # type: ignore[assignment]

        provider = ProviderRegistration(
            capability_id="ai_chat_model",
            capability_type="ai.chat.model",
            handler=_noop_handler,
        )
        consumer = ConsumerRegistration(event="task.completed", handler=_noop_handler)
        action = ActionRegistration(
            action_id="restart",
            handler=_noop_handler,
            name="Restart",
            description="d",
        )

        await transport.start_provider_consumers((provider,), _passthrough_runner)
        await transport.start_event_consumers((consumer,), _passthrough_runner)
        await transport.start_action_consumers((action,), _passthrough_runner)

        # One consumer tag retained per started consumer (the handle aio-pika
        # uses to restore consumption on reconnect).
        assert transport._consumer_tags == [
            "tag::plugin.demo.plugin.ai_chat_model",
            "tag::plugin.demo.plugin.consumer.task_completed",
            "tag::action.demo.plugin",
        ]
        assert set(channel.queues) == {
            "plugin.demo.plugin.ai_chat_model",
            "plugin.demo.plugin.consumer.task_completed",
            "action.demo.plugin",
        }
        for queue in channel.queues.values():
            assert queue.consume_calls == 1

        # Simulate aio-pika replaying recorded consumers after a reconnect: the
        # same callbacks are re-issued without the SDK having to re-subscribe.
        for queue in channel.queues.values():
            await queue.replay_after_reconnect()
            assert queue.consume_calls == 2

    asyncio.run(scenario())
