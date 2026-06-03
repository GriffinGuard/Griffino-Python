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

from griffino import GriffinoClient, SlotNotConfiguredError, TimeoutError
from griffino.context import HandlerContext
from tests.fixtures.messages import (
    INVOKE_SLOT_ERROR,
    INVOKE_SUCCESS,
    INVOKE_TIMEOUT_ERROR,
)


def test_invoke_uses_config_user_id_by_default(config, transport) -> None:
    async def scenario() -> None:
        transport.invoke_response = INVOKE_SUCCESS
        client = GriffinoClient(config=config, transport=transport)

        result = await client.invoke(type="ai.chat.model", payload={"messages": []})

        assert result == INVOKE_SUCCESS
        assert transport.last_invoke is not None
        assert transport.last_invoke["user_id"] == "user_001"
        # No provider registered for the type: fall back to config default,
        # capped strictly below the platform's 60s provider reply timeout.
        assert transport.last_invoke["timeout_ms"] == 59_000

    asyncio.run(scenario())


def test_invoke_uses_registered_provider_timeout(config, transport) -> None:
    async def scenario() -> None:
        transport.invoke_response = INVOKE_SUCCESS
        client = GriffinoClient(config=config, transport=transport)

        @client.provider(id="chat", type="ai.chat.model", timeout_ms=12_000)
        async def handler(_ctx: HandlerContext) -> dict[str, object]:
            return {}

        await client.invoke(type="ai.chat.model", payload={"messages": []})

        assert transport.last_invoke is not None
        assert transport.last_invoke["timeout_ms"] == 12_000

    asyncio.run(scenario())


def test_invoke_explicit_timeout_overrides_everything(config, transport) -> None:
    async def scenario() -> None:
        transport.invoke_response = INVOKE_SUCCESS
        client = GriffinoClient(config=config, transport=transport)

        @client.provider(id="chat", type="ai.chat.model", timeout_ms=12_000)
        async def handler(_ctx: HandlerContext) -> dict[str, object]:
            return {}

        await client.invoke(
            type="ai.chat.model", payload={"messages": []}, timeout_ms=3_000
        )

        assert transport.last_invoke is not None
        assert transport.last_invoke["timeout_ms"] == 3_000

    asyncio.run(scenario())


def test_invoke_maps_slot_error(config, transport) -> None:
    async def scenario() -> None:
        transport.invoke_response = INVOKE_SLOT_ERROR
        client = GriffinoClient(config=config, transport=transport)

        try:
            await client.invoke(type="ai.chat.model", payload={})
        except SlotNotConfiguredError:
            return
        raise AssertionError("SlotNotConfiguredError was not raised")

    asyncio.run(scenario())


def test_invoke_maps_timeout_error(config, transport) -> None:
    async def scenario() -> None:
        transport.invoke_response = INVOKE_TIMEOUT_ERROR
        client = GriffinoClient(config=config, transport=transport)

        try:
            await client.invoke(type="ai.chat.model", payload={})
        except TimeoutError:
            return
        raise AssertionError("TimeoutError was not raised")

    asyncio.run(scenario())


def test_invoke_uses_handler_context_defaults(config, transport) -> None:
    async def scenario() -> None:
        transport.invoke_response = INVOKE_SUCCESS
        client = GriffinoClient(config=config, transport=transport)

        async def handler(_ctx: HandlerContext) -> None:
            await client.invoke(type="ai.chat.model", payload={"messages": []})

        context = HandlerContext(
            user_id="user_from_context",
            plugin_id="caller.plugin",
            task_id="task_123",
            msg_id="msg_123",
            payload={},
        )

        await client._run_handler(handler, context)

        assert transport.last_invoke is not None
        assert transport.last_invoke["user_id"] == "user_from_context"
        assert transport.last_invoke["task_id"] == "task_123"

    asyncio.run(scenario())
