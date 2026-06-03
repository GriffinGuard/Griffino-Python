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
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any, cast

from ..config import GriffinoConfig
from ..context import HandlerContext, context_from_message
from ..exceptions import TimeoutError, TransportError
from ..logging import get_logger
from ..models import (
    ActionRegistration,
    ConsumerRegistration,
    HandlerResult,
    ProviderRegistration,
)
from .codec import decode_json, encode_json, new_message_id
from .envelopes import (
    build_dispatch_envelope,
    build_invoke_envelope,
    build_node_result_envelope,
    build_provider_error,
)

if TYPE_CHECKING:
    from aio_pika.abc import (
        AbstractIncomingMessage,
        AbstractQueue,
        AbstractRobustChannel,
        AbstractRobustConnection,
        AbstractRobustExchange,
    )


class RabbitMQTransport:
    def __init__(self, config: GriffinoConfig) -> None:
        self._config = config
        self._logger = get_logger("transport.rabbitmq")
        self._started = False
        self._connection: AbstractRobustConnection | None = None
        self._channel: AbstractRobustChannel | None = None
        self._router_exchange: AbstractRobustExchange | None = None
        self._plugin_exchange: AbstractRobustExchange | None = None
        self._reply_queue: AbstractQueue | None = None
        self._reply_consumer_tag: str | None = None
        self._consumer_tags: list[str] = []
        self._pending_replies: dict[str, asyncio.Future[dict[str, Any]]] = {}

    @property
    def started(self) -> bool:
        return self._started

    async def start(self) -> None:
        if self._started:
            return
        try:
            import aio_pika
            from aio_pika import ExchangeType
            from aio_pika.abc import AbstractRobustChannel as RuntimeAbstractRobustChannel

            # Reconnect resilience: ``connect_robust`` yields a RobustConnection
            # whose channels (RobustChannel) and queues (RobustQueue) record their
            # declarations and consumers. On a broker reconnect aio-pika replays
            # those declarations and re-establishes every ``queue.consume(...)``
            # automatically, so the provider/event/action consumers started below
            # are restored without any explicit re-subscription on our part. The
            # only connection-scoped exception is the ``amq.rabbitmq.reply-to``
            # pseudo-queue used for ``invoke()`` replies; it is re-acquired here
            # because ``start()`` runs once per connection, and individual
            # ``invoke()`` calls are short-lived request/reply round-trips that
            # would surface a transport error if a reconnect happened mid-flight.
            self._connection = await aio_pika.connect_robust(
                host=self._config.rabbitmq_host,
                port=self._config.rabbitmq_port,
                login=self._config.rabbitmq_user,
                password=self._config.rabbitmq_password,
            )
            self._channel = cast(
                RuntimeAbstractRobustChannel,
                await self._connection.channel(),
            )
            channel = self._channel
            await channel.set_qos(prefetch_count=16)
            self._router_exchange = await channel.declare_exchange(
                self._config.router_exchange,
                type=ExchangeType.TOPIC,
                passive=True,
            )
            self._plugin_exchange = await channel.declare_exchange(
                self._config.plugin_exchange,
                type=ExchangeType.TOPIC,
                passive=True,
            )
            self._reply_queue = await channel.get_queue(
                "amq.rabbitmq.reply-to",
                ensure=False,
            )
            self._reply_consumer_tag = await self._reply_queue.consume(
                self._on_reply_message,
                no_ack=True,
            )
        except Exception as exc:
            raise TransportError("Failed to start RabbitMQ transport") from exc
        self._started = True

    async def close(self) -> None:
        if self._reply_queue is not None and self._reply_consumer_tag is not None:
            await self._reply_queue.cancel(self._reply_consumer_tag)
            self._reply_consumer_tag = None
        if self._connection is not None:
            await self._connection.close()
        for future in self._pending_replies.values():
            if not future.done():
                future.cancel()
        self._pending_replies.clear()
        self._consumer_tags.clear()
        self._reply_queue = None
        self._plugin_exchange = None
        self._router_exchange = None
        self._channel = None
        self._connection = None
        self._started = False

    async def invoke(
        self,
        *,
        capability_type: str,
        payload: dict[str, Any],
        user_id: str,
        plugin_id: str,
        task_id: str | None,
        slot: str | None,
        timeout_ms: int,
    ) -> dict[str, Any]:
        await self.start()
        if self._router_exchange is None or self._reply_queue is None:
            raise TransportError("RabbitMQ transport is not initialized")
        from aio_pika import DeliveryMode, Message

        message_id = new_message_id()
        envelope = build_invoke_envelope(
            task_id=task_id,
            msg_id=message_id,
            user_id=user_id,
            plugin_id=plugin_id,
            payload=payload,
            slot=slot,
        )
        future: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self._pending_replies[message_id] = future
        try:
            await self._router_exchange.publish(
                Message(
                    body=encode_json(envelope),
                    content_type="application/json",
                    correlation_id=message_id,
                    message_id=message_id,
                    reply_to=self._reply_queue.name,
                    expiration=timeout_ms / 1000,
                    delivery_mode=DeliveryMode.PERSISTENT,
                ),
                routing_key=(
                    f"invoke.griffino.router.{user_id}.{capability_type}.v1"
                ),
            )
            try:
                return await asyncio.wait_for(future, timeout=timeout_ms / 1000)
            except asyncio.TimeoutError as exc:
                raise TimeoutError("provider_timeout") from exc
        finally:
            self._pending_replies.pop(message_id, None)

    async def dispatch(
        self,
        *,
        event: str,
        payload: dict[str, Any],
        user_id: str,
        plugin_id: str,
        task_id: str | None,
    ) -> None:
        await self.start()
        if self._router_exchange is None:
            raise TransportError("RabbitMQ transport is not initialized")
        from aio_pika import DeliveryMode, Message

        message_id = new_message_id()
        envelope = build_dispatch_envelope(
            task_id=task_id,
            msg_id=message_id,
            user_id=user_id,
            plugin_id=plugin_id,
            event=event,
            payload=payload,
        )
        await self._router_exchange.publish(
            Message(
                body=encode_json(envelope),
                content_type="application/json",
                correlation_id=message_id,
                message_id=message_id,
                delivery_mode=DeliveryMode.PERSISTENT,
            ),
            routing_key=f"dispatch.griffino.router.{user_id}.{event}.v1",
        )

    async def start_provider_consumers(
        self,
        registrations: tuple[ProviderRegistration, ...],
        handler_runner: Callable[[Callable[[HandlerContext], Awaitable[HandlerResult]], HandlerContext], Awaitable[HandlerResult]],
    ) -> None:
        await self.start()
        if self._channel is None:
            raise TransportError("RabbitMQ transport is not initialized")
        for registration in registrations:
            queue = await self._channel.declare_queue(
                f"plugin.{self._config.plugin_id}.{registration.capability_id}",
                passive=True,
            )
            consumer_tag = await queue.consume(
                self._build_provider_consumer(registration, handler_runner)
            )
            self._consumer_tags.append(consumer_tag)

    async def start_event_consumers(
        self,
        registrations: tuple[ConsumerRegistration, ...],
        handler_runner: Callable[[Callable[[HandlerContext], Awaitable[HandlerResult]], HandlerContext], Awaitable[HandlerResult]],
    ) -> None:
        await self.start()
        if self._channel is None:
            raise TransportError("RabbitMQ transport is not initialized")
        for registration in registrations:
            event_suffix = registration.event.replace(".", "_")
            queue = await self._channel.declare_queue(
                f"plugin.{self._config.plugin_id}.consumer.{event_suffix}",
                passive=False,
                durable=True,
            )
            consumer_tag = await queue.consume(
                self._build_event_consumer(registration, handler_runner)
            )
            self._consumer_tags.append(consumer_tag)

    async def start_action_consumers(
        self,
        registrations: tuple[ActionRegistration, ...],
        handler_runner: Callable[[Callable[[HandlerContext], Awaitable[HandlerResult]], HandlerContext], Awaitable[HandlerResult]],
    ) -> None:
        if not registrations:
            return
        await self.start()
        if self._channel is None:
            raise TransportError("RabbitMQ transport is not initialized")
        # The platform provisions one durable queue ``action.{pluginId}`` bound
        # to the ``griffino.actions`` topic exchange with binding key
        # ``action.{pluginId}.#``. Declare it passively and consume it.
        queue = await self._channel.declare_queue(
            f"action.{self._config.plugin_id}",
            passive=True,
        )
        consumer_tag = await queue.consume(
            self._build_action_consumer(registrations, handler_runner)
        )
        self._consumer_tags.append(consumer_tag)

    def _build_action_consumer(
        self,
        registrations: tuple[ActionRegistration, ...],
        handler_runner: Callable[[Callable[[HandlerContext], Awaitable[HandlerResult]], HandlerContext], Awaitable[HandlerResult]],
    ) -> Callable[[AbstractIncomingMessage], Awaitable[None]]:
        by_id = {registration.action_id: registration for registration in registrations}

        async def on_message(message: AbstractIncomingMessage) -> None:
            async with message.process():
                action_id = self._action_id_from_routing_key(message.routing_key)
                registration = by_id.get(action_id) if action_id is not None else None
                if registration is None:
                    self._logger.warning(
                        "Dropped action message with unknown action id: %s (routing key %s)",
                        action_id,
                        message.routing_key,
                    )
                    return
                context = self._decode_context_message(message)
                if action_id is not None:
                    from dataclasses import replace

                    context = replace(context, action_id=action_id)
                # Actions are fire-and-forget: run the handler, no reply.
                await handler_runner(registration.handler, context)

        return on_message

    @staticmethod
    def _action_id_from_routing_key(routing_key: str | None) -> str | None:
        if not routing_key:
            return None
        # routing key: action.{pluginId}.{userId}.{actionId}.v1
        # pluginId may itself contain dots, so the actionId is the segment
        # immediately before the trailing version segment (``.v1``).
        parts = routing_key.split(".")
        if len(parts) < 5:
            return None
        return parts[-2]

    async def _on_reply_message(self, message: AbstractIncomingMessage) -> None:
        try:
            payload = decode_json(message.body)
        except Exception:
            self._logger.exception("Failed to decode reply message")
            return
        correlation_id = message.correlation_id
        if correlation_id is None:
            self._logger.warning("Dropped reply message without correlation_id")
            return
        future = self._pending_replies.get(correlation_id)
        if future is None:
            self._logger.warning(
                "Dropped reply for unknown correlation_id: %s", correlation_id
            )
            return
        if not future.done():
            future.set_result(payload)

    def _build_provider_consumer(
        self,
        registration: ProviderRegistration,
        handler_runner: Callable[[Callable[[HandlerContext], Awaitable[HandlerResult]], HandlerContext], Awaitable[HandlerResult]],
    ) -> Callable[[AbstractIncomingMessage], Awaitable[None]]:
        async def on_message(message: AbstractIncomingMessage) -> None:
            async with message.process():
                context = self._decode_context_message(message)
                # Path B (blueprint task-node): no reply_to, message carried a
                # nodeId. Signal completion by dispatching a NodeResultEnvelope.
                if message.reply_to is None and context.node_id is not None:
                    try:
                        result = await handler_runner(registration.handler, context)
                        output = result if result is not None else {}
                        await self._dispatch_node_result(
                            context=context,
                            node_id=context.node_id,
                            ok=True,
                            output=output,
                        )
                    except Exception as exc:
                        self._logger.exception(
                            "Provider handler failed for task-node %s (capability %s)",
                            context.node_id,
                            registration.capability_id,
                        )
                        await self._dispatch_node_result(
                            context=context,
                            node_id=context.node_id,
                            ok=False,
                            output={},
                            fail_reason=str(exc),
                        )
                    return
                # Path A (synchronous invoke): reply via reply_to/correlation_id.
                try:
                    result = await handler_runner(registration.handler, context)
                    response = result if result is not None else {}
                except Exception:
                    self._logger.exception(
                        "Provider handler failed for capability %s",
                        registration.capability_id,
                    )
                    response = build_provider_error("provider_execution_failed")
                await self._publish_reply(message, response)

        return on_message

    async def _dispatch_node_result(
        self,
        *,
        context: HandlerContext,
        node_id: str,
        ok: bool,
        output: dict[str, Any],
        fail_reason: str | None = None,
    ) -> None:
        if self._router_exchange is None:
            raise TransportError("RabbitMQ transport is not initialized")
        from aio_pika import DeliveryMode, Message

        message_id = new_message_id()
        envelope = build_node_result_envelope(
            task_id=context.task_id,
            msg_id=message_id,
            user_id=context.user_id,
            plugin_id=self._config.plugin_id,
            node_id=node_id,
            ok=ok,
            output=output,
            fail_reason=fail_reason,
        )
        await self._router_exchange.publish(
            Message(
                body=encode_json(envelope),
                content_type="application/json",
                correlation_id=message_id,
                message_id=message_id,
                delivery_mode=DeliveryMode.PERSISTENT,
            ),
            routing_key=(
                f"dispatch.griffino.router.{context.user_id}.node.result.v1"
            ),
        )

    def _build_event_consumer(
        self,
        registration: ConsumerRegistration,
        handler_runner: Callable[[Callable[[HandlerContext], Awaitable[HandlerResult]], HandlerContext], Awaitable[HandlerResult]],
    ) -> Callable[[AbstractIncomingMessage], Awaitable[None]]:
        async def on_message(message: AbstractIncomingMessage) -> None:
            async with message.process():
                context = self._decode_context_message(message)
                await handler_runner(registration.handler, context)

        return on_message

    def _decode_context_message(
        self, message: AbstractIncomingMessage
    ) -> HandlerContext:
        try:
            payload = decode_json(message.body)
            return context_from_message(
                payload, default_plugin_id=self._config.plugin_id
            )
        except Exception as exc:
            raise TransportError("Failed to decode incoming message") from exc

    async def _publish_reply(
        self, request: AbstractIncomingMessage, payload: dict[str, Any]
    ) -> None:
        if self._channel is None:
            raise TransportError("RabbitMQ transport is not initialized")
        if request.reply_to is None:
            self._logger.warning("Provider request did not include reply_to queue")
            return
        from aio_pika import DeliveryMode, Message

        await self._channel.default_exchange.publish(
            Message(
                body=encode_json(payload),
                content_type="application/json",
                correlation_id=request.correlation_id,
                delivery_mode=DeliveryMode.PERSISTENT,
            ),
            routing_key=request.reply_to,
        )
