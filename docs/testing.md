# Testing

测试分两类：

## 单元测试

当前主要使用 fake transport 验证：

- 默认 `user_id` / `task_id` 透传
- 错误映射
- 生命周期行为
- 注册器行为

## 后续集成测试

后续建议增加基于 Docker RabbitMQ 的集成测试，覆盖：

- `invoke()` reply queue 流程
- provider reply
- consumer 消息消费
- broker 断线重连
