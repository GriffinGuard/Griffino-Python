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

import asyncio
from typing import Any

from griffino import (
    Field,
    GriffinoClient,
    HandlerContext,
    PluginInternationalization,
    PluginPermission,
    boot_config,
    user_config,
)


client = GriffinoClient(
    id="com.morcherlf.deepseek",
    name="DeepSeek AI",
    version="0.1.0",
    description="Provides AI chat model capability via the DeepSeek official API.",
    main_service_id="deepseek-service",
    author="MorCherlf",
    license="MIT",
    site="https://github.com/MorCherlf/Griffino-DeepSeek-Plugin",
    tutorial="https://platform.deepseek.com/api-docs",
    main_system_version=">=0.1.0",
    permissions_requested=(
        PluginPermission(
            name="network.outbound.internet",
            description="Requires internet access to call the DeepSeek API.",
            optional=False,
        ),
    ),
    internationalization=PluginInternationalization(
        default_language="zh-CN",
        supported_languages=("zh-CN", "en-US"),
        localization_files={
            "zh-CN": "i18n/zh_CN.json",
            "en-US": "i18n/en_US.json",
        },
    ),
)


@boot_config
class DeepSeekBootConfig:
    api_key: str = Field(
        key="DEEPSEEK_API_KEY",
        type="password",
        name="DeepSeek API Key",
        description="DeepSeek platform API key.",
        optional=False,
        group="API Configuration",
    )
    model: str = Field(
        key="DEEPSEEK_MODEL",
        type="options",
        name="Default Model",
        description="DeepSeek model used for chat requests.",
        optional=False,
        default="deepseek-chat",
        values=[
            {"value": "deepseek-chat", "display": "DeepSeek-V3 (Recommended)"},
            {"value": "deepseek-reasoner", "display": "DeepSeek-R1 (Reasoning)"},
        ],
        group="API Configuration",
    )
    base_url: str = Field(
        key="DEEPSEEK_BASE_URL",
        name="API Base URL",
        description="Base URL for DeepSeek compatible APIs.",
        optional=True,
        default="https://api.deepseek.com",
        group="API Configuration",
    )
    max_tokens: int = Field(
        key="MAX_TOKENS",
        name="Max Tokens",
        description="Maximum completion tokens per request.",
        optional=True,
        default=4096,
        validation={"minimum": 256, "maximum": 8192},
        group="Model Parameters",
    )
    system_prompt: str = Field(
        key="SYSTEM_PROMPT",
        name="System Prompt",
        description="Global system prompt applied to all users.",
        optional=True,
        default="You are a helpful assistant.",
        group="Model Parameters",
    )


@user_config
class DeepSeekUserConfig:
    user_system_prompt: str = Field(
        key="USER_SYSTEM_PROMPT",
        name="Personal System Prompt",
        description="Prompt appended after the global system prompt.",
        optional=True,
        default="",
        group="Personalization",
    )
    temperature: float = Field(
        key="TEMPERATURE",
        name="Temperature",
        description="Controls response randomness.",
        optional=True,
        default=1.0,
        group="Personalization",
    )
    reply_language: str = Field(
        key="REPLY_LANGUAGE",
        type="options",
        name="Reply Language",
        description="Preferred reply language.",
        optional=True,
        default="auto",
        values=[
            {"value": "auto", "display": "Automatic"},
            {"value": "zh-CN", "display": "Simplified Chinese"},
            {"value": "en-US", "display": "English"},
        ],
        group="Personalization",
    )


@client.provider(
    id="ai_chat_model",
    type="ai.chat.model",
    name="AI Chat Model",
    description="Provides AI chat completion via DeepSeek API.",
    standard_interface_ref="griffino.interfaces.ai.chat@1.0.0",
    timeout_ms=60000,
)
async def handle_chat(ctx: HandlerContext) -> dict[str, Any]:
    from openai import AsyncOpenAI

    boot_cfg = await client.get_boot_config(DeepSeekBootConfig)
    user_cfg = await client.get_user_config(DeepSeekUserConfig, user_id=ctx.user_id)

    messages = ctx.payload.get("messages", [])
    overrides = ctx.payload.get("overrides", {})
    if not isinstance(messages, list):
        raise ValueError("payload.messages must be a list")
    if not isinstance(overrides, dict):
        raise ValueError("payload.overrides must be an object")

    api_client = AsyncOpenAI(
        api_key=boot_cfg.api_key,
        base_url=boot_cfg.base_url,
    )

    final_messages = _build_messages(
        messages=messages,
        system_prompt=boot_cfg.system_prompt,
        user_system_prompt=user_cfg.user_system_prompt,
        reply_language=user_cfg.reply_language,
    )

    temperature_value = overrides.get("temperature", user_cfg.temperature)
    max_tokens_value = overrides.get("maxTokens", boot_cfg.max_tokens)

    response = await api_client.chat.completions.create(
        model=boot_cfg.model,
        messages=final_messages,
        temperature=float(temperature_value),
        max_tokens=int(max_tokens_value),
    )

    content = response.choices[0].message.content or ""
    usage = response.usage

    # Publish the model that served this user's latest request so the platform
    # can render it through the ``last_model`` status view declared below.
    await client.set_state(key="last_model", value=boot_cfg.model, user_id=ctx.user_id)

    if usage is None:
        usage_payload = {
            "promptTokens": 0,
            "completionTokens": 0,
            "totalTokens": 0,
        }
    else:
        usage_payload = {
            "promptTokens": usage.prompt_tokens,
            "completionTokens": usage.completion_tokens,
            "totalTokens": usage.total_tokens,
        }

    return {
        "content": content,
        "model": boot_cfg.model,
        "usage": usage_payload,
    }


@client.action(
    id="clear_last_model",
    name="Clear Last Model",
    description="Reset the recorded last-used model for the current user.",
    confirmation_required=True,
    confirmation_message="Clear the recorded last-used model?",
)
async def clear_last_model(ctx: HandlerContext) -> None:
    # Actions are fire-and-forget. Overwrite the status-view state to a neutral
    # value for the invoking user.
    await client.set_state(key="last_model", value="(cleared)", user_id=ctx.user_id)


# Expose the per-user ``last_model`` state as a key/value status view. The
# platform reads ``plugin:{pluginId}:state:{userId}:last_model`` from Redis.
client.declare_status_view(
    id="last_model",
    name="Last Used Model",
    type="kv",
    redis_key_pattern="last_model",
)


def _build_messages(
    *,
    messages: list[dict[str, Any]],
    system_prompt: str,
    user_system_prompt: str,
    reply_language: str,
) -> list[dict[str, str]]:
    system_parts = [system_prompt]
    if user_system_prompt.strip():
        system_parts.append(user_system_prompt.strip())

    if reply_language == "zh-CN":
        system_parts.append("请始终使用简体中文回复。")
    elif reply_language == "en-US":
        system_parts.append("Always reply in English.")

    final_messages: list[dict[str, str]] = [
        {"role": "system", "content": "\n\n".join(system_parts)}
    ]
    for message in messages:
        role = message.get("role")
        content = message.get("content")
        if role == "system":
            continue
        if not isinstance(role, str) or not isinstance(content, str):
            continue
        final_messages.append({"role": role, "content": content})
    return final_messages


async def main() -> None:
    await client.start()
    try:
        await client.wait_closed()
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
