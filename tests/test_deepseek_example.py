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
import sys
from pathlib import Path

import pytest

from griffino.cli import handle_generate


@pytest.mark.sample
def test_deepseek_example_generates_expected_manifest(tmp_path: Path) -> None:
    example_dir = Path(__file__).resolve().parents[1] / "examples" / "deepseek_sdk"
    sys.modules.pop("plugin", None)
    sys.path.insert(0, str(example_dir))
    try:
        from argparse import Namespace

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
        sys.modules.pop("plugin", None)

    assert result == 0
    manifest = json.loads((tmp_path / "plugin.manifest.json").read_text(encoding="utf-8"))
    boot_config = json.loads((tmp_path / "config.boot.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "com.morcherlf.deepseek"
    assert manifest["pluginVersion"] == "0.1.0"
    assert manifest["tutorial"] == "https://platform.deepseek.com/api-docs"
    assert manifest["internationalization"]["defaultLanguage"] == "zh-CN"
    assert (
        manifest["capabilities"][0]["entryPoint"]["details"]["requestTopicPattern"]
        == "invoke.com.morcherlf.deepseek.ai_chat_model.v1"
    )
    assert manifest["actions"][0]["id"] == "clear_last_model"
    assert manifest["actions"][0]["confirmation"]["required"] is True
    assert manifest["statusViews"][0]["id"] == "last_model"
    assert manifest["statusViews"][0]["type"] == "kv"
    assert manifest["statusViews"][0]["redisKeyPattern"] == "last_model"
    assert boot_config["pluginVersion"] == "0.1.0"
