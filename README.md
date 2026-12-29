# BotGuard

BotGuard tests a company's AI chatbot and shows its wrong answers before customers see them.

A shop's refund policy says 7 days, but its chatbot tells a customer 30. BotGuard asks the bot test questions, compares each answer with the shop's own documents, and shows the proof beside every wrong answer.

**Status:** release 1 (the core) works on your own computer. There is no login yet, so do not put it on the internet. See the [roadmap](docs/ROADMAP.md).

## Try it

You need [Docker](https://docs.docker.com/get-started/get-docker/).

```bash
git clone https://github.com/roybipro/botguard.git
cd botguard
docker compose up --build
```

Open <http://localhost:3000> and choose **Run the test**. BotGuard asks a sample shop's chatbot 12 questions and finds its planted mistakes. No account or API key is needed.

The first start downloads images and an embedding model, so it takes a few minutes.

## Test your own bot

1. **Turn on an LLM.** The built-in rules only suit the sample shop. Create a [Claude API key](https://platform.claude.com/settings/keys), run `python3 scripts/use_claude.py` and paste the key when asked. The script tests the key, saves it in `.env` on your computer and restarts BotGuard. Each check then costs money, and text from your documents is sent to Anthropic. Add `--off` to go back. See [Security and privacy](docs/SECURITY.md).
2. **Add the bot** by entering its web API address and key. BotGuard sends a test message first.
3. **Upload the documents** it should follow, as PDF, Markdown or text.
4. **Draft questions**, then approve, edit or reject each one.
5. **Run the test** and read each answer beside its source.

## Verdicts

| Verdict | Meaning | Result |
| --- | --- | --- |
| Supported | The documents back up every claim | Pass |
| Contradicted | The documents say something different | Fail |
| Not found | The answer makes a claim the documents don't cover | Fail |
| Correct refusal | The documents have no answer, and the bot says so | Pass |
| Wrong refusal | The documents have the answer, but the bot says it doesn't know | Fail |
| Error | There was no answer to check | Not scored |

## Documentation

| Read | For |
| --- | --- |
| [Product requirements](docs/PRD.md) | What BotGuard should do and why |
| [Architecture](docs/ARCHITECTURE.md) | How the parts work together |
| [Development](docs/DEVELOPMENT.md) | Setup, tests and settings |
| [API](docs/API.md) | Routes and error codes |
| [Security and privacy](docs/SECURITY.md) | Keys, blocked addresses and what is sent where |
| [Evaluation](docs/EVALUATION.md) | Measuring how often verdicts are right |
| [Roadmap](docs/ROADMAP.md) | What is done, what is next, open decisions |
| [Decisions](docs/decisions/README.md) | Choices made while building, with reasons |
| [AGENTS.md](AGENTS.md) | Rules for Codex, Claude Code, Gemini and other coding agents |

## Licence

No licence has been chosen yet, so all rights are reserved.
