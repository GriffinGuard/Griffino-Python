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


class _RedisStateClient(Protocol):
    def set(self, key: str, value: str) -> Awaitable[Any] | Any:
        ...

    def delete(self, *keys: str) -> Awaitable[Any] | Any:
        ...


class RedisStateStore:
    """Redis WRITE path for plugin status-view state.

    The platform reads plugin state from Redis keys of the form
    ``plugin:{pluginId}:state:{userId}:{key}`` and renders them as status views
    in the UI (see ``../Griffino/internal/api/handlers_status.go`` ``readKV``).
    This store provides the matching write path; its key scheme is deliberately
    distinct from :class:`RedisUserConfigStore` (which uses
    ``{prefix}:{user}:plugin:{id}:config``).

    Values are stored as strings. When a caller passes a non-``str`` value it is
    JSON-encoded (``json.dumps``) so structured state can be written without the
    caller having to serialize it manually.
    """

    def __init__(
        self,
        *,
        plugin_id: str,
        redis_config: RedisConfig | None = None,
        redis_client: "Redis | None" = None,
    ) -> None:
        self._plugin_id = plugin_id
        self._redis_config = redis_config
        self._redis_client = redis_client
        self._owns_client = redis_client is None

    @classmethod
    def from_env(cls, *, plugin_id: str) -> "RedisStateStore | None":
        config = RedisConfig.from_env_optional()
        if config is None:
            return None
        return cls(plugin_id=plugin_id, redis_config=config)

    async def set_state(self, *, user_id: str, key: str, value: str) -> None:
        client = cast(_RedisStateClient, await self._get_client())
        result = client.set(self._build_key(user_id, key), self._coerce_value(value))
        if hasattr(result, "__await__"):
            await cast(Awaitable[Any], result)

    async def set_many(self, *, user_id: str, values: dict[str, str]) -> None:
        for key, value in values.items():
            await self.set_state(user_id=user_id, key=key, value=value)

    async def delete_state(self, *, user_id: str, key: str) -> None:
        client = cast(_RedisStateClient, await self._get_client())
        result = client.delete(self._build_key(user_id, key))
        if hasattr(result, "__await__"):
            await cast(Awaitable[Any], result)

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

    def _build_key(self, user_id: str, key: str) -> str:
        return f"plugin:{self._plugin_id}:state:{user_id}:{key}"

    @staticmethod
    def _coerce_value(value: Any) -> str:
        if isinstance(value, str):
            return value
        return json.dumps(value, ensure_ascii=False)

    async def _get_client(self) -> Any:
        if self._redis_client is not None:
            return self._redis_client
        if self._redis_config is None:
            raise ConfigurationError("Redis state store is not configured")
        self._redis_client = self._create_client(self._redis_config)
        return self._redis_client

    @staticmethod
    def _create_client(config: RedisConfig) -> Any:
        try:
            import redis.asyncio as redis
        except Exception as exc:
            raise ConfigurationError(
                "redis dependency is required for Redis-backed status state writing"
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
