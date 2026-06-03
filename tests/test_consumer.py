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

from griffino import GriffinoClient


async def _consumer_handler(_ctx):
    return None


def test_consumer_registration(config, transport) -> None:
    client = GriffinoClient(config=config, transport=transport)

    decorated = client.consumer(event="task.completed")(_consumer_handler)

    assert decorated is _consumer_handler

