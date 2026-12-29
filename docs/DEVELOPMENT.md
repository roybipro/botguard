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

## Accounts

The first account takes over the built-in agency, so sign up before you give anyone else the address. To refuse other accounts, set `BOTGUARD_ALLOW_SIGN_UP=false`.

If someone forgets their password, set a new one:

```bash
docker compose exec api botguard reset-password someone@agency.example
```

`scripts/smoke.py` creates the first account and deletes it again. It refuses to run on a copy that is already in use.

## Send real emails

Alerts go to a test inbox at <http://localhost:8025>. To send them to real people, get SMTP details from an email service, fill in the six `BOTGUARD_SMTP_*` and `BOTGUARD_EMAIL_FROM` lines in `.env`, and run `docker compose up -d`.

## Run the parts without Docker

This gives faster feedback than rebuilding images. Stop the Docker versions first with `docker compose stop web api worker document-worker scheduler sample-bot`. Then start each line in its own terminal:

```bash
cd backend && uv run botguard setup && uv run botguard sample-bot
cd backend && BOTGUARD_ALLOWED_INTERNAL_HOSTS=127.0.0.1:9000 uv run botguard api
cd backend && BOTGUARD_ALLOWED_INTERNAL_HOSTS=127.0.0.1:9000 uv run botguard worker
cd backend && uv run botguard scheduler
cd web && npm run dev
```

Use a separate database for this if you have also run the full Docker setup. That setup saved the sample bot's Docker address, and its encryption key is in a Docker volume. Create one with `createdb` as above and set `BOTGUARD_DATABASE_URL` on every `botguard` command.

## Change the database

Edit `models.py`, then from `backend/`:

```bash
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "say what changes" --rev-id 0003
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
| `BOTGUARD_PUBLIC_URL` | `http://localhost:3000` | Address used in emails. If it starts with `https://`, the sign-in cookie is sent only over HTTPS |
| `BOTGUARD_ALLOW_SIGN_UP` | `true` | Whether more accounts can be made after the first |
| `BOTGUARD_SMTP_HOST` | empty | Email server. Empty means no email. `compose.yaml` uses the test inbox |
| `BOTGUARD_SMTP_PORT`, `BOTGUARD_SMTP_SECURITY` | 587, `starttls` | Security is `starttls`, `tls` or `none` |
| `BOTGUARD_SMTP_USERNAME`, `BOTGUARD_SMTP_PASSWORD` | empty | Email server sign-in |
| `BOTGUARD_EMAIL_FROM` | a made-up address | Sender of alert emails |
| `BOTGUARD_RUN_CONCURRENCY` | 8 | Questions in progress at once |
| `API_URL` (web) | `http://localhost:8000` | Where the web app finds the API |

`compose.yaml` passes on only the variables listed in `.env.example`.

## Start again from nothing

`docker compose down --volumes` deletes the database, including every bot and result, and the encryption key.
