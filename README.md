# BotGuard

BotGuard tests a company's AI chatbot and shows its wrong answers before customers see them.

A shop's refund policy says 7 days, but its chatbot tells a customer 30. BotGuard asks the bot test questions, compares each answer with the shop's own documents, and shows the proof beside every wrong answer.

**Status:** the core, accounts, nightly runs and email alerts work on your own computer. It is not ready for the public internet yet. See [Security and privacy](docs/SECURITY.md) for what is missing and the [roadmap](docs/ROADMAP.md) for what comes next.

## Try it

You need [Docker](https://docs.docker.com/get-started/get-docker/).

```bash
git clone https://github.com/roybipro/botguard.git
cd botguard
docker compose up --build
```

Open <http://localhost:3000>, create an account and choose **Run the test**. BotGuard asks a sample shop's chatbot 12 questions and finds its planted mistakes. The account stays on your computer, and no API key is needed.

The first start downloads images and an embedding model, so it takes a few minutes.

## Test your own bot

1. **Turn on an LLM.** The built-in rules only suit the sample shop. Copy `.env.example` to `.env`, set `BOTGUARD_LLM_PROVIDER=anthropic` and your `ANTHROPIC_API_KEY`, and start again. Each check then costs money, and text from your documents is sent to Anthropic. See [Security and privacy](docs/SECURITY.md).
2. **Add the bot** by entering its web API address and key. BotGuard sends a test message first.
3. **Upload the documents** it should follow, as PDF, Markdown or text.
4. **Draft questions**, then approve, edit or reject each one.
5. **Run the test** and read each answer beside its source.

## Test it every night

New bots are tested every night after 2 am in your time zone, once they have approved questions. Turn this on or off on the bot's page. BotGuard sends an email when the score falls 5 points, when a question that passed now fails, or when a nightly test cannot finish. With an LLM turned on, every nightly test costs money, up to the monthly check limit.

Until you set up an email service, those emails go to a test inbox on your computer at <http://localhost:8025>. [Development](docs/DEVELOPMENT.md#send-real-emails) says how to send real ones.

Your computer must be on, with Docker running. A night it missed is made up when it starts again the same day.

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
