# CI

The repository includes a GitHub Actions workflow at `.github/workflows/ci.yml`.

## Unit pipeline

The unit job runs on Python 3.11, 3.12, and 3.13 and checks:

- `mypy src`
- `pytest`
- `python -m build`

## Integration pipeline

The integration job starts RabbitMQ and Redis as GitHub Actions services and runs:

```bash
pytest tests/integration -vv
```

with `GRIFFINO_RUN_INTEGRATION_TESTS=1`.

## Local shortcuts

You can use the repository `Makefile`:

- `make typecheck`
- `make test`
- `make test-unit`
- `make test-integration`
- `make compile`
- `make build`

`make build` uses `python -m build --no-isolation` so local builds can reuse the
repository virtualenv instead of downloading backend dependencies again.
