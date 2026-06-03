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

import json
from collections.abc import Awaitable
from typing import TYPE_CHECKING, Any, Protocol, cast

from .config import RedisConfig
from .exceptions import ConfigurationError

if TYPE_CHECKING:
    from redis.asyncio.client import Redis


class _RedisValueClient(Protocol):
    def get(self, key: str) -> Awaitable[Any] | Any:
        ...


class RedisUserConfigStore:
    def __init__(
        self,
        *,
        plugin_id: str,
        redis_config: RedisConfig | None = None,
        redis_client: "Redis | None" = None,
        key_prefix: str | None = None,
    ) -> None:
        self._plugin_id = plugin_id
        self._redis_config = redis_config
        self._redis_client = redis_client
        self._owns_client = redis_client is None
        self._key_prefix = key_prefix or (
            redis_config.key_prefix if redis_config is not None else "user"
        )

    @classmethod
    def from_env(cls, *, plugin_id: str) -> "RedisUserConfigStore | None":
        config = RedisConfig.from_env_optional()
        if config is None:
            return None
        return cls(plugin_id=plugin_id, redis_config=config)

    async def get_values(self, *, user_id: str) -> dict[str, Any]:
        client = cast(_RedisValueClient, await self._get_client())
        payload_or_awaitable = client.get(self._build_key(user_id))
        if hasattr(payload_or_awaitable, "__await__"):
            payload = await cast(Awaitable[Any], payload_or_awaitable)
        else:
            payload = payload_or_awaitable
        if payload in (None, ""):
            return {}
        if isinstance(payload, bytes):
            payload = payload.decode("utf-8")
        if not isinstance(payload, str):
            raise ConfigurationError("Redis user config payload must be a JSON string")
        decoded = json.loads(payload)
        if not isinstance(decoded, dict):
            raise ConfigurationError("Redis user config payload must decode to an object")
        return dict(decoded)

    async def aclose(self) -> None:
        if self._redis_client is None or not self._owns_client:
            return
        close = getattr(self._redis_client, "aclose", None)
        if callable(close):
            await close()
            return
        legacy_close = getattr(self._redis_client, "close", None)
        if callable(legacy_close):
            result = legacy_close()
            if hasattr(result, "__await__"):
                await result

    def _build_key(self, user_id: str) -> str:
        return f"{self._key_prefix}:{user_id}:plugin:{self._plugin_id}:config"

    async def _get_client(self) -> Any:
        if self._redis_client is not None:
            return self._redis_client
        if self._redis_config is None:
            raise ConfigurationError("Redis user config store is not configured")
        self._redis_client = self._create_client(self._redis_config)
        return self._redis_client

    @staticmethod
    def _create_client(config: RedisConfig) -> Any:
        try:
            import redis.asyncio as redis
        except Exception as exc:
            raise ConfigurationError(
                "redis dependency is required for Redis-backed user config loading"
            ) from exc
        if config.url is not None:
            return redis.from_url(config.url, decode_responses=True)  # type: ignore[no-untyped-call]
        return redis.Redis(
            host=config.host,
            port=config.port,
            db=config.db,
            username=config.username,
            password=config.password,
            decode_responses=True,
        )
