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

import asyncio

from griffino import Field, GriffinoClient, boot_config, user_config


@boot_config
class RuntimeBootConfig:
    api_token: str = Field(
        key="API_TOKEN",
        type="password",
        name="API Token",
        description="Token",
        optional=False,
    )
    max_tokens: int = Field(
        key="MAX_TOKENS",
        name="Max Tokens",
        description="Limit",
        optional=True,
        default=4096,
    )
    enable_logging: bool = Field(
        key="ENABLE_LOGGING",
        name="Enable Logging",
        description="Flag",
        optional=True,
        default=False,
    )


@boot_config
class RuntimeEmptyBootConfig:
    required_string: str = Field(
        key="REQUIRED_STRING",
        name="Required String",
        description="Required",
        optional=False,
    )
    optional_without_default: float = Field(
        key="OPTIONAL_WITHOUT_DEFAULT",
        name="Optional Without Default",
        description="Optional value without default",
        optional=True,
    )
    optional_float: float = Field(
        key="OPTIONAL_FLOAT",
        name="Optional Float",
        description="Float",
        optional=True,
        default=30.0,
    )
    optional_int: int = Field(
        key="OPTIONAL_INT",
        name="Optional Int",
        description="Int",
        optional=True,
        default=10,
    )
    optional_string: str = Field(
        key="OPTIONAL_STRING",
        name="Optional String",
        description="String",
        optional=True,
        default="fallback",
    )


@user_config
class RuntimeUserConfig:
    preferred_model: str = Field(
        key="PREFERRED_MODEL",
        type="options",
        name="Preferred Model",
        description="Model",
        optional=True,
        default="demo",
        values=[{"value": "demo", "display": "Demo"}],
    )


@user_config
class RuntimeEmptyUserConfig:
    required_string: str = Field(
        key="REQUIRED_STRING",
        name="Required String",
        description="Required",
        optional=False,
    )
    optional_without_default: int = Field(
        key="OPTIONAL_WITHOUT_DEFAULT",
        name="Optional Without Default",
        description="Optional int without default",
        optional=True,
    )
    optional_float: float = Field(
        key="OPTIONAL_FLOAT",
        name="Optional Float",
        description="Float",
        optional=True,
        default=15.5,
    )


def test_get_boot_config_from_env(config, transport, monkeypatch) -> None:
    async def scenario() -> None:
        client = GriffinoClient(config=config, transport=transport)
        monkeypatch.setenv("API_TOKEN", "secret-token")
        monkeypatch.setenv("MAX_TOKENS", "8192")
        monkeypatch.setenv("ENABLE_LOGGING", "true")

        boot_cfg = await client.get_boot_config(RuntimeBootConfig)

        assert boot_cfg.api_token == "secret-token"
        assert boot_cfg.max_tokens == 8192
        assert boot_cfg.enable_logging is True

    asyncio.run(scenario())


def test_get_user_config_from_loader(config, transport) -> None:
    async def scenario() -> None:
        client = GriffinoClient(config=config, transport=transport)

        def load_user_config(model_cls: type[RuntimeUserConfig], user_id: str) -> RuntimeUserConfig:
            assert model_cls is RuntimeUserConfig
            assert user_id == "user_001"
            return RuntimeUserConfig(preferred_model="deepseek-chat")

        client.set_user_config_loader(load_user_config)
        user_cfg = await client.get_user_config(RuntimeUserConfig)

        assert user_cfg.preferred_model == "deepseek-chat"

    asyncio.run(scenario())


def test_get_user_config_from_store_dict(config, transport) -> None:
    async def scenario() -> None:
        class FakeStore:
            def __init__(self) -> None:
                self.calls: list[str] = []

            async def get_values(self, *, user_id: str) -> dict[str, str]:
                self.calls.append(user_id)
                return {"PREFERRED_MODEL": "deepseek-reasoner"}

            async def aclose(self) -> None:
                return None

        store = FakeStore()
        client = GriffinoClient(config=config, transport=transport, user_config_store=store)
        user_cfg = await client.get_user_config(RuntimeUserConfig)

        assert user_cfg.preferred_model == "deepseek-reasoner"
        assert store.calls == ["user_001"]

    asyncio.run(scenario())


def test_get_boot_config_uses_defaults_for_optional_empty_strings(
    config, transport, monkeypatch
) -> None:
    async def scenario() -> None:
        client = GriffinoClient(config=config, transport=transport)
        monkeypatch.setenv("OPTIONAL_FLOAT", "")
        monkeypatch.setenv("OPTIONAL_INT", "   ")
        monkeypatch.setenv("OPTIONAL_STRING", "")
        monkeypatch.setenv("OPTIONAL_WITHOUT_DEFAULT", "")
        monkeypatch.setenv("REQUIRED_STRING", "present")

        boot_cfg = await client.get_boot_config(RuntimeEmptyBootConfig)

        assert boot_cfg.optional_float == 30.0
        assert boot_cfg.optional_int == 10
        assert boot_cfg.optional_string == "fallback"
        assert boot_cfg.optional_without_default is None
        assert boot_cfg.required_string == "present"

    asyncio.run(scenario())


def test_get_boot_config_rejects_required_empty_string(
    config, transport, monkeypatch
) -> None:
    async def scenario() -> None:
        from griffino.exceptions import ConfigurationError

        client = GriffinoClient(config=config, transport=transport)
        monkeypatch.setenv("OPTIONAL_FLOAT", "1.0")
        monkeypatch.setenv("OPTIONAL_INT", "2")
        monkeypatch.setenv("OPTIONAL_STRING", "value")
        monkeypatch.setenv("OPTIONAL_WITHOUT_DEFAULT", "3.0")
        monkeypatch.setenv("REQUIRED_STRING", "   ")

        try:
            await client.get_boot_config(RuntimeEmptyBootConfig)
        except ConfigurationError as exc:
            assert "REQUIRED_STRING" in str(exc)
        else:
            raise AssertionError("Expected ConfigurationError for required empty string")

    asyncio.run(scenario())


def test_get_user_config_uses_default_for_optional_empty_string(config, transport) -> None:
    async def scenario() -> None:
        class FakeStore:
            async def get_values(self, *, user_id: str) -> dict[str, str]:
                assert user_id == "user_001"
                return {
                    "OPTIONAL_FLOAT": "",
                    "OPTIONAL_WITHOUT_DEFAULT": " ",
                    "REQUIRED_STRING": "configured",
                }

            async def aclose(self) -> None:
                return None

        client = GriffinoClient(config=config, transport=transport, user_config_store=FakeStore())
        user_cfg = await client.get_user_config(RuntimeEmptyUserConfig)

        assert user_cfg.optional_float == 15.5
        assert user_cfg.optional_without_default is None
        assert user_cfg.required_string == "configured"

    asyncio.run(scenario())


def test_get_user_config_rejects_required_empty_string(config, transport) -> None:
    async def scenario() -> None:
        from griffino.exceptions import ConfigurationError

        class FakeStore:
            async def get_values(self, *, user_id: str) -> dict[str, str]:
                assert user_id == "user_001"
                return {
                    "OPTIONAL_FLOAT": "",
                    "OPTIONAL_WITHOUT_DEFAULT": "",
                    "REQUIRED_STRING": "",
                }

            async def aclose(self) -> None:
                return None

        client = GriffinoClient(config=config, transport=transport, user_config_store=FakeStore())
        try:
            await client.get_user_config(RuntimeEmptyUserConfig)
        except ConfigurationError as exc:
            assert "required_string" in str(exc)
        else:
            raise AssertionError("Expected ConfigurationError for required empty string")

    asyncio.run(scenario())
