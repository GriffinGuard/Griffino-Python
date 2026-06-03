# Griffino Python SDK 总览

## 1. 项目背景

Griffino 是一个面向家庭和小型工作室的单机插件编排平台。

用户通过可视化蓝图把多个插件连接成自动化工作流。插件之间不直接建立连接，所有通信都必须经过 Griffino 主系统路由。

这套 Python SDK 的目标，就是为 Python 插件开发者提供一层稳定、类型安全、符合 Griffino 主系统约定的开发接口，减少他们直接处理 RabbitMQ、Redis、声明文件和配置解析的负担。

核心原则只有一句话：

- 所有插件间通信均经由 Griffino 主系统路由

## 2. SDK 解决什么问题

在不使用 SDK 的情况下，插件开发者通常需要自己处理：

- RabbitMQ 连接与消息发布/消费
- `invoke` / `dispatch` 消息格式拼装
- `correlation_id` / `reply_to` / 超时控制
- provider 队列监听
- consumer 事件监听
- boot config 与 user config 的类型转换
- `plugin.manifest.json`、`config.boot.json`、`config.user.json`、`plugin.boot.yml` 的生成

SDK 现在把这些事情收敛成统一 API：

- `GriffinoClient`
- `@client.provider()`
- `@client.consumer()`
- `await client.invoke(...)`
- `await client.dispatch(...)`
- `@boot_config`
- `@user_config`
- `griffino config generate ...`

## 3. 通信模型

### 3.1 Capability Call

用于插件内部同步调用其他插件提供的标准能力。

开发者接口：

```python
result = await client.invoke(
    type="ai.chat.model",
    payload={"messages": [...]},
    slot="chat",
)
```

SDK 会自动处理：

- 发送到 `griffino.router`
- routing key：`invoke.griffino.router.{userId}.{capabilityType}.v1`
- `msgId` 生成
- `correlation_id` 匹配
- reply 结果等待
- 超时转换为 `TimeoutError`
- 主系统错误转换为具名异常

### 3.2 Task Dispatch

用于向主系统提交事件，触发蓝图继续执行。

开发者接口：

```python
await client.dispatch(
    event="media.video_link",
    payload={"url": "..."},
)
```

SDK 会自动处理：

- 发送到 `griffino.router`
- routing key：`dispatch.griffino.router.{userId}.{eventType}.v1`
- 异步 fire-and-forget
- 当前 `task_id` 自动透传

### 3.3 Provider

插件声明自己可以处理某个 capability：

```python
@client.provider(id="ai_chat_model", type="ai.chat.model")
async def handle_chat(ctx: HandlerContext) -> dict:
    return {"content": "hello"}
```

SDK 会监听主系统 provisioner 已创建好的 provider 队列：

- `plugin.{pluginId}.{capabilityId}`

并在收到消息后：

- 解析 `HandlerContext`
- 调用 handler
- 将返回值回复到请求方

### 3.4 Consumer

插件监听 Griffino 主系统发出的事件：

```python
@client.consumer(event="task.completed")
async def on_done(ctx: HandlerContext) -> None:
    ...
```

SDK 会监听：

- `plugin.{pluginId}.consumer.{eventName}`（事件名中的 `.` 替换为 `_`）

平台目前发布三类事件：`task.completed`、`task.failed`、`user.config_updated`。其中
`user.config_updated` 的消息体只有 `{event, userId, pluginId}`，**不带 `msgId`、不带
`payload`**——它只通知"某用户配置已变更"，处理器应据 `ctx.user_id` 调用
`client.get_user_config(...)` 拉取最新配置（此时 `ctx.msg_id` 为空串、`ctx.payload` 为 `{}`）。

## 4. 配置系统

### 4.1 Boot Config

管理员级配置，对应 `config.boot.json`。

```python
from griffino import Field, boot_config

@boot_config
class BootConfig:
    api_token: str = Field(
        key="API_TOKEN",
        type="password",
        name="API Token",
        description="API token",
        optional=False,
    )
```

运行时读取：

```python
cfg = await client.get_boot_config(BootConfig)
```

SDK 会从容器环境变量读取值，并自动做类型转换。

### 4.2 User Config

用户级配置，对应 `config.user.json`。

```python
from griffino import Field, user_config

@user_config
class UserConfig:
    preferred_model: str = Field(
        key="PREFERRED_MODEL",
        type="options",
        name="Preferred Model",
        description="Model to use",
        optional=True,
        default="deepseek-chat",
        values=[{"value": "deepseek-chat", "display": "DeepSeek Chat"}],
    )
```

运行时读取：

```python
user_cfg = await client.get_user_config(UserConfig, user_id=ctx.user_id)
```

当前 SDK 已按 Griffino 主系统实现对齐为：

- Redis key：`user:{userId}:plugin:{pluginId}:config`
- Redis value：JSON 字符串

## 5. 声明文件生成

SDK 自带 CLI：

```bash
griffino config generate -a --module plugin
```

可生成：

- `plugin.manifest.json`
- `config.boot.json`
- `config.user.json`
- `plugin.boot.yml`

如果目标文件已存在，SDK 会自动备份为：

- `.1`
- `.2`
- `.3`

不会直接覆盖历史内容。

## 6. 当前生成结果与主系统对齐情况

这轮联调后，生成器已经按 Griffino 当前 Go 主系统对齐了以下关键字段：

- `plugin.manifest.json` 使用 `pluginVersion`
- `config.boot.json` 使用：
  - `GriffinoPluginConfigVersion`
  - `pluginId`
  - `pluginVersion`
  - `name`
  - `site`
  - `services[].configs`
- `config.user.json` 使用：
  - `GriffinoPluginConfigVersion`
  - `pluginId`
  - `pluginVersion`
  - `name`
  - `site`
  - 顶层 `configs`
- consumer capability 生成 `consumesCapabilityType`
- provider capability 生成 `entryPoint.details.requestTopicPattern`

目前 provider `requestTopicPattern` 的生成格式是：

- `invoke.{pluginId}.{capabilityId}.v1`

这正是 Griffino provisioner 当前用于 binding provider 队列的字段来源。

## 7. 运行时环境变量

### 7.1 RabbitMQ

正常运行时，`GriffinoClient()` 默认从环境变量直接读取：

- `RABBITMQ_HOST`
- `RABBITMQ_PORT`
- `RABBITMQ_USER`
- `RABBITMQ_PASSWORD`
- `GRIFFINO_PLUGIN_ID`

### 7.2 Redis

如果使用 user config，SDK 会尝试读取：

- `REDIS_URL`
- 或：
  - `REDIS_HOST`
  - `REDIS_PORT`
  - `REDIS_DB`
  - `REDIS_USER`
  - `REDIS_PASSWORD`

### 7.3 关于 `GRIFFINO_USER_ID`

根据本轮对 Griffino 主系统代码的实际核对：

- 主系统当前并没有 `{{system.user.id}}`
- 也没有确认会在插件启动时自动注入 `GRIFFINO_USER_ID`

因此，SDK 对 `user_id` 的默认解析规则是：

- 在 handler 内优先使用 `ctx.user_id`
- 非 handler 场景才尝试环境变量
- 如果两者都没有，则要求调用方显式传入

## 8. 当前 SDK 已实现的核心能力

- `GriffinoClient` 主入口
- `start()` / `wait_closed()` / `close()` / `run()`
- `invoke()`
- `dispatch()`
- `@client.provider()`
- `@client.consumer()`
- `@client.consumer_capability()`
- `HandlerContext`
- 主系统错误到具名异常映射
- `@boot_config`
- `@user_config`
- Redis user config 读取
- 声明文件自动生成 CLI
- DeepSeek SDK 示例
- mypy strict 通过
- 单元测试与集成测试骨架

## 9. SDK 的几个重要实现细节

### 9.1 `GriffinoClient` 初始化

当前逻辑已经修正为：

- 如果没有显式传 `config`
- 则优先从环境变量读取真实运行时配置
- 只有在“纯声明生成、本地没有环境变量”的情况下，才回退到 placeholder

这避免了插件在真实容器里因为传了 `id=` 就错误跳过环境变量。

### 9.2 Reply 机制

由于 Griffino 当前 RabbitMQ ACL 对插件用户的 `configure` 权限限制较严格，SDK 已改为使用：

- `amq.rabbitmq.reply-to`

也就是 RabbitMQ 的 direct-reply-to 模式。

并且 reply consumer 已处理为：

- `no_ack=True`

避免触发 `reply consumer cannot acknowledge`。

### 9.3 Provider 异常返回

当 provider handler 自身抛异常时，SDK 当前统一回复：

```json
{"error": "provider_execution_failed"}
```

同时在插件本地记录日志。

## 10. DeepSeek 示例

仓库中已经提供一个完整示例：

- [plugin.py](../examples/deepseek_sdk/plugin.py)
- [plugin.manifest.json](../examples/deepseek_sdk/plugin.manifest.json)
- [config.boot.json](../examples/deepseek_sdk/config.boot.json)
- [config.user.json](../examples/deepseek_sdk/config.user.json)
- [plugin.boot.yml](../examples/deepseek_sdk/plugin.boot.yml)
- [Dockerfile](../examples/deepseek_sdk/Dockerfile)

它适合用来做两件事：

- 验证 SDK 与 Griffino 主系统的联调链路
- 作为旧 Python 插件迁移到 SDK 的参考模板

## 11. 当前测试与工程化状态

当前仓库已具备：

- 单元测试
- 集成测试骨架
- mypy strict
- wheel / sdist 构建
- GitHub Actions CI
- 发布文档

本轮联调完成后，本地状态为：

- `pytest` 通过
- `mypy src` 通过
- `make build` 通过

## 12. 迁移另一个 Python 插件时建议的步骤

建议按下面顺序迁移：

1. 先把原插件的“协议层代码”删掉，只保留业务逻辑
2. 用 `GriffinoClient` 重建 provider / consumer
3. 用 `@boot_config` / `@user_config` 重建配置类
4. 用 `griffino config generate -a` 生成声明文件
5. 准备 Dockerfile，把 SDK wheel 打进镜像
6. 在 Griffino 主系统里做 dev start 联调
7. 根据主系统日志继续微调消息 payload 和能力 schema

## 13. 当前文档入口

如果后续要继续开发或回顾实现，可以优先看这些文件：

- [README.md](../README.md)
- [api.md](api.md)
- [architecture.md](architecture.md)
- [integration-testing.md](integration-testing.md)
- [sdk-overview.zh-CN.md](sdk-overview.zh-CN.md)
