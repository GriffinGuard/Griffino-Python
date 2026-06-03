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

class GriffinoError(Exception):
    """Base class for all SDK errors."""


class ConfigurationError(GriffinoError):
    """Raised when SDK configuration is invalid or incomplete."""


class TransportError(GriffinoError):
    """Raised when the underlying transport fails."""


class CapabilityError(GriffinoError):
    """Raised when a capability invocation fails."""


class SlotNotConfiguredError(CapabilityError):
    """Raised when a requested slot is not configured."""


class TimeoutError(CapabilityError):
    """Raised when an invoke call times out."""

