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

import inspect

from ..exceptions import ConfigurationError
from ..models import (
    ConsumerCapabilityRegistration,
    ConsumerCapabilitySlot,
    ConsumerRegistration,
    Handler,
)


class ConsumerRegistry:
    def __init__(self) -> None:
        self._by_event: dict[str, ConsumerRegistration] = {}

    def register(self, event: str, handler: Handler) -> ConsumerRegistration:
        if event in self._by_event:
            raise ConfigurationError(f"Consumer already registered for event: {event}")
        if not inspect.iscoroutinefunction(handler):
            raise ConfigurationError("Consumer handler must be an async function")
        registration = ConsumerRegistration(event=event, handler=handler)
        self._by_event[event] = registration
        return registration

    def all(self) -> tuple[ConsumerRegistration, ...]:
        return tuple(self._by_event.values())


class ConsumerCapabilityRegistry:
    def __init__(self) -> None:
        self._by_id: dict[str, ConsumerCapabilityRegistration] = {}

    def register(
        self,
        *,
        capability_id: str,
        capability_type: str,
        name: str,
        description: str,
        optional: bool,
        slots: list[dict[str, str]] | None,
    ) -> ConsumerCapabilityRegistration:
        if capability_id in self._by_id:
            raise ConfigurationError(
                f"Consumer capability already registered for id: {capability_id}"
            )
        registration = ConsumerCapabilityRegistration(
            capability_id=capability_id,
            capability_type=capability_type,
            name=name,
            description=description,
            optional=optional,
            slots=tuple(
                ConsumerCapabilitySlot(
                    id=slot["id"],
                    name=slot["name"],
                    description=slot["description"],
                )
                for slot in (slots or [])
            ),
        )
        self._by_id[capability_id] = registration
        return registration

    def all(self) -> tuple[ConsumerCapabilityRegistration, ...]:
        return tuple(self._by_id.values())
