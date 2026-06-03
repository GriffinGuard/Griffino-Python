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

import json
from pathlib import Path

import pytest

from griffino import (
    Field,
    GriffinoClient,
    PluginInternationalization,
    PluginPermission,
    boot_config,
    i18n,
    user_config,
)
from griffino.exceptions import ConfigurationError
from griffino.generator import (
    PluginMetadata,
    SYSTEM_ENVIRONMENT_VARIABLES,
    backup_existing_file,
    generate_boot_yaml_data,
    generate_config_data,
    generate_manifest_data,
    validate_standard_interface_ref,
    write_boot_yaml_file,
    write_json_file,
)
from griffino.models import ProviderRegistration, StatusViewDecl


@boot_config
class GeneratorBootConfig:
    api_token: str = Field(
        key="API_TOKEN",
        type="password",
        name="API Token",
        description="Token",
        optional=False,
    )


@user_config
class GeneratorUserConfig:
    preferred_model: str = Field(
        key="PREFERRED_MODEL",
        type="options",
        name="Preferred Model",
        description="Model",
        optional=True,
        default="demo",
        values=[{"value": "demo", "display": "Demo"}],
    )


async def _provider_handler(_ctx):
    return {"ok": True}


def test_generate_manifest_data(config, transport) -> None:
    client = GriffinoClient(
        id="com.example.demo",
        name="Demo Plugin",
        version="1.0.0",
        description="Demo description",
        author="MorCherlf",
        license="MIT",
        site="https://example.com/plugin",
        main_system_version=">=0.1.0",
        required_plugins=("com.example.other",),
        permissions_requested=(
            PluginPermission(
                name="network.outbound.internet",
                description="Requires internet access.",
                optional=False,
            ),
        ),
        tutorial="https://example.com/docs",
        internationalization=PluginInternationalization(
            default_language="zh-CN",
            supported_languages=("zh-CN", "en-US"),
            localization_files={
                "zh-CN": "i18n/zh_CN.json",
                "en-US": "i18n/en_US.json",
            },
        ),
        manifest_schema="./plugin.manifest.schema.json",
        boot_config_schema="./config.boot.schema.json",
        user_config_schema="./config.user.schema.json",
        main_service_id="demo-service",
        config=config,
        transport=transport,
    )
    client.provider(
        id="ai_chat_model",
        type="ai.chat.model",
        name="AI Chat Model",
        description="Provides chat",
        standard_interface_ref="griffino.interfaces.ai.chat@1.0.0",
        input_schema_ref="./schemas/request.json",
        output_schema_ref="./schemas/response.json",
        timeout_ms=30000,
        slots=[
            {
                "id": "primary",
                "name": "Primary",
                "description": "Primary slot",
            }
        ],
    )(_provider_handler)
    client.consumer_capability(
        id="ai_chat_consumer",
        type="ai.chat.model",
        name="AI Analysis",
        description="Consumes AI results",
        optional=False,
        slots=[
            {
                "id": "chat",
                "name": "Chat",
                "description": "Direct chat",
            }
        ],
    )(lambda: None)

    manifest = generate_manifest_data(
        metadata=client.metadata,
        providers=client.providers,
        consumer_capabilities=client.consumer_capabilities,
        boot_config_cls=GeneratorBootConfig,
        user_config_cls=GeneratorBootConfig,
    )

    assert manifest["id"] == "com.example.demo"
    assert manifest["pluginVersion"] == "1.0.0"
    assert len(manifest["capabilities"]) == 2
    assert manifest["author"] == "MorCherlf"
    assert manifest["site"] == "https://example.com/plugin"
    assert manifest["tutorial"] == "https://example.com/docs"
    assert manifest["$schema"] == "./plugin.manifest.schema.json"
    assert manifest["internationalization"]["defaultLanguage"] == "zh-CN"
    assert manifest["internationalization"]["localizationFiles"]["en-US"] == "i18n/en_US.json"
    # The platform manifest schema has no `dependencies` field, so it is never
    # emitted even when dependency metadata is provided.
    assert "dependencies" not in manifest
    assert manifest["permissionsRequested"][0]["name"] == "network.outbound.internet"
    provider_capability = manifest["capabilities"][0]
    assert provider_capability["inputSchemaRef"] == "./schemas/request.json"
    assert provider_capability["outputSchemaRef"] == "./schemas/response.json"
    assert provider_capability["slots"][0]["id"] == "primary"
    assert provider_capability["slots"][0]["name"]["default"] == "Primary"
    assert manifest["configurationFiles"]["bootConfig"] == "config.boot.json"
    assert manifest["configurationFiles"]["userConfig"] == "config.user.json"
    assert manifest["capabilities"][1]["consumesCapabilityType"] == "ai.chat.model"
    assert manifest["capabilities"][1]["slots"][0]["name"]["default"] == "Chat"
    assert (
        manifest["capabilities"][0]["entryPoint"]["details"]["requestTopicPattern"]
        == "invoke.com.example.demo.ai_chat_model.v1"
    )
    # Consumer capabilities carry a shape-only entryPoint so the manifest stays
    # aligned with the platform's non-omitempty Capability.EntryPoint struct.
    consumer_capability = manifest["capabilities"][1]
    assert consumer_capability["entryPoint"]["type"] == "rabbitmq_topic"
    assert (
        consumer_capability["entryPoint"]["details"]["requestTopicPattern"]
        == "plugin.com.example.demo.consumer.*"
    )


def test_generate_config_data() -> None:
    payload = generate_config_data(
        GeneratorBootConfig,
        metadata=PluginMetadata(
            id="com.example.demo",
            name="Demo Plugin",
            version="1.0.0",
            main_service_id="demo-service",
            tutorial="https://example.com/docs",
            site="https://example.com/plugin",
            boot_config_schema="./config.boot.schema.json",
        ),
    )

    assert payload["GriffinoPluginConfigVersion"] == "1.0"
    assert payload["$schema"] == "./config.boot.schema.json"
    assert payload["pluginId"] == "com.example.demo"
    assert payload["pluginVersion"] == "1.0.0"
    assert payload["name"] == "Demo Plugin"
    assert payload["tutorial"] == "https://example.com/docs"
    assert payload["site"] == "https://example.com/plugin"
    assert payload["services"][0]["id"] == "demo-service"
    assert payload["services"][0]["configs"][0]["key"] == "API_TOKEN"
    assert payload["services"][0]["configs"][0]["type"] == "password"


def test_generate_user_config_data() -> None:
    payload = generate_config_data(
        GeneratorUserConfig,
        metadata=PluginMetadata(
            id="com.example.demo",
            name="Demo Plugin",
            version="1.0.0",
            user_config_schema="./config.user.schema.json",
        ),
    )

    assert payload["$schema"] == "./config.user.schema.json"
    assert payload["pluginId"] == "com.example.demo"
    assert payload["pluginVersion"] == "1.0.0"
    assert payload["name"] == "Demo Plugin"
    assert payload["configs"][0]["key"] == "PREFERRED_MODEL"


def test_generate_boot_yaml_data() -> None:
    payload = generate_boot_yaml_data(
        metadata=PluginMetadata(
            id="com.example.demo",
            name="Demo Plugin",
            version="1.0.0",
            main_service_id="demo-service",
        ),
        boot_config_cls=GeneratorBootConfig,
    )

    assert payload["services"]["demo-service"]["environment"] == [
        *SYSTEM_ENVIRONMENT_VARIABLES,
        "API_TOKEN",
    ]


def test_write_json_file_with_backup(tmp_path: Path) -> None:
    target = tmp_path / "plugin.manifest.json"
    target.write_text('{"old":true}\n', encoding="utf-8")

    write_json_file(target, {"new": True})

    assert json.loads(target.read_text(encoding="utf-8")) == {"new": True}
    assert (tmp_path / "plugin.manifest.json.1").exists()


def test_write_boot_yaml_file(tmp_path: Path) -> None:
    target = tmp_path / "plugin.boot.yml"
    write_boot_yaml_file(
        target,
        {
            "pluginId": "com.example.demo",
            "pluginVersion": "1.0.0",
            "mainServiceId": "demo-service",
            "services": {
                "demo-service": {
                    "environment": ["RABBITMQ_HOST", "API_TOKEN", "MAX_TOKENS"],
                }
            },
        },
    )

    content = target.read_text(encoding="utf-8")
    assert 'pluginId: "com.example.demo"' in content
    assert "build_instructions:" in content
    assert '      - "RABBITMQ_HOST={{system.rabbitmq.host}}"' in content
    assert '      - "RABBITMQ_HOST"\n' not in content
    assert '      - "REDIS_PASSWORD={{system.redis.password}}"' in content
    assert '      - "API_TOKEN"' in content


async def _async_handler(_ctx):
    return {"ok": True}


def _metadata() -> PluginMetadata:
    return PluginMetadata(id="com.example.demo", name="Demo", version="1.0.0")


def test_manifest_emits_i18n_keys() -> None:
    metadata = PluginMetadata(
        id="com.example.demo",
        name=i18n("Demo Plugin", key="plugin.name"),
        version="1.0.0",
        description=i18n("Demo description", key="plugin.desc"),
        permissions_requested=(
            PluginPermission(
                name="network.outbound.internet",
                description=i18n("Internet access", key="perm.net"),
            ),
        ),
    )
    provider = ProviderRegistration(
        capability_id="ai_chat_model",
        capability_type="ai.chat.model",
        handler=_async_handler,
        name=i18n("AI Chat", key="cap.name"),
        description=i18n("Provides chat", key="cap.desc"),
        slots=(),
    )
    manifest = generate_manifest_data(
        metadata=metadata,
        providers=(provider,),
        consumer_capabilities=(),
    )

    assert manifest["name"] == {"default": "Demo Plugin", "_i18n_key": "plugin.name"}
    assert manifest["description"]["_i18n_key"] == "plugin.desc"
    assert manifest["capabilities"][0]["name"]["_i18n_key"] == "cap.name"
    assert manifest["capabilities"][0]["description"]["_i18n_key"] == "cap.desc"
    assert manifest["permissionsRequested"][0]["description"]["_i18n_key"] == "perm.net"
    # Plain strings remain backward compatible.
    assert "dependencies" not in manifest


def test_manifest_emits_response_topic_pattern_hint() -> None:
    metadata = PluginMetadata(
        id="com.example.demo",
        name="Demo Plugin",
        version="1.0.0",
        description="Demo description",
    )
    provider = ProviderRegistration(
        capability_id="ai_chat_model",
        capability_type="ai.chat.model",
        handler=_async_handler,
        response_topic_pattern_hint="reply.com.example.demo.ai_chat_model.v1",
        slots=(),
    )
    manifest = generate_manifest_data(
        metadata=metadata,
        providers=(provider,),
        consumer_capabilities=(),
    )

    details = manifest["capabilities"][0]["entryPoint"]["details"]
    assert details["responseTopicPatternHint"] == (
        "reply.com.example.demo.ai_chat_model.v1"
    )


def test_manifest_omits_response_topic_pattern_hint_when_unset() -> None:
    metadata = PluginMetadata(
        id="com.example.demo",
        name="Demo Plugin",
        version="1.0.0",
        description="Demo description",
    )
    provider = ProviderRegistration(
        capability_id="ai_chat_model",
        capability_type="ai.chat.model",
        handler=_async_handler,
        slots=(),
    )
    manifest = generate_manifest_data(
        metadata=metadata,
        providers=(provider,),
        consumer_capabilities=(),
    )

    details = manifest["capabilities"][0]["entryPoint"]["details"]
    assert "responseTopicPatternHint" not in details


def test_manifest_emits_status_views() -> None:
    manifest = generate_manifest_data(
        metadata=_metadata(),
        providers=(),
        consumer_capabilities=(),
        status_views=(
            StatusViewDecl(
                view_id="connection",
                name=i18n("Connection", key="sv.conn"),
                type="status",
                redis_key_pattern="connection",
            ),
            StatusViewDecl(
                view_id="counters",
                name="Counters",
                type="kv",
                redis_key_pattern="counters:*",
            ),
        ),
    )

    assert manifest["statusViews"] == [
        {
            "id": "connection",
            "name": {"default": "Connection", "_i18n_key": "sv.conn"},
            "type": "status",
            "redisKeyPattern": "connection",
        },
        {
            "id": "counters",
            "name": {"default": "Counters"},
            "type": "kv",
            "redisKeyPattern": "counters:*",
        },
    ]


def test_manifest_omits_status_views_when_empty() -> None:
    manifest = generate_manifest_data(
        metadata=_metadata(),
        providers=(),
        consumer_capabilities=(),
    )

    assert "statusViews" not in manifest


def test_client_status_view_decorator_emits_manifest(config, transport) -> None:
    client = GriffinoClient(
        id="com.example.demo",
        name="Demo",
        version="1.0.0",
        config=config,
        transport=transport,
    )

    @client.status_view(
        id="connection",
        name="Connection",
        type="status",
        redis_key_pattern="connection",
    )
    def _connection() -> None:
        return None

    manifest = client.generate_manifest_data()

    assert manifest["statusViews"] == [
        {
            "id": "connection",
            "name": {"default": "Connection"},
            "type": "status",
            "redisKeyPattern": "connection",
        }
    ]


def test_manifest_plain_strings_have_no_i18n_key() -> None:
    provider = ProviderRegistration(
        capability_id="ai_chat_model",
        capability_type="ai.chat.model",
        handler=_async_handler,
        name="AI Chat",
        description="Provides chat",
    )
    manifest = generate_manifest_data(
        metadata=_metadata(),
        providers=(provider,),
        consumer_capabilities=(),
    )
    assert manifest["capabilities"][0]["name"] == {"default": "AI Chat"}
    assert "_i18n_key" not in manifest["capabilities"][0]["name"]


def _write_interface_fixture(base: Path, *segments: str) -> None:
    interface_dir = base.joinpath("interfaces", *segments)
    interface_dir.mkdir(parents=True, exist_ok=True)
    (interface_dir / "request.json").write_text("{}", encoding="utf-8")
    (interface_dir / "response.json").write_text("{}", encoding="utf-8")


def test_validate_standard_interface_ref_valid(tmp_path: Path) -> None:
    _write_interface_fixture(tmp_path, "ai", "chat", "v1.0.0")
    # Should not raise for either ref form.
    validate_standard_interface_ref("ai/chat/v1.0.0", base_path=tmp_path)
    validate_standard_interface_ref(
        "griffino.interfaces.ai.chat@1.0.0", base_path=tmp_path
    )


def test_validate_standard_interface_ref_invalid(tmp_path: Path) -> None:
    _write_interface_fixture(tmp_path, "ai", "chat", "v1.0.0")
    with pytest.raises(ConfigurationError):
        validate_standard_interface_ref("ai/missing/v1.0.0", base_path=tmp_path)


def test_validate_standard_interface_ref_missing_repo_is_silent(tmp_path: Path) -> None:
    # base_path that does not exist -> best-effort skip, no error raised.
    validate_standard_interface_ref(
        "ai/anything/v9.9.9", base_path=tmp_path / "does-not-exist"
    )


def test_generate_manifest_validates_refs_when_enabled(tmp_path: Path) -> None:
    _write_interface_fixture(tmp_path, "ai", "chat", "v1.0.0")
    good = ProviderRegistration(
        capability_id="good",
        capability_type="ai.chat.model",
        handler=_async_handler,
        standard_interface_ref="ai/chat/v1.0.0",
    )
    generate_manifest_data(
        metadata=_metadata(),
        providers=(good,),
        consumer_capabilities=(),
        validate_interface_refs=True,
        schemas_base_path=tmp_path,
    )

    bad = ProviderRegistration(
        capability_id="bad",
        capability_type="ai.chat.model",
        handler=_async_handler,
        standard_interface_ref="ai/nope/v1.0.0",
    )
    with pytest.raises(ConfigurationError):
        generate_manifest_data(
            metadata=_metadata(),
            providers=(bad,),
            consumer_capabilities=(),
            validate_interface_refs=True,
            schemas_base_path=tmp_path,
        )


def test_backup_existing_file_with_increment(tmp_path: Path) -> None:
    target = tmp_path / "config.boot.json"
    target.write_text("one", encoding="utf-8")
    (tmp_path / "config.boot.json.1").write_text("two", encoding="utf-8")

    backup_existing_file(target)

    assert (tmp_path / "config.boot.json.2").read_text(encoding="utf-8") == "one"
