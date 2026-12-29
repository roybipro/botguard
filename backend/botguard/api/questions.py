"""Routes for drafting and reviewing test questions."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter
from sqlalchemy import func, or_, select, update

from botguard.api.deps import AgencyId, Db, OwnedBot, owned
from botguard.errors import UserError
from botguard.jobs import draft_questions_job, enqueue
from botguard.models import Bot, Chunk, DraftingStatus, Question
from botguard.runs import RUN_TIMEOUT
from botguard.schemas import BotOut, DraftRequest, QuestionOut, QuestionUpdate

router = APIRouter(tags=["questions"])


@router.get("/bots/{bot_id}/questions")
def list_questions(bot: OwnedBot, session: Db) -> list[QuestionOut]:
    questions = session.scalars(
        select(Question)
        .where(Question.agency_id == bot.agency_id, Question.bot_id == bot.id)
        .order_by(Question.created_at, Question.id)
    )
    return [QuestionOut.model_validate(question) for question in questions]


@router.post("/bots/{bot_id}/questions/draft", status_code=202)
def draft(bot: OwnedBot, body: DraftRequest, session: Db) -> BotOut:
    """Start drafting in the background. The bot's drafting_status shows when it is done."""
    indexed = session.scalar(
        select(func.count())
        .select_from(Chunk)
        .where(Chunk.agency_id == bot.agency_id, Chunk.bot_id == bot.id)
    )
    if not indexed:
        raise UserError("no_documents", "Upload a document and wait until it is ready first.")
    # One statement, so two clicks cannot both start drafting.
    started = session.scalar(
        update(Bot)
        .where(
            Bot.id == bot.id,
            or_(
                Bot.drafting_status != DraftingStatus.WORKING,
                Bot.drafting_started_at < datetime.now(UTC) - RUN_TIMEOUT * 2,
            ),
        )
        .values(
            drafting_status=DraftingStatus.WORKING,
            drafting_error=None,
            drafting_started_at=datetime.now(UTC),
        )
        .returning(Bot.id)
    )
    session.commit()
    if started is None:
        raise UserError("drafting_active", "Questions are already being drafted.", 409)
    enqueue(draft_questions_job, bot.id, body.count)
    session.refresh(bot)
    return BotOut.of(bot)


@router.patch("/questions/{question_id}")
def update_question(
    question_id: uuid.UUID, body: QuestionUpdate, session: Db, agency_id: AgencyId
) -> QuestionOut:
    question = owned(session, Question, question_id, agency_id, "question")
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(question, field, value)
    session.commit()
    return QuestionOut.model_validate(question)
