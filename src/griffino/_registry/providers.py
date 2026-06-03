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
from typing import Any

from ..exceptions import ConfigurationError
from ..models import CapabilitySlot, Handler, I18nValue, ProviderRegistration


class ProviderRegistry:
    def __init__(self) -> None:
        self._by_id: dict[str, ProviderRegistration] = {}

    def register(
        self,
        capability_id: str,
        capability_type: str,
        handler: Handler,
        *,
        name: I18nValue | None = None,
        description: I18nValue | None = None,
        standard_interface_ref: str | None = None,
        input_schema_ref: str | None = None,
        output_schema_ref: str | None = None,
        response_topic_pattern_hint: str | None = None,
        timeout_ms: int | None = None,
        slots: list[dict[str, Any]] | None = None,
    ) -> ProviderRegistration:
        if capability_id in self._by_id:
            raise ConfigurationError(
                f"Provider already registered for id: {capability_id}"
            )
        if not inspect.iscoroutinefunction(handler):
            raise ConfigurationError("Provider handler must be an async function")
        registration = ProviderRegistration(
            capability_id=capability_id,
            capability_type=capability_type,
            handler=handler,
            name=name,
            description=description,
            standard_interface_ref=standard_interface_ref,
            input_schema_ref=input_schema_ref,
            output_schema_ref=output_schema_ref,
            response_topic_pattern_hint=response_topic_pattern_hint,
            timeout_ms=timeout_ms,
            slots=tuple(
                CapabilitySlot(
                    id=slot["id"],
                    name=slot["name"],
                    description=slot["description"],
                )
                for slot in (slots or [])
            ),
        )
        self._by_id[capability_id] = registration
        return registration

    def all(self) -> tuple[ProviderRegistration, ...]:
        return tuple(self._by_id.values())

    def find_by_type(self, capability_type: str) -> ProviderRegistration | None:
        for registration in self._by_id.values():
            if registration.capability_type == capability_type:
                return registration
        return None
