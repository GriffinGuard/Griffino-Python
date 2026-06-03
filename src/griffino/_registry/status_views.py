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

from ..exceptions import ConfigurationError
from ..models import I18nValue, StatusViewDecl, StatusViewType


class StatusViewRegistry:
    def __init__(self) -> None:
        self._by_id: dict[str, StatusViewDecl] = {}

    def register(
        self,
        *,
        view_id: str,
        name: I18nValue,
        type: StatusViewType,
        redis_key_pattern: str,
    ) -> StatusViewDecl:
        if view_id in self._by_id:
            raise ConfigurationError(
                f"Status view already registered for id: {view_id}"
            )
        declaration = StatusViewDecl(
            view_id=view_id,
            name=name,
            type=type,
            redis_key_pattern=redis_key_pattern,
        )
        self._by_id[view_id] = declaration
        return declaration

    def all(self) -> tuple[StatusViewDecl, ...]:
        return tuple(self._by_id.values())
