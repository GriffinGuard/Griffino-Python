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

from griffino._transport.codec import decode_json, encode_json, new_message_id


def test_encode_and_decode_json_roundtrip() -> None:
    payload = {"message": "hello", "count": 1}

    encoded = encode_json(payload)
    decoded = decode_json(encoded)

    assert decoded == payload


def test_new_message_id_returns_string() -> None:
    message_id = new_message_id()

    assert isinstance(message_id, str)
    assert len(message_id) > 0
