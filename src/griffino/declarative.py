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

from dataclasses import MISSING, dataclass, field, fields
from typing import Any, Literal, get_type_hints
from typing import cast

from .exceptions import ConfigurationError

ConfigFieldType = Literal[
    "string",
    "int",
    "float",
    "boolean",
    "password",
    "options",
    "multiline_string",
]
ConfigKind = Literal["boot", "user"]


@dataclass(frozen=True, slots=True)
class ConfigOption:
    value: str
    display: str


@dataclass(frozen=True, slots=True)
class FieldSpec:
    key: str
    name: str
    description: str
    optional: bool
    default: Any = MISSING
    type: ConfigFieldType | None = None
    validation: dict[str, Any] | None = None
    group: str | None = None
    values: tuple[ConfigOption, ...] = ()


@dataclass(frozen=True, slots=True)
class ConfigFieldDefinition:
    attribute_name: str
    annotation: type[Any]
    spec: FieldSpec

    @property
    def config_type(self) -> ConfigFieldType:
        if self.spec.type is not None:
            return self.spec.type
        if self.annotation is str:
            return "string"
        if self.annotation is int:
            return "int"
        if self.annotation is float:
            return "float"
        if self.annotation is bool:
            return "boolean"
        raise ConfigurationError(
            f"Cannot infer config field type for {self.attribute_name}; set Field(type=...) explicitly"
        )


@dataclass(frozen=True, slots=True)
class ConfigModelDefinition:
    kind: ConfigKind
    cls: type[Any]
    fields: tuple[ConfigFieldDefinition, ...]


def Field(
    *,
    key: str,
    name: str,
    description: str,
    optional: bool,
    type: ConfigFieldType | None = None,
    default: Any = MISSING,
    validation: dict[str, Any] | None = None,
    group: str | None = None,
    values: list[dict[str, str]] | None = None,
) -> Any:
    options = tuple(
        ConfigOption(value=item["value"], display=item["display"])
        for item in (values or [])
    )
    metadata = {
        "griffino_field_spec": FieldSpec(
            key=key,
            name=name,
            description=description,
            optional=optional,
            type=type,
            default=default,
            validation=validation,
            group=group,
            values=options,
        )
    }
    if default is MISSING:
        return cast(Any, field(metadata=metadata))
    return cast(Any, field(default=default, metadata=metadata))


def boot_config(cls: type[Any]) -> type[Any]:
    return _decorate_config_model(cls, kind="boot")


def user_config(cls: type[Any]) -> type[Any]:
    return _decorate_config_model(cls, kind="user")


def get_config_model_definition(cls: type[Any]) -> ConfigModelDefinition:
    definition = getattr(cls, "__griffino_config_model__", None)
    if not isinstance(definition, ConfigModelDefinition):
        raise ConfigurationError(f"{cls.__name__} is not a Griffino config model")
    return definition


def _decorate_config_model(cls: type[Any], *, kind: ConfigKind) -> type[Any]:
    decorated = dataclass(slots=True)(cls)
    setattr(decorated, "__griffino_config_kind__", kind)
    setattr(decorated, "__griffino_config_model__", _build_model_definition(decorated, kind))
    return decorated


def _build_model_definition(
    cls: type[Any], kind: ConfigKind
) -> ConfigModelDefinition:
    type_hints = get_type_hints(cls)
    definitions: list[ConfigFieldDefinition] = []
    for dataclass_field in fields(cls):
        spec = dataclass_field.metadata.get("griffino_field_spec")
        if not isinstance(spec, FieldSpec):
            continue
        annotation = type_hints.get(dataclass_field.name)
        if not isinstance(annotation, type):
            raise ConfigurationError(
                f"Config field {dataclass_field.name} must use a concrete Python type annotation"
            )
        definitions.append(
            ConfigFieldDefinition(
                attribute_name=dataclass_field.name,
                annotation=annotation,
                spec=spec,
            )
        )
    return ConfigModelDefinition(kind=kind, cls=cls, fields=tuple(definitions))
