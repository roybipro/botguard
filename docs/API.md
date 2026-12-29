# API

Run BotGuard and open <http://localhost:8000/docs> for every field. Sign up or sign in first: both set a cookie that the other routes need. Without it they answer 401.

| Route | Does |
| --- | --- |
| `POST /account` | Create an agency and its account, and sign in |
| `POST /session`, `DELETE /session` | Sign in, sign out |
| `GET /account`, `PATCH /account` | Agency name, time zone, alert emails and password |
| `POST /account/delete` | Delete the agency and everything it has. Needs the password |
| `GET /bots` | List bots |
| `POST /bots` | Send a test message, then add the bot if the reply can be read |
| `GET /bots/{id}` | Get a bot. `has_key` says whether a key is saved; the key is never returned |
| `PATCH /bots/{id}` | Turn nightly runs on or off |
| `DELETE /bots/{id}` | Delete a bot and everything it has |
| `POST /bots/{id}/test` | Send the test message again |
| `GET /bots/{id}/documents` | List documents and their status |
| `POST /bots/{id}/documents` | Upload one file, as the form field `file` |
| `DELETE /documents/{id}` | Delete a document |
| `GET /bots/{id}/search?q=` | Search the documents |
| `POST /bots/{id}/questions/draft` | Start drafting. Watch `drafting_status` on the bot |
| `GET /bots/{id}/questions` | List questions |
| `PATCH /questions/{id}` | Edit, approve or reject a question |
| `POST /bots/{id}/runs` | Start a run |
| `GET /bots/{id}/runs` | List the last 50 runs |
| `GET /runs/{id}?verdict=` | Progress, counts, results and any alert. Results can be filtered |
| `POST /results/{id}/feedback` | Record that a verdict is wrong. It does not change the score |
| `GET /health`, `GET /meta` | Health, and how this copy is set up. No account needed |

## Request and reply formats

A bot's `request_template` is any JSON object with `{{question}}` inside a text value. `reply_path` is the dotted path to the answer. For a bot that copies the OpenAI format:

```json
{
  "name": "Shop bot",
  "url": "https://shop.example/v1/chat/completions",
  "key": "the bot's key",
  "request_template": {"model": "shop", "messages": [{"role": "user", "content": "{{question}}"}]},
  "reply_path": "choices.0.message.content",
  "permission_confirmed": true
}
```

The key is sent as `Authorization: Bearer <key>`. Change `auth_header` and `auth_prefix` if the bot expects something else.

## Errors

Every error has the same shape, and the message can be shown to a user:

```json
{"error": {"code": "key_rejected", "message": "The bot rejected the key (HTTP 401). Check the key."}}
```

| Code | Status | Meaning |
| --- | --- | --- |
| `invalid_input` | 422 | A field is missing or wrong |
| `not_signed_in`, `wrong_sign_in` | 401 | No valid cookie, or a wrong email or password |
| `too_many_attempts` | 429 | 10 wrong passwords. Wait 15 minutes |
| `wrong_password` | 422 | The current password is wrong |
| `email_taken` | 409 | The email already has an account |
| `sign_up_closed` | 403 | `BOTGUARD_ALLOW_SIGN_UP` is false |
| `not_found` | 404 | It does not exist, or belongs to another agency |
| `invalid_address`, `address_not_found`, `address_blocked` | 422 | The bot's address cannot be used |
| `connection_failed`, `timeout`, `bot_failed` | 422 | The bot did not answer properly |
| `key_rejected`, `wrong_address`, `request_rejected`, `redirected` | 422 | The bot refused the request |
| `reply_not_json`, `reply_path_missing`, `reply_not_text`, `reply_too_large` | 422 | The reply could not be read |
| `unsupported_file` | 422 | Not a PDF, Markdown or text file |
| `file_too_large` | 413 | Over 10 MB |
| `no_documents`, `no_questions` | 422 | Something has to be added first |
| `check_limit` | 422 | The month's checks are used up |
| `run_active`, `drafting_active` | 409 | Already in progress |
| `origin_blocked` | 403 | Another website tried to call the API |
| `queue_unavailable` | 503 | Redis cannot be reached |
