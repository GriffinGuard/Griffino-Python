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

from dataclasses import MISSING, dataclass
import json
import os
from pathlib import Path
from typing import Any

from .declarative import ConfigModelDefinition, get_config_model_definition
from .exceptions import ConfigurationError
from .models import (
    ActionRegistration,
    ConsumerCapabilityRegistration,
    I18nValue,
    ProviderRegistration,
    StatusViewDecl,
    i18n_to_manifest,
)

# Environment variable that overrides where the Griffino-Schemas repository
# lives when validating ``standardInterfaceRef`` values.
SCHEMAS_PATH_ENV = "GRIFFINO_SCHEMAS_PATH"


SYSTEM_ENVIRONMENT_VARIABLES = (
    "RABBITMQ_HOST={{system.rabbitmq.host}}",
    "RABBITMQ_PORT={{system.rabbitmq.port}}",
    "RABBITMQ_USER={{system.rabbitmq.user}}",
    "RABBITMQ_PASSWORD={{system.rabbitmq.password}}",
    "REDIS_HOST={{system.redis.host}}",
    "REDIS_PORT={{system.redis.port}}",
    "REDIS_USER={{system.redis.user}}",
    "REDIS_PASSWORD={{system.redis.password}}",
)
SYSTEM_ENVIRONMENT_VARIABLE_KEYS = frozenset(
    environment_variable.split("=", 1)[0]
    for environment_variable in SYSTEM_ENVIRONMENT_VARIABLES
)


@dataclass(frozen=True, slots=True)
class PluginPermission:
    name: str
    description: I18nValue
    optional: bool = False


@dataclass(frozen=True, slots=True)
class PluginInternationalization:
    default_language: str
    supported_languages: tuple[str, ...]
    localization_files: dict[str, str]


@dataclass(frozen=True, slots=True)
class PluginDependencyInfo:
    main_system_version: str | None = None
    required_plugins: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PluginMetadata:
    id: str
    name: I18nValue
    version: str
    description: I18nValue | None = None
    main_service_id: str | None = None
    author: str | None = None
    license: str | None = None
    site: str | None = None
    main_system_version: str | None = None
    required_plugins: tuple[str, ...] = ()
    permissions_requested: tuple[PluginPermission, ...] = ()
    tutorial: str | None = None
    internationalization: PluginInternationalization | None = None
    manifest_schema: str | None = None
    boot_config_schema: str | None = None
    user_config_schema: str | None = None


def i18n_default(value: I18nValue | None) -> str:
    """Return the plain default text of an i18n value (for config files)."""

    return i18n_to_manifest(value)["default"]


def _slots_to_manifest(slots: Any) -> list[dict[str, Any]]:
    return [
        {
            "id": slot.id,
            "name": i18n_to_manifest(slot.name),
            "description": i18n_to_manifest(slot.description),
        }
        for slot in slots
    ]


def resolve_schemas_path(base_path: str | Path | None = None) -> Path | None:
    """Locate the Griffino-Schemas repository for interface-ref validation.

    Resolution order: explicit ``base_path`` argument, then the
    ``GRIFFINO_SCHEMAS_PATH`` environment variable, then the sibling
    ``../Griffino-Schemas`` directory relative to this SDK repo. Returns
    ``None`` when no candidate exists on disk (validation is best-effort).
    """

    if base_path is not None:
        candidate = Path(base_path)
        return candidate if candidate.is_dir() else None
    env_value = os.environ.get(SCHEMAS_PATH_ENV)
    if env_value:
        candidate = Path(env_value)
        return candidate if candidate.is_dir() else None
    # generator.py lives at <repo>/src/griffino/generator.py.
    repo_root = Path(__file__).resolve().parents[2]
    sibling = repo_root.parent / "Griffino-Schemas"
    return sibling if sibling.is_dir() else None


def _interface_ref_to_segments(ref: str) -> list[str]:
    """Normalize a standardInterfaceRef into ``[domain, ..., version]`` path
    segments. Accepts the slash form ``ai/chat/v1.0.0`` as well as the
    dotted ``griffino.interfaces.ai.chat@1.0.0`` form."""

    cleaned = ref.strip()
    if "@" in cleaned and "/" not in cleaned:
        name_part, version_part = cleaned.rsplit("@", 1)
        segments = [
            segment
            for segment in name_part.split(".")
            if segment and segment not in ("griffino", "interfaces")
        ]
        version = version_part if version_part.startswith("v") else f"v{version_part}"
        segments.append(version)
        return segments
    return [segment for segment in cleaned.split("/") if segment]


def validate_standard_interface_ref(
    ref: str, *, base_path: str | Path | None = None
) -> None:
    """Best-effort validation of a ``standardInterfaceRef``.

    The ref must resolve to ``interfaces/{domain}/{name}/{version}/`` under the
    schemas repository, containing ``request.json`` and ``response.json``. If
    the schemas repo cannot be located on disk, validation is skipped silently.
    Raises :class:`ConfigurationError` for a located-but-invalid ref.
    """

    schemas_path = resolve_schemas_path(base_path)
    if schemas_path is None:
        return
    interfaces_root = schemas_path / "interfaces"
    if not interfaces_root.is_dir():
        return
    segments = _interface_ref_to_segments(ref)
    interface_dir = interfaces_root.joinpath(*segments) if segments else interfaces_root
    if not interface_dir.is_dir() or not (
        (interface_dir / "request.json").is_file()
        and (interface_dir / "response.json").is_file()
    ):
        raise ConfigurationError(
            f"standardInterfaceRef {ref!r} does not match any interface under "
            f"{interfaces_root}"
        )


def generate_manifest_data(
    *,
    metadata: PluginMetadata,
    providers: tuple[ProviderRegistration, ...],
    consumer_capabilities: tuple[ConsumerCapabilityRegistration, ...],
    actions: tuple[ActionRegistration, ...] = (),
    boot_config_cls: type[Any] | None = None,
    user_config_cls: type[Any] | None = None,
    status_views: tuple[StatusViewDecl, ...] = (),
    validate_interface_refs: bool = False,
    schemas_base_path: str | Path | None = None,
) -> dict[str, Any]:
    capabilities: list[dict[str, Any]] = []
    for provider in providers:
        provider_name = provider.name if provider.name is not None else provider.capability_id
        entry_point_details: dict[str, Any] = {
            "requestTopicPattern": (
                f"invoke.{metadata.id}.{provider.capability_id}.v1"
            )
        }
        if provider.response_topic_pattern_hint is not None:
            entry_point_details["responseTopicPatternHint"] = (
                provider.response_topic_pattern_hint
            )
        capability: dict[str, Any] = {
            "id": provider.capability_id,
            "role": "provider",
            "type": provider.capability_type,
            "name": i18n_to_manifest(provider_name),
            "description": i18n_to_manifest(provider.description),
            "entryPoint": {
                "type": "rabbitmq_topic",
                "details": entry_point_details,
            },
        }
        if provider.standard_interface_ref is not None:
            if validate_interface_refs:
                validate_standard_interface_ref(
                    provider.standard_interface_ref, base_path=schemas_base_path
                )
            capability["standardInterfaceRef"] = provider.standard_interface_ref
        if provider.input_schema_ref is not None:
            capability["inputSchemaRef"] = provider.input_schema_ref
        if provider.output_schema_ref is not None:
            capability["outputSchemaRef"] = provider.output_schema_ref
        if provider.slots:
            capability["slots"] = _slots_to_manifest(provider.slots)
        if provider.timeout_ms is not None:
            capability["defaultTimeoutMilliseconds"] = provider.timeout_ms
        capabilities.append(capability)
    for consumer_capability in consumer_capabilities:
        capability = {
            "id": consumer_capability.capability_id,
            "role": "consumer",
            "type": consumer_capability.capability_type,
            "consumesCapabilityType": consumer_capability.capability_type,
            "name": i18n_to_manifest(consumer_capability.name),
            "description": i18n_to_manifest(consumer_capability.description),
            # The platform delivers consumer events to the self-declared queue
            # ``plugin.{pluginId}.consumer.{event}`` (default exchange, no topic
            # binding). The platform does not provision consumer queues, so this
            # entryPoint is shape-only — it keeps the manifest aligned with the
            # Go ``Capability.EntryPoint`` struct, which is not ``omitempty``.
            "entryPoint": {
                "type": "rabbitmq_topic",
                "details": {
                    "requestTopicPattern": (
                        f"plugin.{metadata.id}.consumer.*"
                    )
                },
            },
            "optional": consumer_capability.optional,
        }
        if consumer_capability.slots:
            capability["slots"] = _slots_to_manifest(consumer_capability.slots)
        capabilities.append(capability)
    manifest: dict[str, Any] = {
        "griffinoPluginManifestVersion": "1.0",
        "id": metadata.id,
        "pluginVersion": metadata.version,
        "name": i18n_to_manifest(metadata.name),
        "description": i18n_to_manifest(metadata.description),
        "capabilities": capabilities,
    }
    if actions:
        action_entries: list[dict[str, Any]] = []
        for action in actions:
            confirmation: dict[str, Any] = {"required": action.confirmation_required}
            if action.confirmation_message is not None:
                confirmation["message"] = i18n_to_manifest(action.confirmation_message)
            entry: dict[str, Any] = {
                "id": action.action_id,
                "name": i18n_to_manifest(action.name),
                "description": i18n_to_manifest(action.description),
                "confirmation": confirmation,
            }
            if action.cooldown_ms is not None:
                entry["cooldownMs"] = action.cooldown_ms
            action_entries.append(entry)
        manifest["actions"] = action_entries
    if metadata.manifest_schema is not None:
        manifest["$schema"] = metadata.manifest_schema
    if metadata.author is not None:
        manifest["author"] = metadata.author
    if metadata.site is not None:
        manifest["site"] = metadata.site
    else:
        manifest["site"] = ""
    if metadata.tutorial is not None:
        manifest["tutorial"] = metadata.tutorial
    if metadata.internationalization is not None:
        manifest["internationalization"] = {
            "defaultLanguage": metadata.internationalization.default_language,
            "supportedLanguages": list(
                metadata.internationalization.supported_languages
            ),
            "localizationFiles": metadata.internationalization.localization_files,
        }
    if status_views:
        manifest["statusViews"] = [
            {
                "id": status_view.view_id,
                "name": i18n_to_manifest(status_view.name),
                "type": status_view.type,
                "redisKeyPattern": status_view.redis_key_pattern,
            }
            for status_view in status_views
        ]
    if metadata.permissions_requested:
        manifest["permissionsRequested"] = [
            {
                "name": permission.name,
                "description": i18n_to_manifest(permission.description),
                "optional": permission.optional,
            }
            for permission in metadata.permissions_requested
        ]
    configuration_files: dict[str, str] = {}
    if boot_config_cls is not None:
        configuration_files["bootConfig"] = "config.boot.json"
        configuration_files["runtimeBoot"] = "plugin.boot.yml"
    if user_config_cls is not None:
        configuration_files["userConfig"] = "config.user.json"
    if configuration_files:
        manifest["configurationFiles"] = configuration_files
    return manifest


def generate_config_data(
    model_cls: type[Any], *, metadata: PluginMetadata
) -> dict[str, Any]:
    definition = get_config_model_definition(model_cls)
    config_entries = [
        build_config_field_entry(field_definition)
        for field_definition in definition.fields
    ]
    if definition.kind == "boot":
        payload: dict[str, Any] = {
            "GriffinoPluginConfigVersion": "1.0",
            "pluginId": metadata.id,
            "pluginVersion": metadata.version,
            "name": i18n_default(metadata.name),
            "site": metadata.site or "",
            "services": [
                {
                    "id": metadata.main_service_id or "main-service",
                    "configs": config_entries,
                }
            ],
        }
        if metadata.boot_config_schema is not None:
            payload["$schema"] = metadata.boot_config_schema
        if metadata.tutorial is not None:
            payload["tutorial"] = metadata.tutorial
        if metadata.site is not None:
            payload["site"] = metadata.site
        return payload
    payload = {
        "GriffinoPluginConfigVersion": "1.0",
        "pluginId": metadata.id,
        "pluginVersion": metadata.version,
        "name": metadata.name,
        "site": metadata.site or "",
        "configs": config_entries,
    }
    if metadata.user_config_schema is not None:
        payload["$schema"] = metadata.user_config_schema
    if metadata.tutorial is not None:
        payload["tutorial"] = metadata.tutorial
    return payload


def generate_boot_yaml_data(
    *, metadata: PluginMetadata, boot_config_cls: type[Any]
) -> dict[str, Any]:
    if metadata.main_service_id is None:
        raise ConfigurationError(
            "main_service_id is required to generate plugin.boot.yml"
        )
    definition = get_config_model_definition(boot_config_cls)
    if definition.kind != "boot":
        raise ConfigurationError("plugin.boot.yml requires a boot config model")
    return {
        "pluginBootSpecVersion": "1.0",
        "pluginId": metadata.id,
        "pluginVersion": metadata.version,
        "mainServiceId": metadata.main_service_id,
        "services": {
            metadata.main_service_id: {
                "image": "",
                "environment": [
                    *SYSTEM_ENVIRONMENT_VARIABLES,
                    *[
                        field_definition.spec.key
                        for field_definition in definition.fields
                    ],
                ],
                "ports": [],
                "volumes": [],
            }
        },
    }


def write_json_file(path: Path, payload: dict[str, Any]) -> Path:
    backup_existing_file(path)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return path


def write_boot_yaml_file(path: Path, payload: dict[str, Any]) -> Path:
    backup_existing_file(path)
    lines = [
        'pluginBootSpecVersion: "1.0"',
        f'pluginId: "{payload["pluginId"]}"',
        f'pluginVersion: "{payload["pluginVersion"]}"',
        f'mainServiceId: "{payload["mainServiceId"]}"',
        "",
        "services:",
    ]
    services = payload["services"]
    for service_id, service_data in services.items():
        lines.extend(
            [
                f"  {service_id}:",
                "    # TODO: choose either build_instructions or image",
                "    build_instructions:",
                '      context: "."',
                '      dockerfile: "Dockerfile"',
                "",
                '    image: ""  # TODO: set your image URI',
                "",
                "    environment:",
            ]
        )
        for environment_key in build_boot_yaml_environment(
            service_data["environment"]
        ):
            lines.append(f'      - "{environment_key}"')
        lines.extend(
            [
                "    ports: []      # TODO: declare exposed ports",
                "    volumes: []    # TODO: declare persistent volumes",
                "",
                "  # TODO: add auxiliary services (pre-built images) here",
            ]
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def build_boot_yaml_environment(environment: list[str]) -> list[str]:
    plugin_environment = [
        environment_variable
        for environment_variable in environment
        if (
            environment_variable.split("=", 1)[0]
            not in SYSTEM_ENVIRONMENT_VARIABLE_KEYS
        )
    ]
    return [*SYSTEM_ENVIRONMENT_VARIABLES, *plugin_environment]


def backup_existing_file(path: Path) -> None:
    if not path.exists():
        return
    index = 1
    while True:
        backup_path = path.with_name(f"{path.name}.{index}")
        if not backup_path.exists():
            path.rename(backup_path)
            return
        index += 1


def build_config_field_entry(field_definition: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "key": field_definition.spec.key,
        "type": field_definition.config_type,
        "name": field_definition.spec.name,
        "description": field_definition.spec.description,
        "optional": field_definition.spec.optional,
    }
    if field_definition.spec.default is not MISSING:
        entry["default"] = field_definition.spec.default
    if field_definition.spec.validation is not None:
        entry["validation"] = field_definition.spec.validation
    if field_definition.spec.group is not None:
        entry["group"] = field_definition.spec.group
    if field_definition.spec.values:
        entry["values"] = [
            {"value": option.value, "display": option.display}
            for option in field_definition.spec.values
        ]
    return entry
