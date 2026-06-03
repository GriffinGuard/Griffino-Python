# Release Process

## Local verification

Use the repository virtualenv:

```bash
make typecheck
make test
make compile
make build
```

## Package artifacts

`make build` generates:

- `dist/griffino_sdk-<version>.tar.gz`
- `dist/griffino_sdk-<version>-py3-none-any.whl`

## Suggested release checklist

1. Update version in `pyproject.toml`.
2. Run local verification commands.
3. Confirm generated examples still work:
   `griffino config generate -a --module plugin` in `examples/deepseek_sdk`.
4. Push branch and wait for CI.
5. Publish the wheel and sdist to PyPI.

## Version source

Update both:

- `pyproject.toml`
- `src/griffino/_version.py`

## Notes

- Local builds use `python -m build --no-isolation` to work in restricted environments.
- CI performs an isolated build separately in GitHub Actions.
- A manual publish workflow is available at `.github/workflows/publish.yml`.
