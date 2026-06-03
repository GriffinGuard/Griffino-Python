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

from griffino._transport.envelopes import (
    build_dispatch_envelope,
    build_invoke_envelope,
    build_provider_error,
)


def test_build_invoke_envelope_includes_slot_when_present() -> None:
    envelope = build_invoke_envelope(
        task_id="task_123",
        msg_id="msg_123",
        user_id="user_001",
        plugin_id="plugin.demo",
        payload={"messages": []},
        slot="chat",
    )

    assert envelope["taskId"] == "task_123"
    assert envelope["slot"] == "chat"


def test_build_invoke_envelope_omits_slot_when_missing() -> None:
    envelope = build_invoke_envelope(
        task_id=None,
        msg_id="msg_123",
        user_id="user_001",
        plugin_id="plugin.demo",
        payload={"messages": []},
        slot=None,
    )

    assert "slot" not in envelope
    assert envelope["taskId"] is None


def test_build_dispatch_envelope() -> None:
    envelope = build_dispatch_envelope(
        task_id="task_123",
        msg_id="msg_123",
        user_id="user_001",
        plugin_id="plugin.demo",
        event="media.video_link",
        payload={"url": "https://example.com"},
    )

    assert envelope == {
        "taskId": "task_123",
        "msgId": "msg_123",
        "userId": "user_001",
        "pluginId": "plugin.demo",
        "event": "media.video_link",
        "payload": {"url": "https://example.com"},
    }


def test_build_provider_error() -> None:
    assert build_provider_error("provider_execution_failed") == {
        "error": "provider_execution_failed"
    }
