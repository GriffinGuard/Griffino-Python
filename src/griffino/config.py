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

from dataclasses import dataclass
import os

from .exceptions import ConfigurationError


def _read_required_env(name: str) -> str:
    value = os.getenv(name)
    if value:
        return value
    raise ConfigurationError(f"Missing required environment variable: {name}")


def _read_int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ConfigurationError(
            f"Environment variable {name} must be an integer"
        ) from exc


@dataclass(frozen=True, slots=True)
class GriffinoConfig:
    rabbitmq_host: str
    rabbitmq_port: int
    rabbitmq_user: str
    rabbitmq_password: str
    plugin_id: str
    user_id: str | None = None
    invoke_timeout_ms: int = 60_000
    router_exchange: str = "griffino.router"
    plugin_exchange: str = "griffino.plugins"

    @classmethod
    def from_env(cls) -> "GriffinoConfig":
        return cls(
            rabbitmq_host=_read_required_env("RABBITMQ_HOST"),
            rabbitmq_port=_read_int_env("RABBITMQ_PORT", 5672),
            rabbitmq_user=_read_required_env("RABBITMQ_USER"),
            rabbitmq_password=_read_required_env("RABBITMQ_PASSWORD"),
            plugin_id=_read_required_env("GRIFFINO_PLUGIN_ID"),
            user_id=os.getenv("GRIFFINO_USER_ID"),
        )

    @classmethod
    def placeholder(cls, *, plugin_id: str) -> "GriffinoConfig":
        return cls(
            rabbitmq_host="",
            rabbitmq_port=5672,
            rabbitmq_user="",
            rabbitmq_password="",
            plugin_id=plugin_id,
            user_id=None,
        )


@dataclass(frozen=True, slots=True)
class RedisConfig:
    url: str | None = None
    host: str = "localhost"
    port: int = 6379
    db: int = 0
    username: str | None = None
    password: str | None = None
    key_prefix: str = "user"

    @classmethod
    def from_env_optional(cls) -> "RedisConfig | None":
        url = os.getenv("REDIS_URL")
        host = os.getenv("REDIS_HOST")
        if url is None and host is None:
            return None
        return cls(
            url=url,
            host=host or "localhost",
            port=_read_int_env("REDIS_PORT", 6379),
            db=_read_int_env("REDIS_DB", 0),
            username=os.getenv("REDIS_USER"),
            password=os.getenv("REDIS_PASSWORD"),
            key_prefix=os.getenv("GRIFFINO_REDIS_USER_CONFIG_PREFIX", "user"),
        )
