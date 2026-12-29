"""The interface every LLM provider implements.

Add a provider by writing one class with these three members and listing it in get_provider().
"""

import enum
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from botguard.config import get_settings


class ProviderError(Exception):
    """The provider failed. The message is safe to show and holds no document text or keys."""


class Claim(enum.StrEnum):
    SUPPORTED = "supported"
    CONTRADICTED = "contradicted"
    NOT_FOUND = "not_found"


@dataclass(frozen=True)
class Passage:
    id: str
    document: str
    text: str


@dataclass(frozen=True)
class DraftedQuestion:
    question: str
    expected_answer: str
    answerable: bool
    passage_id: str | None
    quote: str | None


@dataclass(frozen=True)
class CheckRequest:
    question: str
    expected_answer: str
    bot_answer: str
    evidence: list[Passage]


@dataclass(frozen=True)
class Judgement:
    """What the judge saw. It never names a final verdict; checking/verdicts.py decides that."""

    is_refusal: bool
    claim: Claim
    reason: str
    quote: str | None
    confidence: float
    cost_usd: float = 0.0


class LLMProvider(Protocol):
    @property
    def version(self) -> str:
        """Changes whenever the model, prompt or rules change, so old scores are not compared."""
        ...

    def draft_questions(self, passages: list[Passage], count: int) -> list[DraftedQuestion]: ...

    def judge(self, request: CheckRequest) -> Judgement: ...


@lru_cache
def get_provider() -> LLMProvider:
    settings = get_settings()
    if settings.llm_provider == "anthropic":
        from botguard.llm.anthropic_provider import AnthropicProvider

        return AnthropicProvider(settings)
    from botguard.llm.offline import OfflineProvider

    return OfflineProvider()
