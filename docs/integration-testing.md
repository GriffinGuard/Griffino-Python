# Integration Testing

The repository includes a placeholder integration test suite under `tests/integration/`.
The suite now includes real RabbitMQ and Redis round-trip tests guarded by an opt-in flag.

To enable integration tests:

1. Start RabbitMQ and Redis for local development.
   You can use `tests/integration/docker-compose.yml`.
2. Export `GRIFFINO_RUN_INTEGRATION_TESTS=1`.
3. Run `pytest tests/integration`.

Alternative:

```bash
make test-integration
```

Recommended future coverage:

- `invoke()` request and reply flow through RabbitMQ
- provider queue consumption and reply publishing
- consumer event queue handling
- Redis-backed `get_user_config()` against a real Redis instance
