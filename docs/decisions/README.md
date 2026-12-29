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
