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

from griffino.config import GriffinoConfig


def test_config_from_env(monkeypatch) -> None:
    monkeypatch.setenv("RABBITMQ_HOST", "rabbitmq")
    monkeypatch.setenv("RABBITMQ_PORT", "5672")
    monkeypatch.setenv("RABBITMQ_USER", "griffino.plugin.sample")
    monkeypatch.setenv("RABBITMQ_PASSWORD", "secret")
    monkeypatch.setenv("GRIFFINO_PLUGIN_ID", "sample.plugin")
    monkeypatch.setenv("GRIFFINO_USER_ID", "user_001")

    config = GriffinoConfig.from_env()

    assert config.rabbitmq_host == "rabbitmq"
    assert config.rabbitmq_port == 5672
    assert config.user_id == "user_001"

