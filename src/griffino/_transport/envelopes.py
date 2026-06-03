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

from typing import Any


def build_invoke_envelope(
    *,
    task_id: str | None,
    msg_id: str,
    user_id: str,
    plugin_id: str,
    payload: dict[str, Any],
    slot: str | None,
) -> dict[str, Any]:
    envelope: dict[str, Any] = {
        "taskId": task_id,
        "msgId": msg_id,
        "userId": user_id,
        "pluginId": plugin_id,
        "payload": payload,
    }
    if slot is not None:
        envelope["slot"] = slot
    return envelope


def build_dispatch_envelope(
    *,
    task_id: str | None,
    msg_id: str,
    user_id: str,
    plugin_id: str,
    event: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    return {
        "taskId": task_id,
        "msgId": msg_id,
        "userId": user_id,
        "pluginId": plugin_id,
        "event": event,
        "payload": payload,
    }


def build_node_result_envelope(
    *,
    task_id: str | None,
    msg_id: str,
    user_id: str,
    plugin_id: str,
    node_id: str,
    ok: bool,
    output: dict[str, Any],
    fail_reason: str | None = None,
) -> dict[str, Any]:
    envelope: dict[str, Any] = {
        "taskId": task_id,
        "msgId": msg_id,
        "userId": user_id,
        "pluginId": plugin_id,
        "nodeId": node_id,
        "ok": ok,
        "output": output,
    }
    if fail_reason is not None:
        envelope["failReason"] = fail_reason
    return envelope


def build_provider_error(error: str) -> dict[str, str]:
    return {"error": error}

