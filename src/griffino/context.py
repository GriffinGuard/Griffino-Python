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
from typing import Any


@dataclass(frozen=True, slots=True)
class HandlerContext:
    user_id: str
    plugin_id: str
    task_id: str | None
    msg_id: str
    payload: dict[str, Any]
    node_id: str | None = None
    node_context: dict[str, Any] | None = None
    action_id: str | None = None


def context_from_message(
    message: dict[str, Any],
    default_plugin_id: str | None = None,
) -> HandlerContext:
    payload = message.get("payload")
    if not isinstance(payload, dict):
        payload = {}
    user_id = message.get("userId")
    plugin_id = message.get("pluginId")
    msg_id = message.get("msgId")
    if not isinstance(user_id, str):
        raise ValueError("Message field userId must be a string")
    if plugin_id is None:
        plugin_id = default_plugin_id
    if not isinstance(plugin_id, str):
        raise ValueError(
            "Message field pluginId must be a string "
            "(or a default_plugin_id must be provided)"
        )
    # Some platform-published lifecycle events carry no ``msgId``/``payload`` —
    # notably ``user.config_updated``, whose body is just
    # ``{event, userId, pluginId}``. Treat a missing ``msgId`` as empty rather
    # than rejecting the message, but still reject a present-but-malformed one.
    if msg_id is None:
        msg_id = ""
    elif not isinstance(msg_id, str):
        raise ValueError("Message field msgId must be a string")
    task_id = message.get("taskId")
    if task_id is not None and not isinstance(task_id, str):
        raise ValueError("Message field taskId must be a string or null")
    node_id = message.get("nodeId")
    if node_id is not None and not isinstance(node_id, str):
        raise ValueError("Message field nodeId must be a string or null")
    node_context = message.get("context")
    if node_context is not None and not isinstance(node_context, dict):
        raise ValueError("Message field context must be an object or null")
    return HandlerContext(
        user_id=user_id,
        plugin_id=plugin_id,
        task_id=task_id,
        msg_id=msg_id,
        payload=payload,
        node_id=node_id,
        node_context=node_context,
    )
