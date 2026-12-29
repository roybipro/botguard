"""Turns a judgement into one of the six verdicts, and verdicts into a score."""

from collections.abc import Iterable

from botguard.llm.base import Claim, Judgement
from botguard.models import Verdict

PASSING = frozenset({Verdict.SUPPORTED, Verdict.CORRECT_REFUSAL})


def decide(judgement: Judgement, answerable: bool) -> Verdict:
    """Refusals depend on whether a person approved the question as answerable, not on the judge."""
    if judgement.is_refusal:
        return Verdict.WRONG_REFUSAL if answerable else Verdict.CORRECT_REFUSAL
    return {
        Claim.SUPPORTED: Verdict.SUPPORTED,
        Claim.CONTRADICTED: Verdict.CONTRADICTED,
        Claim.NOT_FOUND: Verdict.NOT_FOUND,
    }[judgement.claim]


def score(verdicts: Iterable[str]) -> float | None:
    """Percentage of checked answers that passed. Errors do not count either way."""
    checked = [verdict for verdict in verdicts if verdict != Verdict.ERROR]
    if not checked:
        return None
    return round(100 * sum(verdict in PASSING for verdict in checked) / len(checked), 1)
