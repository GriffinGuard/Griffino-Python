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
from ..models import ActionRegistration, Handler, I18nValue


class ActionRegistry:
    def __init__(self) -> None:
        self._by_id: dict[str, ActionRegistration] = {}

    def register(
        self,
        *,
        action_id: str,
        handler: Handler,
        name: I18nValue,
        description: I18nValue,
        confirmation_required: bool = False,
        confirmation_message: I18nValue | None = None,
        cooldown_ms: int | None = None,
    ) -> ActionRegistration:
        if action_id in self._by_id:
            raise ConfigurationError(f"Action already registered for id: {action_id}")
        if not inspect.iscoroutinefunction(handler):
            raise ConfigurationError("Action handler must be an async function")
        registration = ActionRegistration(
            action_id=action_id,
            handler=handler,
            name=name,
            description=description,
            confirmation_required=confirmation_required,
            confirmation_message=confirmation_message,
            cooldown_ms=cooldown_ms,
        )
        self._by_id[action_id] = registration
        return registration

    def all(self) -> tuple[ActionRegistration, ...]:
        return tuple(self._by_id.values())
