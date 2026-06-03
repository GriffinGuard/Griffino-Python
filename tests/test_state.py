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

from griffino.config import GriffinoConfig
from griffino.client import GriffinoClient
from griffino.exceptions import ConfigurationError
from griffino.state import RedisStateStore


class FakeRedis:
    def __init__(self) -> None:
        self.sets: list[tuple[str, str]] = []
        self.deletes: list[str] = []
        self.closed = False

    async def set(self, key: str, value: str) -> None:
        self.sets.append((key, value))

    async def delete(self, *keys: str) -> None:
        self.deletes.extend(keys)

    async def aclose(self) -> None:
        self.closed = True


def test_set_state_builds_state_key() -> None:
    async def scenario() -> None:
        fake_redis = FakeRedis()
        store = RedisStateStore(
            plugin_id="com.example.demo",
            redis_client=fake_redis,
        )

        await store.set_state(user_id="user_001", key="status", value="online")

        assert fake_redis.sets == [
            ("plugin:com.example.demo:state:user_001:status", "online")
        ]

    asyncio.run(scenario())


def test_set_state_json_encodes_non_str() -> None:
    async def scenario() -> None:
        fake_redis = FakeRedis()
        store = RedisStateStore(
            plugin_id="com.example.demo",
            redis_client=fake_redis,
        )

        await store.set_state(
            user_id="user_001", key="counts", value={"a": 1}  # type: ignore[arg-type]
        )

        assert fake_redis.sets == [
            ("plugin:com.example.demo:state:user_001:counts", '{"a": 1}')
        ]

    asyncio.run(scenario())


def test_set_many_and_delete() -> None:
    async def scenario() -> None:
        fake_redis = FakeRedis()
        store = RedisStateStore(
            plugin_id="p",
            redis_client=fake_redis,
        )

        await store.set_many(user_id="u", values={"k1": "v1", "k2": "v2"})
        await store.delete_state(user_id="u", key="k1")

        assert fake_redis.sets == [
            ("plugin:p:state:u:k1", "v1"),
            ("plugin:p:state:u:k2", "v2"),
        ]
        assert fake_redis.deletes == ["plugin:p:state:u:k1"]

    asyncio.run(scenario())


def test_from_env_returns_none_when_redis_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("REDIS_HOST", raising=False)

    assert RedisStateStore.from_env(plugin_id="p") is None


def test_aclose_closes_owned_client() -> None:
    async def scenario() -> None:
        fake_redis = FakeRedis()
        store = RedisStateStore(plugin_id="p", redis_client=fake_redis)
        store._owns_client = True

        await store.aclose()

        assert fake_redis.closed is True

    asyncio.run(scenario())


def _placeholder_config() -> GriffinoConfig:
    return GriffinoConfig.placeholder(plugin_id="com.example.demo")


def test_client_set_state_resolves_user_from_config() -> None:
    async def scenario() -> None:
        fake_redis = FakeRedis()
        store = RedisStateStore(
            plugin_id="com.example.demo", redis_client=fake_redis
        )
        config = GriffinoConfig(
            rabbitmq_host="",
            rabbitmq_port=5672,
            rabbitmq_user="",
            rabbitmq_password="",
            plugin_id="com.example.demo",
            user_id="user_from_config",
        )
        client = GriffinoClient(config=config, state_store=store)

        await client.set_state(key="status", value="online")

        assert fake_redis.sets == [
            ("plugin:com.example.demo:state:user_from_config:status", "online")
        ]

    asyncio.run(scenario())


def test_client_set_state_errors_without_store() -> None:
    async def scenario() -> None:
        client = GriffinoClient(config=_placeholder_config(), state_store=None)
        # Ensure from_env did not populate a store in this environment.
        client._state_store = None

        with pytest.raises(ConfigurationError):
            await client.set_state(key="k", value="v", user_id="u")

    asyncio.run(scenario())
