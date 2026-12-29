# Security and privacy

Compose opens BotGuard's ports to this computer only. **Before you put it on a public server:**

- Serve it over HTTPS and set `BOTGUARD_PUBLIC_URL` to the https address, so the sign-in cookie is never sent in the open.
- Create the first account yourself before anyone else can reach it. It takes over whatever is already there.
- Set `BOTGUARD_ALLOW_SIGN_UP=false` unless you want strangers to use your LLM key. The missing pieces for open sign-up are under [Known limits](#known-limits).

## What is protected, and how

| Risk | Protection |
| --- | --- |
| Seeing another agency's data | Every query filters by the signed-in agency. A test tries every route that takes an id as a second agency, and fails if a new route is left out |
| Stolen passwords | Saved as salted scrypt hashes. Ten wrong tries lock the account for 15 minutes |
| Stolen sign-ins | The cookie is hidden from scripts and lasts 30 days. The database holds only a hash of it. Changing the password ends every other sign-in |
| Testing someone else's bot | The user confirms permission for each bot. The time is saved. Questions are sent no faster than the bot's limit |
| Leaked bot keys | Encrypted in the database, never returned by the API, never logged. A redirect to another server does not get the key |
| Requests to internal systems | Private, local and reserved addresses are blocked, also after a redirect. BotGuard connects to the exact address it checked, so changing DNS in between does not help |
| Instructions hidden in documents or answers | They reach the model only as JSON data. The model can return only fixed fields, and BotGuard's own code picks the verdict. This lowers the risk but cannot remove it |
| Invented proof | A quote is shown only if it is really in the document |
| Other websites using your browser | Requests from other origins are refused, and the cookie is not sent with them |
| Runaway costs | Each agency has a monthly check limit, 4,500 by default |

The one exception to the address block is the sample bot, by exact host and port.

## What is sent to an LLM provider

- **offline (default):** nothing.
- **anthropic:** to draft questions, passages from the documents. To check an answer, the question, the expected answer, the bot's answer and the passages compared with it. Never the bot's key or address.

The app's Privacy page shows which provider is in use. The default model, Claude Opus 5.6, requires Anthropic to keep requests for 30 days. Consider this when you choose a provider.

## What an alert email holds

The bot's name, its scores, the questions that broke and a link. Bot answers and document text are left out. It goes through the email service you set up.

## Deletion

Deleting an account removes its agency, bots and everything below at once.

Deleting a bot removes its documents, questions, runs, results and corrections from the database at once. BotGuard makes no backups itself. Whoever hosts it must expire backups within 30 days to meet the PRD.

## Known limits

- Email addresses are not confirmed. Someone could sign up with another person's address, and alerts would go there.
- A forgotten password can be reset only by whoever runs the server.
- Nothing limits how many accounts one person makes, and each gets its own monthly check limit.
- Sign-up says when an email already has an account, and someone who knows an email can lock that account for 15 minutes at a time.
- Whoever holds both the database and the secret key can read the bot keys. Keep them apart when hosting.
- PDF files are read in the worker, without a separate sandbox.
- The database password in `compose.yaml` is for local use only.

## Report a problem

Use **Report a vulnerability** on the repository's Security tab if it is available. Otherwise contact the owner privately, and do not open a public issue.
