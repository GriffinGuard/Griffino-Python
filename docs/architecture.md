# Architecture

SDK 目前分成三层：

## 公共 API 层

- `griffino.client`
- `griffino.context`
- `griffino.exceptions`
- `griffino.config`

这一层面向插件开发者，优先保证接口稳定。

## 注册与生命周期层

- `griffino._registry.providers`
- `griffino._registry.consumers`
- `griffino.lifecycle`

负责管理 provider / consumer 注册、客户端运行状态和 handler 执行上下文。

## 传输层

- `griffino._transport.rabbitmq`
- `griffino._transport.codec`
- `griffino._transport.envelopes`

负责 RabbitMQ 连接、消息编解码、协议 envelope 构建和回复路由。

## Provider 的两种调用路径

平台会以两种方式驱动一个 provider，二者由消息是否携带 `reply_to`（以及 `nodeId`）区分，SDK 在同一个 provider handler 上自动适配：

### 1. 同步 invoke（请求/应答）

- 平台（或其它插件经 `client.invoke(...)`）发布到 `invoke.griffino.router.{userId}.{type}.v1`，消息带 `reply_to` 与 `correlation_id`。
- SDK 运行 provider handler，并把返回值作为应答发布回 `reply_to` 队列（沿用相同的 `correlation_id`）。
- 客户端侧 `invoke()` 的超时：调用方显式传入的 `timeout_ms` 优先；否则取匹配该 `type` 的 provider capability 声明的 `timeout_ms`；再否则回退到 `config.invoke_timeout_ms`，并被限制在严格小于平台 provider 应答超时（60s）之内，避免与平台自身超时竞态。

### 2. 蓝图任务节点（task-node）执行

- 平台发布的消息**不带** `reply_to`，但带 `nodeId` 与 `context`（`{taskId, msgId, userId, nodeId, context}`）。
- SDK 运行同一个 provider handler，然后把执行结果作为 `NodeResultEnvelope`（`{taskId, msgId, userId, pluginId, nodeId, ok, output, failReason}`）**dispatch** 回 router，路由键为 `dispatch.griffino.router.{userId}.node.result.v1`。
- handler 成功返回时 `ok=true`、`output` 为返回值；handler 抛出异常时 `ok=false`、`failReason` 为异常信息。
- 节点输入位于 `ctx.node_context`（而非 `ctx.payload`）。

## Actions

- `@client.action(id=..., name=..., description=..., confirmation_required=..., cooldown_ms=...)` 注册一个**即发即弃**的动作处理器。
- 平台为插件预置一个 durable 队列 `action.{pluginId}`，绑定到 `griffino.actions` 交换机（绑定键 `action.{pluginId}.#`）。
- 动作消息的路由键为 `action.{pluginId}.{userId}.{actionId}.v1`；SDK 据此匹配到对应 handler 并执行，不产生应答。
- action 与 statusView 一并写入 manifest 的 `actions` / `statusViews` 段。

## Status Views

- `@client.status_view(...)` / `client.declare_status_view(...)` 声明一个状态视图（`type` 为 `kv` 或 `status`）。
- 运行时通过 `await client.set_state(key=..., value=..., user_id=...)` 写入 Redis 键 `plugin:{pluginId}:state:{userId}:{key}`，平台据此渲染状态视图。

## 重连恢复（reconnect）

- 传输层使用 `aio_pika.connect_robust`，连接/通道/队列均为 robust 对象。
- broker 重连后，aio-pika 会自动重放已记录的队列声明与 `queue.consume(...)`，因此 provider / event / action 消费者无需 SDK 显式重订阅即可恢复。
- 唯一的连接级例外是 `invoke()` 应答所用的 `amq.rabbitmq.reply-to` 伪队列；它在 `start()`（每连接一次）时重新获取，单次 `invoke()` 为短生命周期的请求/应答往返。
