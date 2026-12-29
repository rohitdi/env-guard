# env-guard

Compare `.env` against `.env.example` to catch missing, extra, empty, and duplicate environment variables in CI or local dev.

## Features

- Reports **missing**, **empty**, **extra**, and **duplicate** variables without ever printing secret values.
- Parses comments, inline `#` comments, single/double quotes, escaped characters, `export KEY=`, and `=` inside values.
- `--fix` appends missing keys from `.env.example` safely without touching existing values.
- `--strict` mode for CI pipelines (fails on extra, empty, or duplicate keys too).
- `--format json` output for scripts, plus ANSI color output respecting `NO_COLOR` and non-TTY streams.

![env-guard demo](docs/demo.svg)

## Install

```bash
cd projects/env-guard
python -m venv .venv
# On Windows: .venv\Scripts\activate
# On macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

## Usage

Run against the included sample files:

```bash
env-guard --env examples/.env --example examples/.env.example
```

Sample output:

```text
Missing keys (2):
  - DATABASE_URL
  - FEATURE_FLAGS
Empty keys (1):
  - API_SECRET
Extra keys (1):
  - LEGACY_TOKEN
```

Auto-append missing keys or output JSON:

```bash
env-guard --env examples/.env --example examples/.env.example --format json
env-guard --fix
env-guard --strict
```

### Optional type checks

Start an inline comment in `.env.example` with a type, then run `env-guard --check-types`:

```dotenv
PORT=3000 # @int
API_URL=https://example.org # @url
```

`@int` accepts decimal digits with an optional sign. `@url` requires a scheme and host, without whitespace. Missing keys are reported separately. Present but empty or invalid values fail the check even without `--strict`. Reports show only the key and expected type (`invalid_types` in JSON). Without the flag, comments have no effect on validation.

### Exit codes

| Code | Meaning |
|---|---|
| `0` | All required keys are present and requested type checks pass (and no extra/empty/duplicates if `--strict`). |
| `1` | Missing keys or failed type checks (or extra/empty/duplicates when `--strict` is enabled). |
| `2` | `.env.example` not found or invalid arguments. |

## Running tests

```bash
pytest -q
```

## Contributing

Contributions are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for setup and commit guidelines.

### Good first issues

1. Add `--ignore-extra KEY1,KEY2` to allow known local-only keys even in `--strict` mode.
2. Support multi-line double-quoted values in `parser.py`.

## Roadmap

- [ ] GitHub Actions pre-commit hook example
- [ ] Support comparing against multiple `.env.*` files at once
- [ ] Optional schema validation file (`env.schema.json`)
