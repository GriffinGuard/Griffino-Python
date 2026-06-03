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

from griffino import Field, GriffinoClient, boot_config, user_config


@boot_config
class ClientBootConfig:
    api_token: str = Field(
        key="API_TOKEN",
        type="password",
        name="API Token",
        description="Token",
        optional=False,
    )


@user_config
class ClientUserConfig:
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
    return {"content": "ok"}


def test_client_generate_helpers(config, transport) -> None:
    client = GriffinoClient(
        id="com.example.demo",
        name="Demo Plugin",
        version="1.0.0",
        description="Demo",
        main_service_id="demo-service",
        config=config,
        transport=transport,
    )
    client.register_boot_config(ClientBootConfig)
    client.register_user_config(ClientUserConfig)
    client.provider(
        id="ai_chat_model",
        type="ai.chat.model",
        name="AI Chat Model",
        description="Provides chat",
        input_schema_ref="./schemas/request.json",
        output_schema_ref="./schemas/response.json",
        slots=[{"id": "primary", "name": "Primary", "description": "Primary slot"}],
    )(_provider_handler)

    manifest = client.generate_manifest_data()
    boot_config_data = client.generate_boot_config_data()
    user_config_data = client.generate_user_config_data()
    boot_yaml_data = client.generate_boot_yaml_data()

    assert manifest["id"] == "com.example.demo"
    assert manifest["pluginVersion"] == "1.0.0"
    assert boot_config_data["services"][0]["configs"][0]["key"] == "API_TOKEN"
    assert boot_config_data["pluginVersion"] == "1.0.0"
    assert user_config_data["configs"][0]["key"] == "PREFERRED_MODEL"
    assert user_config_data["pluginVersion"] == "1.0.0"
    assert boot_yaml_data["mainServiceId"] == "demo-service"
    provider_capability = manifest["capabilities"][0]
    assert provider_capability["inputSchemaRef"] == "./schemas/request.json"
    assert provider_capability["outputSchemaRef"] == "./schemas/response.json"
    assert provider_capability["slots"][0]["id"] == "primary"
    assert provider_capability["slots"][0]["name"]["default"] == "Primary"
