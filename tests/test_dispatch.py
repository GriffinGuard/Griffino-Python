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

import pytest

from griffino import GriffinoClient
from griffino.context import HandlerContext


def test_dispatch_uses_config_user_id_by_default(config, transport) -> None:
    async def scenario() -> None:
        client = GriffinoClient(config=config, transport=transport)

        await client.dispatch(
            event="media.video_link", payload={"url": "https://example.com"}
        )

        assert transport.last_dispatch is not None
        assert transport.last_dispatch["user_id"] == "user_001"
        assert transport.last_dispatch["event"] == "media.video_link"

    asyncio.run(scenario())


def test_dispatch_uses_handler_context_defaults(config, transport) -> None:
    async def scenario() -> None:
        client = GriffinoClient(config=config, transport=transport)

        async def handler(_ctx: HandlerContext) -> None:
            await client.dispatch(
                event="media.video_link", payload={"url": "https://example.com"}
            )

        context = HandlerContext(
            user_id="user_from_context",
            plugin_id="caller.plugin",
            task_id="task_123",
            msg_id="msg_123",
            payload={},
        )

        await client._run_handler(handler, context)

        assert transport.last_dispatch is not None
        assert transport.last_dispatch["user_id"] == "user_from_context"
        assert transport.last_dispatch["task_id"] == "task_123"

    asyncio.run(scenario())
