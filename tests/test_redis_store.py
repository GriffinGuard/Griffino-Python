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
import json

from griffino.config import RedisConfig
from griffino.redis_store import RedisUserConfigStore


class FakeRedis:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.closed = False

    async def get(self, key: str) -> str:
        self.calls.append(key)
        return json.dumps(
            {"PREFERRED_MODEL": "deepseek-chat", "MAX_TOKENS": "4096"}
        )

    async def aclose(self) -> None:
        self.closed = True


def test_redis_store_reads_json_values() -> None:
    async def scenario() -> None:
        fake_redis = FakeRedis()
        store = RedisUserConfigStore(
            plugin_id="com.example.demo",
            redis_client=fake_redis,
        )

        values = await store.get_values(user_id="user_001")

        assert values["PREFERRED_MODEL"] == "deepseek-chat"
        assert fake_redis.calls == ["user:user_001:plugin:com.example.demo:config"]

    asyncio.run(scenario())


def test_redis_store_uses_custom_prefix() -> None:
    async def scenario() -> None:
        fake_redis = FakeRedis()
        store = RedisUserConfigStore(
            plugin_id="com.example.demo",
            redis_client=fake_redis,
            redis_config=RedisConfig(key_prefix="custom:cfg"),
        )

        await store.get_values(user_id="user_001")

        assert fake_redis.calls == ["custom:cfg:user_001:plugin:com.example.demo:config"]

    asyncio.run(scenario())


def test_redis_store_closes_owned_client() -> None:
    async def scenario() -> None:
        fake_redis = FakeRedis()
        store = RedisUserConfigStore(
            plugin_id="com.example.demo",
            redis_client=fake_redis,
        )
        store._owns_client = True

        await store.aclose()

        assert fake_redis.closed is True

    asyncio.run(scenario())
