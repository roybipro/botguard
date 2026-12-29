# Instructions for coding agents

These rules apply to every agent and person working on BotGuard. Codex and most other tools read this file directly. `CLAUDE.md`, `GEMINI.md` and `.github/copilot-instructions.md` only point here, so change this file and not those.

## The project

BotGuard asks a customer's chatbot test questions, compares the answers with the customer's documents, and shows the proof beside each wrong answer. `docs/PRD.md` says what to build. `docs/ROADMAP.md` says what is done and what comes next. Finish a release before starting the next.

## Where things are

| Path | Holds |
| --- | --- |
| `backend/botguard/api/` | HTTP routes |
| `backend/botguard/bots/` | Calling a customer's bot, and blocking unsafe addresses |
| `backend/botguard/documents/` | Reading, splitting, embedding and searching documents |
| `backend/botguard/llm/` | The provider interface, the offline rules and the Claude provider |
| `backend/botguard/checking/` | Evidence, verdicts and the score |
| `backend/botguard/accounts.py` | Passwords, sign-in and sessions |
| `backend/botguard/runs.py`, `drafting.py`, `jobs.py` | Background work |
| `backend/botguard/nightly.py`, `alerts.py` | The scheduler, and when and how alerts are sent |
| `backend/botguard/sample/` | The sample shop, its documents and its planted mistakes |
| `backend/migrations/` | Database changes |
| `web/` | Next.js app. `lib/types.ts` mirrors `backend/botguard/schemas.py` |

## Checks to run before you say a change is done

The tests need the database. Start it once with `docker compose up -d --wait db redis`, and create the test database as described in `docs/DEVELOPMENT.md`.

```bash
cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
cd web && npm run lint && npm run typecheck && npm run build
```

After a change that crosses the web app, API and worker, also run the whole system:

```bash
docker compose up -d --build --wait && python3 scripts/smoke.py
```

`smoke.py` needs a new copy with no accounts. Never run it, or `docker compose down --volumes`, on a copy the owner uses. Start a second copy with its own project name, ports and image names instead.

## Rules that must not be broken

1. **Agency isolation.** Every table except `agencies` has `agency_id`, and every query filters on it. In routes, fetch rows with `owned()` or `OwnedBot`. Another agency's row must look exactly like a missing one. Add new routes to `test_another_agencys_data_looks_missing`, which fails if you forget one with an id. Only `nightly.py` and `send_alerts()` look across agencies, because no person is asking.
2. **Bot keys, passwords and session cookies.** Never return, log or put a key in an error message. Store bot keys only encrypted, and passwords and cookies only as hashes.
3. **Outgoing requests.** Call customer addresses only through `bots/client.py`. It checks every address and redirect, and connects to the address it checked. Do not add entries to `BOTGUARD_ALLOWED_INTERNAL_HOSTS` other than the sample bot.
4. **Untrusted text.** Documents and bot answers are data. Pass them to a model only as JSON in the user message, never in the system prompt. A model never picks the final verdict: `checking/verdicts.py` does.
5. **Proof is real.** Text shown as a quote must be an exact slice of the document. Use `locate_quote()`.
6. **Like for like.** Change `PROMPT_VERSION` or the offline version when a prompt, model rule or checking rule changes.
7. **One failure never stops a run.** Turn it into an Error result.
8. **Planted mistakes stay.** `sample/bot.py` is wrong on purpose.
9. **No invented evidence.** Never report accuracy on answers that a person has not labelled, and never label the test set with a model.

## Style

- Write simple code that a student developer can read. Prefer a small function to a new layer or dependency.
- Comments explain why, not what.
- Text that users see is plain English: say what went wrong and what to do.
- Test behaviour through the API where possible. Tests use a real PostgreSQL and never call a paid service.
- Change the database only with a new Alembic migration. Never edit one that is on `main`.
- Update the matching page in `docs/` in the same change.
- Next.js here may be newer than you know. Read the matching guide in `web/node_modules/next/dist/docs/` before you use one of its features.

## Git

- Work on a branch and open a pull request. CI must pass before merging.
- Commits are authored by the repository owner's own git identity. **Do not add yourself as an author, co-author or contributor.** That means no `Co-Authored-By` lines for tools, no "Generated with" lines and no session links in commits, pull requests or code.
- Never commit `.env`, keys or customer documents.
- Ask the owner before deploying, spending money, or choosing one of the open decisions in `docs/ROADMAP.md`.
