# Changelog

## 0.2.1

- Fixed consumer event decoding so the platform's `user.config_updated` event —
  whose body carries neither `msgId` nor `payload` — can be consumed; a missing
  `msgId` now decodes to an empty string instead of raising
- Documented the full platform consumer event set (`task.completed`,
  `task.failed`, `user.config_updated`) and the payload-less shape of
  `user.config_updated`
- Consumer capabilities now emit a shape-only `entryPoint`, keeping the manifest
  aligned with the platform's non-omitempty capability struct
- Providers can declare a `responseTopicPatternHint` on their entry point

## 0.2.0

- Blueprint task-node execution: provider handlers invoked without a reply
  queue now dispatch a `NodeResultEnvelope` to the router
- Fixed consumer event routing so consumer queues match the platform's
  `plugin.{pluginId}.consumer.{event}` naming and are declared durable
- Complete manifest generation, including capability slots, input/output
  schema references, internationalization, dependencies, actions, and status
  views
- Plugin actions: register fire-and-forget action handlers with optional
  confirmation and cooldown metadata
- Status views: write per-user plugin state to Redis for platform-rendered
  status views via `client.set_state(...)`
- Per-invoke timeout now defaults to the matching provider capability's
  declared timeout, with the config-derived fallback kept strictly below the
  platform's provider reply timeout
- Documented reconnect behavior: robust connection consumers are restored
  automatically after a broker reconnect
- Expanded the opt-in integration suite with task-node, consumer, action, and
  status-view round-trips

## 0.1.0

- Initial Griffino Python SDK release candidate
- Async RabbitMQ transport with `invoke()` and `dispatch()`
- Provider and consumer registration
- Declarative boot config and user config models
- Redis-backed user config loading
- CLI generation for manifest and config files
- DeepSeek SDK example plugin
- Strict mypy, pytest suite, CI workflow, and package build validation
