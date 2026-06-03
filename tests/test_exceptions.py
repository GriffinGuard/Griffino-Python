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

from griffino import CapabilityError, GriffinoClient


def test_unknown_error_maps_to_capability_error(config, transport) -> None:
    async def scenario() -> None:
        transport.invoke_response = {"error": "unknown_capability"}
        client = GriffinoClient(config=config, transport=transport)

        try:
            await client.invoke(type="ai.chat.model", payload={})
        except CapabilityError:
            return
        raise AssertionError("CapabilityError was not raised")

    asyncio.run(scenario())
