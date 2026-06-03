# DeepSeek SDK Example

This example shows how to rebuild the existing DeepSeek Griffino plugin with `griffino-sdk`.

## Files

- `plugin.py`: runtime plugin implementation using `GriffinoClient`
- `requirements.txt`: example runtime dependencies
- `Dockerfile`: minimal container image for local verification
- `griffino_sdk-0.1.0-py3-none-any.whl`: local SDK wheel bundled for image build
- `plugin.manifest.json`: generated plugin manifest
- `config.boot.json`: generated boot config declaration
- `config.user.json`: generated per-user config declaration
- `plugin.boot.yml`: generated runtime boot template, adjusted for local verification

## Generate declaration files

Run the CLI from this directory:

```bash
griffino config generate -a --module plugin
```

This will generate:

- `plugin.manifest.json`
- `config.boot.json`
- `config.user.json`
- `plugin.boot.yml`

The repository version already includes generated files you can try directly.

## Expected environment

RabbitMQ is expected to be injected by Griffino at runtime:

- `RABBITMQ_HOST`
- `RABBITMQ_PORT`
- `RABBITMQ_USER`
- `RABBITMQ_PASSWORD`
- `GRIFFINO_PLUGIN_ID`
- `GRIFFINO_USER_ID`

Redis-backed user config is also expected to be injected by Griffino or your runtime:

- `REDIS_URL`
- or `REDIS_HOST` / `REDIS_PORT` / `REDIS_USER` / `REDIS_PASSWORD`

Boot config fields used by this plugin:

- `DEEPSEEK_API_KEY`
- `DEEPSEEK_MODEL`
- `DEEPSEEK_BASE_URL`
- `MAX_TOKENS`
- `SYSTEM_PROMPT`

## Local validation

Recommended local flow:

1. Build the image from this directory:
   `docker build -t griffino-dev/deepseek-plugin:local-latest .`
2. Verify `plugin.manifest.json`, `config.boot.json`, `config.user.json`, and `plugin.boot.yml`.
3. Import this directory as a Griffino plugin and fill in the DeepSeek boot config values.
4. This example `plugin.boot.yml` declares the required RabbitMQ/Redis system injection variables plus plugin-specific boot config values.
