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

from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from griffino.config import GriffinoConfig
from tests.mocks.fake_broker import FakeBrokerTransport


@pytest.fixture
def config() -> GriffinoConfig:
    return GriffinoConfig(
        rabbitmq_host="localhost",
        rabbitmq_port=5672,
        rabbitmq_user="griffino.plugin.demo",
        rabbitmq_password="secret",
        plugin_id="demo.plugin",
        user_id="user_001",
    )


@pytest.fixture
def transport(config: GriffinoConfig) -> FakeBrokerTransport:
    return FakeBrokerTransport(config)
