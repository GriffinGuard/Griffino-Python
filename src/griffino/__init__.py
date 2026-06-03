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

from ._version import __version__
from .client import GriffinoClient
from .context import HandlerContext
from .declarative import Field, boot_config, user_config
from .exceptions import (
    CapabilityError,
    ConfigurationError,
    GriffinoError,
    SlotNotConfiguredError,
    TimeoutError,
    TransportError,
)
from .generator import PluginInternationalization, PluginPermission
from .models import I18nString, i18n

__all__ = [
    "CapabilityError",
    "ConfigurationError",
    "Field",
    "GriffinoClient",
    "GriffinoError",
    "HandlerContext",
    "I18nString",
    "PluginInternationalization",
    "PluginPermission",
    "i18n",
    "SlotNotConfiguredError",
    "TimeoutError",
    "TransportError",
    "__version__",
    "boot_config",
    "user_config",
]
