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

from griffino import GriffinoClient


def test_client_start_and_close(config, transport) -> None:
    async def scenario() -> None:
        client = GriffinoClient(config=config, transport=transport)

        await client.start()

        assert transport.started is True

        await client.close()

        assert transport.started is False

    asyncio.run(scenario())


def test_wait_closed_unblocks_after_close(config, transport) -> None:
    async def scenario() -> None:
        client = GriffinoClient(config=config, transport=transport)
        await client.start()

        waiter = asyncio.create_task(client.wait_closed())
        await asyncio.sleep(0)
        assert waiter.done() is False

        await client.close()
        await waiter

    asyncio.run(scenario())
