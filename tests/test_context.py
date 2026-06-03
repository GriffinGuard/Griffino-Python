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

from griffino.context import context_from_message


def test_context_from_message() -> None:
    context = context_from_message(
        {
            "userId": "user_001",
            "pluginId": "caller.plugin",
            "taskId": "task_123",
            "msgId": "msg_123",
            "payload": {"value": 1},
        }
    )

    assert context.user_id == "user_001"
    assert context.plugin_id == "caller.plugin"
    assert context.task_id == "task_123"
    assert context.msg_id == "msg_123"
    assert context.payload == {"value": 1}


def test_context_from_user_config_updated_event() -> None:
    # The platform's ``user.config_updated`` event body carries neither
    # ``msgId`` nor ``payload`` — only ``{event, userId, pluginId}``. Decoding
    # must tolerate the missing fields rather than rejecting the message.
    context = context_from_message(
        {
            "event": "user.config_updated",
            "userId": "user_001",
            "pluginId": "caller.plugin",
        }
    )

    assert context.user_id == "user_001"
    assert context.plugin_id == "caller.plugin"
    assert context.msg_id == ""
    assert context.payload == {}
    assert context.task_id is None


def test_context_from_message_rejects_non_string_msg_id() -> None:
    # A missing msgId is tolerated, but a present-but-malformed one is not.
    with pytest.raises(ValueError):
        context_from_message(
            {
                "userId": "user_001",
                "pluginId": "caller.plugin",
                "msgId": 123,
            }
        )
