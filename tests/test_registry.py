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

import pytest

from griffino._registry import ConsumerRegistry, ProviderRegistry
from griffino.exceptions import ConfigurationError


async def _async_handler(_ctx):
    return {"ok": True}


def _sync_handler(_ctx):
    return {"ok": True}


def test_provider_registry_rejects_duplicate_id() -> None:
    registry = ProviderRegistry()
    registry.register("ai_chat_model", "ai.chat.model", _async_handler)

    with pytest.raises(ConfigurationError):
        registry.register("ai_chat_model", "ai.chat.model", _async_handler)


def test_provider_registry_rejects_sync_handler() -> None:
    registry = ProviderRegistry()

    with pytest.raises(ConfigurationError):
        registry.register("ai_chat_model", "ai.chat.model", _sync_handler)


def test_consumer_registry_rejects_duplicate_event() -> None:
    registry = ConsumerRegistry()
    registry.register("task.completed", _async_handler)

    with pytest.raises(ConfigurationError):
        registry.register("task.completed", _async_handler)


def test_consumer_registry_rejects_sync_handler() -> None:
    registry = ConsumerRegistry()

    with pytest.raises(ConfigurationError):
        registry.register("task.completed", _sync_handler)
