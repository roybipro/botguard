"""Drafts test questions from a bot's documents, for a person to approve."""

import logging
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from botguard.llm.base import LLMProvider, Passage, ProviderError
from botguard.models import Bot, Chunk, DraftingStatus, Question, QuestionStatus
from botguard.text import clean, locate_quote

log = logging.getLogger(__name__)

PASSAGES_PER_CALL = 8
QUESTIONS_PER_CALL = 10


def draft_questions(session: Session, provider: LLMProvider, bot_id: uuid.UUID, count: int) -> None:
    bot = session.get(Bot, bot_id)
    if bot is None or bot.drafting_status != DraftingStatus.WORKING:
        return
    try:
        added = _draft(session, provider, bot, count)
    except ProviderError as error:
        session.rollback()
        _finish(session, bot, str(error))
        return
    _finish(session, bot, None if added else "No new questions could be drafted.")


def _finish(session: Session, bot: Bot, error: str | None) -> None:
    bot.drafting_status = DraftingStatus.FAILED if error else DraftingStatus.IDLE
    bot.drafting_error = error
    session.commit()


def _draft(session: Session, provider: LLMProvider, bot: Bot, count: int) -> int:
    chunks = session.scalars(
        select(Chunk)
        .where(Chunk.agency_id == bot.agency_id, Chunk.bot_id == bot.id)
        .order_by(Chunk.document_id, Chunk.position)
        .options(joinedload(Chunk.document))
    ).all()
    if not chunks:
        return 0

    # Replace earlier drafts, but keep everything a person has already decided on.
    session.execute(
        delete(Question).where(
            Question.agency_id == bot.agency_id,
            Question.bot_id == bot.id,
            Question.status == QuestionStatus.DRAFT,
        )
    )
    seen = {
        _key(text)
        for text in session.scalars(
            select(Question.text).where(
                Question.agency_id == bot.agency_id, Question.bot_id == bot.id
            )
        )
    }
    added = 0
    for batch, wanted in plan_batches(list(chunks), count):
        # Short ids cost less and are easier for a model to copy than UUIDs.
        by_id = {f"p{number}": chunk for number, chunk in enumerate(batch, start=1)}
        passages = [
            Passage(id=key, document=chunk.document.filename, text=chunk.text)
            for key, chunk in by_id.items()
        ]
        for draft in provider.draft_questions(passages, wanted):
            text = clean(draft.question).strip()
            if not text or _key(text) in seen:
                continue
            chunk = by_id.get(draft.passage_id or "") if draft.answerable else None
            quote = locate_quote(draft.quote or "", chunk.text) if chunk else None
            if draft.answerable and not quote:
                log.info("dropped a drafted question whose quote is not in the source")
                continue
            seen.add(_key(text))
            session.add(
                Question(
                    agency_id=bot.agency_id,
                    bot_id=bot.id,
                    text=text,
                    expected_answer=clean(draft.expected_answer).strip(),
                    answerable=draft.answerable,
                    source_document=chunk.document.filename if chunk else None,
                    source_text=quote,
                    chunk_id=chunk.id if chunk else None,
                )
            )
            added += 1
    return added


def plan_batches(chunks: list[Chunk], count: int) -> list[tuple[list[Chunk], int]]:
    """Share count questions across calls, spreading them over all the documents."""
    calls = -(-count // QUESTIONS_PER_CALL)
    size = min(PASSAGES_PER_CALL, max(1, -(-len(chunks) // calls)))
    step = max(1, len(chunks) // calls)
    batches = []
    for call in range(calls):
        start = (call * step) % len(chunks)
        wanted = min(QUESTIONS_PER_CALL, count - call * QUESTIONS_PER_CALL)
        batches.append((chunks[start : start + size], wanted))
    return batches


def _key(text: str) -> str:
    return " ".join(text.lower().split()).rstrip("?.! ")
