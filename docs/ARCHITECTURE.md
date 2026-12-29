# Architecture

![The worker runs every test outside the web request](images/architecture.png)

The picture shows the full plan from the PRD. Release 1 has the web app, API, database, job queue, worker, customer bot and LLM provider. The scheduler, email service and trained checker come later.

## Services

`compose.yaml` starts these:

| Service | Does |
| --- | --- |
| `web` | Next.js pages on port 3000. Passes `/api/*` on to the API |
| `api` | FastAPI on port 8000, with interactive docs at `/docs` |
| `worker` | Takes jobs from the `tests` queue: test runs and question drafting |
| `document-worker` | Takes jobs from the `documents` queue, so a long file cannot delay a run |
| `sample-bot` | The sample shop's chatbot |
| `setup` | Runs once at each start: creates the encryption key, updates tables, adds the sample shop |
| `db` | PostgreSQL with pgvector, on port 55432 |
| `redis` | The job queue, on port 56379 |

All ports are open to this computer only.

## A document's path

1. The API checks the type and size, saves the file and queues a job.
2. The worker extracts the text and splits it into passages of up to 900 characters. Each passage is an exact slice of the text.
3. A small model on this machine (`bge-small-en-v1.5`) turns each passage into an embedding. No text leaves the machine at this step.
4. The passages are saved and the uploaded file is discarded.

Embedding is the slow part. On an 8-core laptop it handled about 8 long passages a second, so a normal policy takes seconds, while 10 MB of plain text (about 12,000 passages) should take around 25 minutes.

## A test run's path

1. The API checks that there are approved questions, that the monthly limit allows them, and that the bot has no other active run. A database index enforces the last one.
2. The worker asks up to 8 questions at once, no faster than the bot's limit. Each call times out after 30 seconds and is retried twice if the failure may be temporary.
3. For each answer, search finds the source text. It ranks passages by embeddings and by keywords, then merges both rankings. The question's own source passage always comes first.
4. The provider's `judge()` says whether the answer is a refusal, and whether its claims are supported, contradicted or not found.
5. `checking/verdicts.py` turns that into a verdict. A refusal is right or wrong depending on whether a person approved the question as answerable.
6. The result is saved with a copy of the question, so later edits do not change old results.
7. The score is passed answers divided by checked answers. Errors are left out.

If a job runs twice, it skips questions that already have a result. If the worker dies, the run is marked as failed and can be started again.

## Providers

`llm/base.py` defines `LLMProvider`, with `version`, `draft_questions()` and `judge()`.

- **offline:** fixed rules that compare numbers, yes/no wording and shared words. Free and repeatable, but it misses mistakes that need real reading.
- **anthropic:** the Claude API with structured output. If a safety filter declines a request, the API retries it on another model.

To add another provider, write one class with those three members and add it to `get_provider()` and `Settings.llm_provider`. Also update the privacy page in `web/app/privacy/page.tsx`. The trained checker in release 3 fits the same interface.

## Data

`backend/botguard/models.py` is the source of truth. The tables follow the PRD: `agencies`, `bots`, `documents`, `chunks`, `questions`, `runs`, `results` and `feedback`. `users` arrives with accounts in release 2. Until then, everything belongs to one built-in agency, returned by `current_agency()` in `api/deps.py`.
