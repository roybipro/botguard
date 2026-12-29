"""Checks one bot answer against the source documents."""

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session, joinedload

from botguard.checking.verdicts import decide
from botguard.documents.search import search_chunks
from botguard.llm.base import CheckRequest, LLMProvider, Passage
from botguard.models import Chunk, Question, Verdict
from botguard.text import locate_quote

# Used when the judge's quote is not really in the documents.
UNPROVEN_CONFIDENCE = 0.5


@dataclass(frozen=True)
class Checked:
    verdict: Verdict
    reason: str
    source_document: str | None
    source_text: str | None
    source_quote: str | None
    confidence: float
    cost_usd: float


def gather_evidence(session: Session, question: Question, answer: str) -> list[Passage]:
    """The question's own source first, then whatever search finds for the question and answer."""
    chunks: list[Chunk] = []
    if question.chunk_id:
        own = session.get(Chunk, question.chunk_id, options=[joinedload(Chunk.document)])
        if own and own.agency_id == question.agency_id:
            chunks.append(own)
    # Long answers are cut so they cannot drown out the question.
    query = f"{question.text}\n{answer[:1000]}"
    chunks += search_chunks(session, question.agency_id, question.bot_id, query)
    unique: dict[uuid.UUID, Chunk] = {chunk.id: chunk for chunk in chunks}
    return [
        Passage(id=str(chunk.id), document=chunk.document.filename, text=chunk.text)
        for chunk in unique.values()
    ]


def check_answer(
    provider: LLMProvider, question: Question, answer: str, evidence: list[Passage]
) -> Checked:
    judgement = provider.judge(
        CheckRequest(question.text, question.expected_answer, answer, evidence)
    )
    verdict = decide(judgement, question.answerable)
    wanted = judgement.quote
    if verdict == Verdict.WRONG_REFUSAL:
        wanted = question.source_text  # The proof is the answer the bot should have given.
    elif verdict in (Verdict.NOT_FOUND, Verdict.CORRECT_REFUSAL):
        wanted = None  # Nothing in the documents can prove that something is missing.

    source = evidence[0] if evidence else None
    quote = None
    for passage in evidence:
        found = locate_quote(wanted or "", passage.text)
        if found:
            source, quote = passage, found
            break
    confidence = judgement.confidence
    if wanted and not quote:
        confidence = min(confidence, UNPROVEN_CONFIDENCE)
    return Checked(
        verdict=verdict,
        reason=judgement.reason,
        source_document=source.document if source else None,
        source_text=source.text if source else None,
        source_quote=quote,
        confidence=confidence,
        cost_usd=judgement.cost_usd,
    )
