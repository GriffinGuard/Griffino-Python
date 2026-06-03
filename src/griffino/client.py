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

from dataclasses import MISSING
from contextvars import ContextVar
import inspect
from typing import Any, Callable

from ._registry import (
    ActionRegistry,
    ConsumerCapabilityRegistry,
    ConsumerRegistry,
    ProviderRegistry,
    StatusViewRegistry,
)
from ._transport import RabbitMQTransport
from .config import GriffinoConfig
from .context import HandlerContext
from .declarative import get_config_model_definition
from .exceptions import CapabilityError, ConfigurationError, SlotNotConfiguredError, TimeoutError
from .generator import (
    PluginMetadata,
    PluginInternationalization,
    PluginPermission,
    generate_boot_yaml_data,
    generate_config_data,
    generate_manifest_data,
)
from .lifecycle import ClientLifecycle
from .logging import get_logger
from .models import Handler, HandlerResult, I18nValue, StatusViewType
from .redis_store import RedisUserConfigStore
from .state import RedisStateStore


_current_context: ContextVar[HandlerContext | None] = ContextVar(
    "griffino_current_context", default=None
)


class GriffinoClient:
    def __init__(
        self,
        *,
        id: str | None = None,
        name: I18nValue | None = None,
        version: str | None = None,
        description: I18nValue | None = None,
        main_service_id: str | None = None,
        author: str | None = None,
        license: str | None = None,
        site: str | None = None,
        main_system_version: str | None = None,
        required_plugins: tuple[str, ...] | None = None,
        permissions_requested: tuple[PluginPermission, ...] | None = None,
        tutorial: str | None = None,
        internationalization: PluginInternationalization | None = None,
        manifest_schema: str | None = None,
        boot_config_schema: str | None = None,
        user_config_schema: str | None = None,
        config: GriffinoConfig | None = None,
        transport: RabbitMQTransport | None = None,
        user_config_store: RedisUserConfigStore | None = None,
        state_store: RedisStateStore | None = None,
    ) -> None:
        metadata_id = id
        if config is None:
            try:
                self.config = GriffinoConfig.from_env()
            except ConfigurationError:
                if metadata_id is None:
                    raise
                self.config = GriffinoConfig.placeholder(plugin_id=metadata_id)
        else:
            self.config = config
        self._logger = get_logger("client")
        metadata_id = metadata_id or self.config.plugin_id
        self._providers = ProviderRegistry()
        self._consumers = ConsumerRegistry()
        self._consumer_capabilities = ConsumerCapabilityRegistry()
        self._actions = ActionRegistry()
        self._status_views = StatusViewRegistry()
        self._transport = transport or RabbitMQTransport(self.config)
        self._lifecycle = ClientLifecycle()
        self.metadata = PluginMetadata(
            id=metadata_id,
            name=name or metadata_id,
            version=version or "0.1.0",
            description=description,
            main_service_id=main_service_id,
            author=author,
            license=license,
            site=site,
            main_system_version=main_system_version,
            required_plugins=required_plugins or (),
            permissions_requested=permissions_requested or (),
            tutorial=tutorial,
            internationalization=internationalization,
            manifest_schema=manifest_schema,
            boot_config_schema=boot_config_schema,
            user_config_schema=user_config_schema,
        )
        self._boot_config_model: type[Any] | None = None
        self._user_config_model: type[Any] | None = None
        self._user_config_loader: Callable[[type[Any], str], Any] | None = None
        self._user_config_store = user_config_store or RedisUserConfigStore.from_env(
            plugin_id=metadata_id
        )
        self._state_store = state_store or RedisStateStore.from_env(
            plugin_id=metadata_id
        )

    def provider(
        self,
        *,
        id: str,
        type: str,
        name: I18nValue | None = None,
        description: I18nValue | None = None,
        standard_interface_ref: str | None = None,
        input_schema_ref: str | None = None,
        output_schema_ref: str | None = None,
        response_topic_pattern_hint: str | None = None,
        timeout_ms: int | None = None,
        slots: list[dict[str, Any]] | None = None,
    ) -> Callable[[Handler], Handler]:
        def decorator(handler: Handler) -> Handler:
            self._providers.register(
                id,
                type,
                handler,
                name=name,
                description=description,
                standard_interface_ref=standard_interface_ref,
                input_schema_ref=input_schema_ref,
                output_schema_ref=output_schema_ref,
                response_topic_pattern_hint=response_topic_pattern_hint,
                timeout_ms=timeout_ms,
                slots=slots,
            )
            return handler

        return decorator

    def consumer(self, *, event: str) -> Callable[[Handler], Handler]:
        def decorator(handler: Handler) -> Handler:
            self._consumers.register(event, handler)
            return handler

        return decorator

    def consumer_capability(
        self,
        *,
        id: str,
        type: str,
        name: str,
        description: str,
        optional: bool,
        slots: list[dict[str, str]] | None = None,
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
            self._consumer_capabilities.register(
                capability_id=id,
                capability_type=type,
                name=name,
                description=description,
                optional=optional,
                slots=slots,
            )
            return func

        return decorator

    def action(
        self,
        *,
        id: str,
        name: I18nValue,
        description: I18nValue,
        confirmation_required: bool = False,
        confirmation_message: I18nValue | None = None,
        cooldown_ms: int | None = None,
    ) -> Callable[[Handler], Handler]:
        def decorator(handler: Handler) -> Handler:
            self._actions.register(
                action_id=id,
                handler=handler,
                name=name,
                description=description,
                confirmation_required=confirmation_required,
                confirmation_message=confirmation_message,
                cooldown_ms=cooldown_ms,
            )
            return handler

        return decorator

    def status_view(
        self,
        *,
        id: str,
        name: I18nValue,
        type: StatusViewType,
        redis_key_pattern: str,
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
            self._status_views.register(
                view_id=id,
                name=name,
                type=type,
                redis_key_pattern=redis_key_pattern,
            )
            return func

        return decorator

    def declare_status_view(
        self,
        *,
        id: str,
        name: I18nValue,
        type: StatusViewType,
        redis_key_pattern: str,
    ) -> None:
        self._status_views.register(
            view_id=id,
            name=name,
            type=type,
            redis_key_pattern=redis_key_pattern,
        )

    async def set_state(
        self, *, key: str, value: str, user_id: str | None = None
    ) -> None:
        if self._state_store is None:
            raise ConfigurationError(
                "Status state store is not configured; set REDIS_URL or REDIS_HOST "
                "(or pass state_store=) to enable plugin state writes"
            )
        resolved_user_id = self._resolve_user_id(user_id)
        await self._state_store.set_state(
            user_id=resolved_user_id, key=key, value=value
        )

    def register_boot_config(self, model_cls: type[Any]) -> type[Any]:
        definition = get_config_model_definition(model_cls)
        if definition.kind != "boot":
            raise ConfigurationError("register_boot_config expects a @boot_config model")
        self._boot_config_model = model_cls
        return model_cls

    def register_user_config(self, model_cls: type[Any]) -> type[Any]:
        definition = get_config_model_definition(model_cls)
        if definition.kind != "user":
            raise ConfigurationError("register_user_config expects a @user_config model")
        self._user_config_model = model_cls
        return model_cls

    async def get_boot_config(self, model_cls: type[Any]) -> Any:
        self.register_boot_config(model_cls)
        return self._instantiate_boot_config(model_cls)

    async def get_user_config(
        self, model_cls: type[Any], *, user_id: str | None = None
    ) -> Any:
        self.register_user_config(model_cls)
        resolved_user_id = self._resolve_user_id(user_id)
        if self._user_config_loader is None:
            if self._user_config_store is None:
                raise ConfigurationError(
                    "User config loader is not configured yet; Redis-backed loading is not set up"
                )
            loaded = await self._user_config_store.get_values(user_id=resolved_user_id)
        else:
            loaded = self._user_config_loader(model_cls, resolved_user_id)
            if inspect.isawaitable(loaded):
                loaded = await loaded
        if isinstance(loaded, model_cls):
            return loaded
        if isinstance(loaded, dict):
            return self._instantiate_config_model(model_cls, loaded)
        return loaded

    def set_user_config_loader(
        self, loader: Callable[[type[Any], str], Any]
    ) -> None:
        self._user_config_loader = loader

    def generate_manifest_data(self) -> dict[str, Any]:
        return generate_manifest_data(
            metadata=self.metadata,
            providers=self.providers,
            consumer_capabilities=self.consumer_capabilities,
            actions=self.actions,
            boot_config_cls=self.boot_config_model,
            user_config_cls=self.user_config_model,
            status_views=self.status_views,
        )

    def generate_boot_config_data(self) -> dict[str, Any]:
        if self._boot_config_model is None:
            raise ConfigurationError("No @boot_config model is registered")
        return generate_config_data(self._boot_config_model, metadata=self.metadata)

    def generate_user_config_data(self) -> dict[str, Any]:
        if self._user_config_model is None:
            raise ConfigurationError("No @user_config model is registered")
        return generate_config_data(self._user_config_model, metadata=self.metadata)

    def generate_boot_yaml_data(self) -> dict[str, Any]:
        if self._boot_config_model is None:
            raise ConfigurationError("No @boot_config model is registered")
        return generate_boot_yaml_data(
            metadata=self.metadata, boot_config_cls=self._boot_config_model
        )

    async def start(self) -> None:
        if self._lifecycle.started and not self._lifecycle.closed:
            return
        await self._transport.start()
        await self._transport.start_provider_consumers(
            self._providers.all(), self._run_handler
        )
        await self._transport.start_event_consumers(
            self._consumers.all(), self._run_handler
        )
        await self._transport.start_action_consumers(
            self._actions.all(), self._run_handler
        )
        self._lifecycle.mark_started()

    async def wait_closed(self) -> None:
        await self._lifecycle.wait_closed()

    async def close(self) -> None:
        if self._lifecycle.closed:
            return
        await self._transport.close()
        if self._user_config_store is not None:
            await self._user_config_store.aclose()
        if self._state_store is not None:
            await self._state_store.aclose()
        self._lifecycle.mark_closed()

    async def run(self) -> None:
        await self.start()
        await self.wait_closed()

    async def invoke(
        self,
        *,
        type: str,
        payload: dict[str, Any],
        slot: str | None = None,
        user_id: str | None = None,
        task_id: str | None = None,
        timeout_ms: int | None = None,
    ) -> dict[str, Any]:
        resolved_user_id = self._resolve_user_id(user_id)
        resolved_task_id = self._resolve_task_id(task_id)
        effective_timeout_ms = self._resolve_invoke_timeout_ms(type, timeout_ms)
        response = await self._transport.invoke(
            capability_type=type,
            payload=payload,
            user_id=resolved_user_id,
            plugin_id=self.config.plugin_id,
            task_id=resolved_task_id,
            slot=slot,
            timeout_ms=effective_timeout_ms,
        )
        self._raise_mapped_error(response)
        return response

    # The platform router enforces a fixed provider reply timeout of 60s
    # (../Griffino/internal/router/router.go:40 ``providerReplyTimeout``). When
    # the client derives its per-invoke timeout from the config default we keep
    # it strictly below that ceiling so the client times out coherently rather
    # than racing the platform's own timeout.
    _PLATFORM_PROVIDER_REPLY_TIMEOUT_MS = 60_000
    _PLATFORM_TIMEOUT_MARGIN_MS = 1_000

    def _resolve_invoke_timeout_ms(
        self, capability_type: str, explicit_timeout_ms: int | None
    ) -> int:
        # Precedence: explicit caller timeout > matching provider capability's
        # declared timeout_ms > config.invoke_timeout_ms (capped below the
        # platform ceiling).
        if explicit_timeout_ms is not None:
            return explicit_timeout_ms
        registration = self._providers.find_by_type(capability_type)
        if registration is not None and registration.timeout_ms is not None:
            return registration.timeout_ms
        ceiling = (
            self._PLATFORM_PROVIDER_REPLY_TIMEOUT_MS - self._PLATFORM_TIMEOUT_MARGIN_MS
        )
        return min(self.config.invoke_timeout_ms, ceiling)

    async def dispatch(
        self,
        *,
        event: str,
        payload: dict[str, Any],
        user_id: str | None = None,
        task_id: str | None = None,
    ) -> None:
        resolved_user_id = self._resolve_user_id(user_id)
        resolved_task_id = self._resolve_task_id(task_id)
        await self._transport.dispatch(
            event=event,
            payload=payload,
            user_id=resolved_user_id,
            plugin_id=self.config.plugin_id,
            task_id=resolved_task_id,
        )

    def _resolve_user_id(self, explicit_user_id: str | None) -> str:
        if explicit_user_id is not None:
            return explicit_user_id
        current_context = _current_context.get()
        if current_context is not None:
            return current_context.user_id
        if self.config.user_id is not None:
            return self.config.user_id
        raise ConfigurationError(
            "user_id is required when no handler context or GRIFFINO_USER_ID is available"
        )

    def _resolve_task_id(self, explicit_task_id: str | None) -> str | None:
        if explicit_task_id is not None:
            return explicit_task_id
        current_context = _current_context.get()
        if current_context is not None:
            return current_context.task_id
        return None

    @staticmethod
    def _raise_mapped_error(response: dict[str, Any]) -> None:
        error = response.get("error")
        if not isinstance(error, str):
            return
        if error == "slot_not_configured":
            raise SlotNotConfiguredError(error)
        if error == "provider_timeout":
            raise TimeoutError(error)
        if error in {"all_providers_failed", "unknown_capability"}:
            raise CapabilityError(error)
        raise CapabilityError(error)

    async def _run_handler(
        self, handler: Handler, context: HandlerContext
    ) -> HandlerResult:
        token = _current_context.set(context)
        try:
            return await handler(context)
        finally:
            _current_context.reset(token)

    def _instantiate_boot_config(self, model_cls: type[Any]) -> Any:
        definition = get_config_model_definition(model_cls)
        raw_values: dict[str, Any] = {}
        for field_definition in definition.fields:
            raw_value = self._read_env_value(field_definition.spec.key)
            if self._is_missing_config_value(raw_value):
                if field_definition.spec.default is not MISSING:
                    raw_values[field_definition.attribute_name] = field_definition.spec.default
                    continue
                if field_definition.spec.optional:
                    raw_values[field_definition.attribute_name] = None
                    continue
                raise ConfigurationError(
                    f"Missing required boot config environment variable: {field_definition.spec.key}"
                )
            raw_values[field_definition.attribute_name] = raw_value
        return self._instantiate_config_model(model_cls, raw_values)

    def _instantiate_config_model(
        self, model_cls: type[Any], raw_values: dict[str, Any]
    ) -> Any:
        definition = get_config_model_definition(model_cls)
        values: dict[str, Any] = {}
        for field_definition in definition.fields:
            if field_definition.attribute_name in raw_values:
                raw_value = raw_values[field_definition.attribute_name]
            else:
                raw_value = raw_values.get(field_definition.spec.key)
            if self._is_missing_config_value(raw_value):
                if field_definition.spec.default is not MISSING:
                    values[field_definition.attribute_name] = field_definition.spec.default
                    continue
                if field_definition.spec.optional:
                    values[field_definition.attribute_name] = None
                    continue
                raise ConfigurationError(
                    f"Missing required config value for field: {field_definition.attribute_name}"
                )
            if isinstance(raw_value, field_definition.annotation):
                values[field_definition.attribute_name] = raw_value
            else:
                values[field_definition.attribute_name] = self._convert_config_value(
                    str(raw_value), field_definition.annotation
                )
        return model_cls(**values)

    @staticmethod
    def _read_env_value(key: str) -> str | None:
        import os

        return os.getenv(key)

    @staticmethod
    def _is_missing_config_value(value: Any) -> bool:
        if value is None:
            return True
        if isinstance(value, str):
            return value.strip() == ""
        return False

    @staticmethod
    def _convert_config_value(value: str, annotation: type[Any]) -> Any:
        if annotation is str:
            return value
        if annotation is int:
            return int(value)
        if annotation is float:
            return float(value)
        if annotation is bool:
            lowered = value.strip().lower()
            if lowered in {"1", "true", "yes", "on"}:
                return True
            if lowered in {"0", "false", "no", "off"}:
                return False
            raise ConfigurationError(f"Cannot parse boolean value from {value!r}")
        return value

    @property
    def providers(self) -> tuple[Any, ...]:
        return self._providers.all()

    @property
    def consumer_capabilities(self) -> tuple[Any, ...]:
        return self._consumer_capabilities.all()

    @property
    def actions(self) -> tuple[Any, ...]:
        return self._actions.all()

    @property
    def status_views(self) -> tuple[Any, ...]:
        return self._status_views.all()

    @property
    def boot_config_model(self) -> type[Any] | None:
        return self._boot_config_model

    @property
    def user_config_model(self) -> type[Any] | None:
        return self._user_config_model
