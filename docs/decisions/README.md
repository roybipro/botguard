# Decisions

Choices made while building that the PRD left open. Add new ones at the end.

## 1. An offline checker is the default (December 2026)

The PRD wants a stranger to see a caught mistake in under a minute, with no setup. An LLM needs a key and costs money. So BotGuard starts with fixed rules that handle the sample shop, and uses an LLM only when one is set. The cost: the rules are weak on real bots, and the README says so.

## 2. Claude is the first LLM provider, behind an interface (December 2026)

The provider is still an open decision in the PRD. One had to be built to test the design. Everything specific to it is in one file, so another can be added without changing the rest.

## 3. Embeddings run locally (December 2026)

A small model inside the worker costs nothing per document and sends no text away. The cost: large documents are slow on a computer without a GPU, so they have their own worker.

## 4. The model never picks the final verdict (December 2026)

The judge reports what it saw, and plain code turns that into a verdict. The trained checker in release 3 can only say supported, contradicted or not found, so it will fit without changes. It also leaves less for hidden instructions to influence.

## 5. Agency IDs exist before accounts (December 2026)

Release 1 has one built-in agency. Filtering by agency from the start is much safer than adding it to every query later.

## 6. The first account takes over the built-in agency (December 2026)

Bots added in release 1 belong to nobody in particular, and whoever runs BotGuard is the first to open it. Giving that person the built-in agency keeps their work without a separate import step. The cost: on a public server, the owner must sign up first.

## 7. A retried night is the same run (December 2026)

A failed nightly run is put back in the queue instead of being replaced by a new one. The answers already paid for are kept, and the database can enforce one run per bot per night.

## 8. Alerts are saved first and sent later (December 2026)

An alert is a database row, written together with the run's score. The scheduler sends it. If the email service is down, nothing is lost, and the results page can show the alert even when no email is set up. The PRD's diagram has the worker sending emails, which would lose one if the worker stopped at the wrong moment.

## 9. Passwords use Python's own scrypt (December 2026)

It is one of the methods OWASP recommends and needs no extra package.
