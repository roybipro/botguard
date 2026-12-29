# Development

## Tools

Docker, [uv](https://docs.astral.sh/uv/) and Node.js 26. uv installs Python 3.13 by itself.

## Set up

```bash
docker compose up -d --wait db redis
docker compose exec db createdb -U botguard botguard_test
cd backend && uv sync
cd ../web && npm ci
```

## Run the tests

From `backend/`:

| Command | Does |
| --- | --- |
| `uv run pytest` | All quick tests |
| `uv run pytest -m slow -s` | The speed target (about a minute) and a 10 MB file |
| `uv run ruff check . && uv run ruff format --check .` | Style |
| `uv run mypy` | Types |

The tests erase the database they use, and refuse to run unless its name ends in `_test`.

From `web/`: `npm run lint`, `npm run typecheck`, `npm run build`. `npm run format` fixes style.

GitHub Actions runs all of this on every pull request. It also starts the whole system and runs `scripts/smoke.py`.

## Run the parts without Docker

This gives faster feedback than rebuilding images. Stop the Docker versions first with `docker compose stop web api worker document-worker sample-bot`. Then start each line in its own terminal:

```bash
cd backend && uv run botguard setup && uv run botguard sample-bot
cd backend && BOTGUARD_ALLOWED_INTERNAL_HOSTS=127.0.0.1:9000 uv run botguard api
cd backend && BOTGUARD_ALLOWED_INTERNAL_HOSTS=127.0.0.1:9000 uv run botguard worker
cd web && npm run dev
```

Use a separate database for this if you have also run the full Docker setup. That setup saved the sample bot's Docker address, and its encryption key is in a Docker volume. Create one with `createdb` as above and set `BOTGUARD_DATABASE_URL` on every `botguard` command.

## Use Claude

`python3 scripts/use_claude.py` asks for an API key at a hidden prompt, tests it with one small paid request, saves it in `.env` and restarts BotGuard. `--off` removes it. Without Docker, set `BOTGUARD_LLM_PROVIDER` and `ANTHROPIC_API_KEY` yourself and run `uv run botguard check-llm`.

To use a different Claude model, set `BOTGUARD_LLM_MODEL` in `.env`, set its two prices, and restart.

## Change the database

Edit `models.py`, then from `backend/`:

```bash
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "say what changes" --rev-id 0002
```

Read the generated file before you commit it. A test checks that the migrations and `models.py` agree.

## Settings

All are environment variables, defined in `backend/botguard/config.py`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `BOTGUARD_DATABASE_URL` | local port 55432 | PostgreSQL address |
| `BOTGUARD_REDIS_URL` | local port 56379 | Redis address |
| `BOTGUARD_SECRET_KEY` | empty | Encrypts bot keys. If empty, `BOTGUARD_SECRET_KEY_FILE` is used and created if missing |
| `BOTGUARD_LLM_PROVIDER` | `offline` | `offline` or `anthropic` |
| `BOTGUARD_LLM_MODEL` | `claude-opus-5-6` | Model for drafting and judging |
| `BOTGUARD_LLM_INPUT_PRICE`, `BOTGUARD_LLM_OUTPUT_PRICE` | 4, 20 | US dollars per million tokens, for recording costs. Change them with the model |
| `ANTHROPIC_API_KEY` | empty | Needed for `anthropic` |
| `BOTGUARD_ALLOWED_INTERNAL_HOSTS` | empty | Exact `host:port` pairs exempt from the private-address block. For the sample bot only |
| `BOTGUARD_ALLOWED_HOSTS` | local names | Host names the API answers to |
| `BOTGUARD_ALLOWED_ORIGINS` | empty | Other websites allowed to call the API from a browser |
| `BOTGUARD_RUN_CONCURRENCY` | 8 | Questions in progress at once |
| `API_URL` (web) | `http://localhost:8000` | Where the web app finds the API |

`compose.yaml` passes on only the variables listed in `.env.example`.

## Start again from nothing

`docker compose down --volumes` deletes the database, including every bot and result, and the encryption key.
