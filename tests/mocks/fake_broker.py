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

from collections.abc import Awaitable, Callable
from typing import Any

from griffino._transport.rabbitmq import RabbitMQTransport
from griffino.config import GriffinoConfig
from griffino.context import HandlerContext
from griffino.models import (
    ActionRegistration,
    ConsumerRegistration,
    HandlerResult,
    ProviderRegistration,
)


class FakeBrokerTransport(RabbitMQTransport):
    def __init__(self, config: GriffinoConfig) -> None:
        super().__init__(config)
        self.invoke_response: dict[str, Any] = {}
        self.last_invoke: dict[str, Any] | None = None
        self.last_dispatch: dict[str, Any] | None = None
        self.action_registrations: tuple[ActionRegistration, ...] = ()

    async def start(self) -> None:
        self._started = True

    async def close(self) -> None:
        self._started = False

    async def start_provider_consumers(
        self,
        registrations: tuple[ProviderRegistration, ...],
        handler_runner: Callable[[Callable[[HandlerContext], Awaitable[HandlerResult]], HandlerContext], Awaitable[HandlerResult]],
    ) -> None:
        _ = registrations
        _ = handler_runner
        await self.start()

    async def start_event_consumers(
        self,
        registrations: tuple[ConsumerRegistration, ...],
        handler_runner: Callable[[Callable[[HandlerContext], Awaitable[HandlerResult]], HandlerContext], Awaitable[HandlerResult]],
    ) -> None:
        _ = registrations
        _ = handler_runner
        await self.start()

    async def start_action_consumers(
        self,
        registrations: tuple[ActionRegistration, ...],
        handler_runner: Callable[[Callable[[HandlerContext], Awaitable[HandlerResult]], HandlerContext], Awaitable[HandlerResult]],
    ) -> None:
        _ = handler_runner
        self.action_registrations = registrations
        await self.start()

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
        self.last_invoke = {
            "capability_type": capability_type,
            "payload": payload,
            "user_id": user_id,
            "plugin_id": plugin_id,
            "task_id": task_id,
            "slot": slot,
            "timeout_ms": timeout_ms,
        }
        return self.invoke_response

    async def dispatch(
        self,
        *,
        event: str,
        payload: dict[str, Any],
        user_id: str,
        plugin_id: str,
        task_id: str | None,
    ) -> None:
        self.last_dispatch = {
            "event": event,
            "payload": payload,
            "user_id": user_id,
            "plugin_id": plugin_id,
            "task_id": task_id,
        }
