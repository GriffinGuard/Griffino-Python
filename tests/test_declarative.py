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

from griffino import Field, boot_config, user_config
from griffino.declarative import get_config_model_definition


@boot_config
class SampleBootConfig:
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
        default=1024,
    )


@user_config
class SampleUserConfig:
    preferred_model: str = Field(
        key="PREFERRED_MODEL",
        type="options",
        name="Preferred Model",
        description="Model",
        optional=True,
        default="demo",
        values=[{"value": "demo", "display": "Demo"}],
    )


def test_boot_config_definition() -> None:
    definition = get_config_model_definition(SampleBootConfig)

    assert definition.kind == "boot"
    assert definition.fields[0].config_type == "password"
    assert definition.fields[1].config_type == "int"


def test_user_config_definition() -> None:
    definition = get_config_model_definition(SampleUserConfig)

    assert definition.kind == "user"
    assert definition.fields[0].config_type == "options"
