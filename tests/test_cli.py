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

from argparse import Namespace
import json
from pathlib import Path
import sys

from griffino.cli import handle_generate


def test_handle_generate_all(tmp_path: Path) -> None:
    module_path = tmp_path / "plugin.py"
    module_path.write_text(
        """
from griffino import Field, GriffinoClient, boot_config, user_config

client = GriffinoClient(
    id="com.example.demo",
    name="Demo Plugin",
    version="1.0.0",
    description="Demo",
    main_service_id="demo-service",
)

@boot_config
class BootConfig:
    api_token: str = Field(
        key="API_TOKEN",
        type="password",
        name="API Token",
        description="Token",
        optional=False,
    )

@user_config
class UserConfig:
    preferred_model: str = Field(
        key="PREFERRED_MODEL",
        type="options",
        name="Preferred Model",
        description="Model",
        optional=True,
        default="demo",
        values=[{"value": "demo", "display": "Demo"}],
    )

client.register_boot_config(BootConfig)
client.register_user_config(UserConfig)

@client.provider(
    id="ai_chat_model",
    type="ai.chat.model",
    name="AI Chat Model",
    description="Provides chat",
    standard_interface_ref="griffino.interfaces.ai.chat@1.0.0",
    timeout_ms=30000,
)
async def handle_chat(ctx):
    return {"content": "ok"}

@client.consumer_capability(
    id="ai_chat_consumer",
    type="ai.chat.model",
    name="AI Analysis",
    description="Consumes AI results",
    optional=False,
)
def declare():
    return None
""",
        encoding="utf-8",
    )
    sys.path.insert(0, str(tmp_path))
    try:
        result = handle_generate(
            Namespace(
                all=True,
                manifest=False,
                boot_config=False,
                user_config=False,
                boot_yml=False,
                module="plugin",
                output_dir=str(tmp_path),
            )
        )
    finally:
        sys.path.pop(0)

    assert result == 0
    assert (tmp_path / "plugin.manifest.json").exists()
    assert (tmp_path / "config.boot.json").exists()
    assert (tmp_path / "config.user.json").exists()
    assert (tmp_path / "plugin.boot.yml").exists()
    boot_config = json.loads((tmp_path / "config.boot.json").read_text(encoding="utf-8"))
    user_config = json.loads((tmp_path / "config.user.json").read_text(encoding="utf-8"))
    assert boot_config["services"][0]["configs"][0]["key"] == "API_TOKEN"
    assert user_config["configs"][0]["key"] == "PREFERRED_MODEL"


def test_handle_generate_auto_discovers_config_models(tmp_path: Path) -> None:
    module_path = tmp_path / "plugin_autodiscover.py"
    module_path.write_text(
        """
from griffino import Field, GriffinoClient, boot_config, user_config

client = GriffinoClient(
    id="com.example.demo",
    name="Demo Plugin",
    version="1.0.0",
    main_service_id="demo-service",
)

@boot_config
class BootConfig:
    api_token: str = Field(
        key="API_TOKEN",
        type="password",
        name="API Token",
        description="Token",
        optional=False,
    )

@user_config
class UserConfig:
    preferred_model: str = Field(
        key="PREFERRED_MODEL",
        type="options",
        name="Preferred Model",
        description="Model",
        optional=True,
        default="demo",
        values=[{"value": "demo", "display": "Demo"}],
    )
""",
        encoding="utf-8",
    )
    sys.path.insert(0, str(tmp_path))
    try:
        result = handle_generate(
            Namespace(
                all=False,
                manifest=True,
                boot_config=True,
                user_config=True,
                boot_yml=True,
                module="plugin_autodiscover",
                output_dir=str(tmp_path),
            )
        )
    finally:
        sys.path.pop(0)

    assert result == 0
    assert (tmp_path / "config.boot.json").exists()
    assert (tmp_path / "config.user.json").exists()
    boot_config = json.loads((tmp_path / "config.boot.json").read_text(encoding="utf-8"))
    user_config = json.loads((tmp_path / "config.user.json").read_text(encoding="utf-8"))
    assert boot_config["services"][0]["id"] == "demo-service"
    assert user_config["configs"][0]["key"] == "PREFERRED_MODEL"
