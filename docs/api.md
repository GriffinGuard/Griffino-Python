# API

## GriffinoClient

`GriffinoClient` 是 SDK 的主入口。

### 构造

```python
client = GriffinoClient()
```

默认从环境变量加载配置，也支持传入自定义 `GriffinoConfig` 和 transport。

### provider

```python
@client.provider(id="ai_chat_model", type="ai.chat.model")
async def handle(ctx: HandlerContext) -> dict:
    ...
```

### consumer

```python
@client.consumer(event="task.completed")
async def handle(ctx: HandlerContext) -> None:
    ...
```

平台发布的生命周期事件投递到插件自建队列 `plugin.{pluginId}.consumer.{event}`（事件名中的 `.` 替换为 `_`）。支持的事件：

| 事件 | 触发时机 | 消息体字段 |
| --- | --- | --- |
| `task.completed` | 蓝图任务成功完成 | `taskId`、`msgId`、`userId`、`event`、`payload`（含 `status`/`outputs`） |
| `task.failed` | 蓝图任务失败 | `taskId`、`msgId`、`userId`、`event`、`payload`（含 `failReason`） |
| `user.config_updated` | 用户保存了该插件的用户配置 | `event`、`userId`、`pluginId`（**不带 `msgId`、不带 `payload`**） |

`user.config_updated` 仅通知"某用户的配置变了"，不携带配置内容；处理器应根据 `ctx.user_id` 自行用 `client.get_user_config(...)` 拉取最新值。该事件的 `ctx.msg_id` 为空字符串、`ctx.payload` 为 `{}`。

### invoke

```python
result = await client.invoke(
    type="ai.chat.model",
    payload={"messages": [...]},
    slot="chat",
    user_id=None,
    task_id=None,
    timeout_ms=None,
)
```

### dispatch

```python
await client.dispatch(
    event="media.video_link",
    payload={"url": "..."},
    user_id=None,
    task_id=None,
)
```

### 生命周期

```python
await client.start()
await client.wait_closed()
await client.close()
```
