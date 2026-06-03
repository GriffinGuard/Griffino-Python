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

from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Literal, TypeAlias

from .context import HandlerContext

JsonDict: TypeAlias = dict[str, Any]
HandlerResult: TypeAlias = JsonDict | None
Handler: TypeAlias = Callable[[HandlerContext], Awaitable[HandlerResult]]


@dataclass(frozen=True, slots=True)
class I18nString:
    """An internationalizable string.

    Mirrors the Go ``manifest.I18nString`` type. Serializes to
    ``{"default": ...}`` and, when ``key`` is provided, additionally emits the
    optional ``"_i18n_key"`` member.
    """

    default: str
    key: str | None = None

    def to_manifest(self) -> dict[str, str]:
        payload: dict[str, str] = {"default": self.default}
        if self.key is not None:
            payload["_i18n_key"] = self.key
        return payload


# A field that may be expressed either as a plain string (which produces the
# common ``{"default": str}`` form) or as an ``I18nString`` carrying an optional
# ``_i18n_key``.
I18nValue: TypeAlias = "str | I18nString"


def i18n(default: str, key: str | None = None) -> I18nString:
    """Construct an :class:`I18nString` with an optional ``_i18n_key``."""

    return I18nString(default=default, key=key)


def i18n_to_manifest(value: I18nValue | None) -> dict[str, str]:
    """Render an i18n value (plain string or :class:`I18nString`) for a manifest.

    A plain string (or ``None``) produces the backward-compatible
    ``{"default": ...}`` form; an :class:`I18nString` may additionally carry
    ``_i18n_key``.
    """

    if isinstance(value, I18nString):
        return value.to_manifest()
    return {"default": value or ""}


@dataclass(frozen=True, slots=True)
class CapabilitySlot:
    """A capability slot shared by provider and consumer capabilities.

    Mirrors the Go ``manifest.CapabilitySlot`` type: an ``id`` plus i18n
    ``name`` and ``description``.
    """

    id: str
    name: I18nValue
    description: I18nValue


# Backwards-compatible alias retained for existing imports/usages.
ConsumerCapabilitySlot = CapabilitySlot


@dataclass(frozen=True, slots=True)
class ProviderRegistration:
    capability_id: str
    capability_type: str
    handler: Handler
    name: I18nValue | None = None
    description: I18nValue | None = None
    standard_interface_ref: str | None = None
    input_schema_ref: str | None = None
    output_schema_ref: str | None = None
    response_topic_pattern_hint: str | None = None
    timeout_ms: int | None = None
    slots: tuple[CapabilitySlot, ...] = ()


@dataclass(frozen=True, slots=True)
class ConsumerRegistration:
    event: str
    handler: Handler


@dataclass(frozen=True, slots=True)
class ConsumerCapabilityRegistration:
    capability_id: str
    capability_type: str
    name: I18nValue
    description: I18nValue
    optional: bool
    slots: tuple[ConsumerCapabilitySlot, ...]


StatusViewType: TypeAlias = Literal["kv", "status"]


@dataclass(frozen=True, slots=True)
class StatusViewDecl:
    """A plugin status-view declaration.

    Mirrors the Go ``manifest.StatusView`` type. ``redis_key_pattern`` is
    relative to the ``plugin:{pluginId}:state:{userId}:`` prefix that the
    platform uses when reading plugin state from Redis.
    """

    view_id: str
    name: I18nValue
    type: StatusViewType
    redis_key_pattern: str


@dataclass(frozen=True, slots=True)
class ActionRegistration:
    action_id: str
    handler: Handler
    name: I18nValue
    description: I18nValue
    confirmation_required: bool = False
    confirmation_message: I18nValue | None = None
    cooldown_ms: int | None = None


@dataclass(frozen=True, slots=True)
class InvokeRequest:
    capability_type: str
    payload: JsonDict
    user_id: str
    plugin_id: str
    task_id: str | None
    slot: str | None
    timeout_ms: int


@dataclass(frozen=True, slots=True)
class DispatchRequest:
    event: str
    payload: JsonDict
    user_id: str
    plugin_id: str
    task_id: str | None
