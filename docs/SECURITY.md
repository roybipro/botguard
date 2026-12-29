# Security and privacy

Release 1 has no login. Compose opens its ports to this computer only. **Do not put it on a public server until accounts exist.**

## What is protected, and how

| Risk | Protection |
| --- | --- |
| Testing someone else's bot | The user confirms permission for each bot. The time is saved. Questions are sent no faster than the bot's limit |
| Leaked bot keys | Encrypted in the database, never returned by the API, never logged. A redirect to another server does not get the key |
| Leaked LLM key | Typed at a hidden prompt and saved only in `.env`, which git ignores and only your user can read. Set a spending limit on the key as well |
| Requests to internal systems | Private, local and reserved addresses are blocked, also after a redirect. BotGuard connects to the exact address it checked, so changing DNS in between does not help |
| Instructions hidden in documents or answers | They reach the model only as JSON data. The model can return only fixed fields, and BotGuard's own code picks the verdict. This lowers the risk but cannot remove it |
| Invented proof | A quote is shown only if it is really in the document |
| Other websites using your browser | Requests from other origins are refused |
| Runaway costs | Each agency has a monthly check limit, 4,500 by default |

The one exception to the address block is the sample bot, by exact host and port.

## What is sent to an LLM provider

- **offline (default):** nothing.
- **anthropic:** to draft questions, passages from the documents. To check an answer, the question, the expected answer, the bot's answer and the passages compared with it. Never the bot's key or address.

The app's Privacy page shows which provider is in use. The default model, Claude Opus 5.6, requires Anthropic to keep requests for 30 days. Consider this when you choose a provider.

## Deletion

Deleting a bot removes its documents, questions, runs, results and corrections from the database at once. BotGuard makes no backups itself. Whoever hosts it must expire backups within 30 days to meet the PRD.

## Known limits

- Whoever holds both the database and the secret key can read the bot keys. Keep them apart when hosting.
- PDF files are read in the worker, without a separate sandbox.
- The database password in `compose.yaml` is for local use only.

## Report a problem

Use **Report a vulnerability** on the repository's Security tab if it is available. Otherwise contact the owner privately, and do not open a public issue.
