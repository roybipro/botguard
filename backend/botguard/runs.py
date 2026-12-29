"""Starts test runs and carries them out."""

import logging
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import ColumnElement, and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from botguard.alerts import alert_if_worse
from botguard.bots.client import BotConnection, BotError, ask, connection_for
from botguard.checking.check import check_answer, gather_evidence
from botguard.checking.verdicts import score
from botguard.config import Settings
from botguard.errors import UserError, not_found
from botguard.llm.base import LLMProvider, ProviderError
from botguard.models import (
    ACTIVE_RUN,
    Agency,
    Bot,
    Question,
    QuestionStatus,
    Result,
    Run,
    RunStatus,
    Verdict,
)

log = logging.getLogger(__name__)

RUN_TIMEOUT = timedelta(minutes=30)
# Many bots can be queued at the same hour, so a nightly run may wait longer for its turn.
NIGHTLY_WAIT = timedelta(hours=6)
STOPPED = "The run stopped before it finished."
NO_ANSWERS = "None of the bot’s answers could be checked. See the errors below."


class RateLimiter:
    """Spaces calls evenly, across threads, so a customer's bot is never flooded."""

    def __init__(
        self,
        per_minute: int,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._interval = 60 / per_minute
        self._clock = clock
        self._sleep = sleep
        self._next = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            slot = max(self._clock(), self._next)
            self._next = slot + self._interval
        delay = slot - self._clock()
        if delay > 0:
            self._sleep(delay)


def start_run(
    session: Session,
    agency_id: uuid.UUID,
    bot_id: uuid.UUID,
    version: str,
    night: date | None = None,
) -> Run:
    bot = session.scalar(select(Bot).where(Bot.id == bot_id, Bot.agency_id == agency_id))
    if bot is None:
        raise not_found("bot")
    expire_stuck_runs(session, Run.agency_id == agency_id, Run.bot_id == bot_id)

    total = (
        session.scalar(
            select(func.count()).select_from(Question).where(*_approved(agency_id, bot_id))
        )
        or 0
    )
    if total == 0:
        raise UserError("no_questions", "Approve at least one question before starting a run.")
    # Locking the agency row stops two runs from both taking the last of the allowance.
    agency = session.scalars(select(Agency).where(Agency.id == agency_id).with_for_update()).one()
    left = agency.monthly_check_limit - checks_this_month(session, agency_id)
    if total > left:
        raise UserError(
            "check_limit",
            f"This run needs {total} checks, but only {max(left, 0)} of this month’s "
            f"{agency.monthly_check_limit} are left.",
        )
    run = Run(
        agency_id=agency_id,
        bot_id=bot_id,
        total_questions=total,
        checker_version=version,
        night=night,
    )
    session.add(run)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise UserError("run_active", "This bot already has a run in progress.", 409) from error
    return run


def checks_this_month(session: Session, agency_id: uuid.UUID) -> int:
    """Checks used this month, counting every run in full.

    Deleting a bot deletes its runs, which gives their checks back. Billing (release 3) needs a
    separate usage record.
    """
    month = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    used = session.scalar(
        select(func.coalesce(func.sum(Run.total_questions), 0)).where(
            Run.agency_id == agency_id, Run.created_at >= month
        )
    )
    return int(used or 0)


def expire_stuck_runs(session: Session, *which: ColumnElement[bool]) -> None:
    """A worker that was killed cannot mark its run as failed, so clean up after it."""
    now = datetime.now(UTC)
    waiting = Run.status == RunStatus.QUEUED
    began = func.coalesce(Run.started_at, Run.queued_at)
    session.execute(
        update(Run)
        .where(
            *which,
            Run.status.in_(ACTIVE_RUN),
            or_(
                and_(~waiting, began < now - RUN_TIMEOUT * 2),
                and_(waiting, Run.night.is_(None), Run.queued_at < now - RUN_TIMEOUT * 2),
                and_(waiting, Run.queued_at < now - NIGHTLY_WAIT),
            ),
        )
        .values(status=RunStatus.FAILED, error=STOPPED, finished_at=now)
    )


def fail_run(session: Session, run_id: uuid.UUID, message: str) -> None:
    session.execute(
        update(Run)
        .where(Run.id == run_id, Run.status.in_(ACTIVE_RUN))
        .values(status=RunStatus.FAILED, error=message, finished_at=datetime.now(UTC))
    )
    session.commit()


def execute_run(
    open_session: Callable[[], Session],
    provider: LLMProvider,
    settings: Settings,
    run_id: uuid.UUID,
) -> None:
    """Ask, check and save every approved question. Running it twice adds no duplicates."""
    with open_session() as session:
        run = session.get(Run, run_id)
        if run is None or run.status not in ACTIVE_RUN:
            return
        bot = session.get_one(Bot, run.bot_id)
        connection = connection_for(bot)
        done = session.scalars(select(Result.question_id).where(Result.run_id == run_id)).all()
        questions = session.scalars(
            select(Question)
            .where(*_approved(run.agency_id, run.bot_id), Question.id.not_in(done))
            .order_by(Question.created_at, Question.id)
            .limit(max(run.total_questions - len(done), 0))
        ).all()
        run.status = RunStatus.RUNNING
        run.started_at = run.started_at or datetime.now(UTC)
        session.commit()

    limiter = RateLimiter(bot.requests_per_minute)

    def work(question: Question) -> None:
        limiter.wait()
        with open_session() as session:
            result = _test_question(session, provider, settings, connection, question)
            result["run_id"] = run_id
            session.execute(
                insert(Result)
                .values(id=uuid.uuid4(), created_at=datetime.now(UTC), **result)
                .on_conflict_do_nothing(constraint="uq_results_run_question")
            )
            session.commit()

    with ThreadPoolExecutor(max_workers=settings.run_concurrency) as pool:
        # list() raises here if saving a result failed, so the run is not reported as complete.
        list(pool.map(work, questions))

    with open_session() as session:
        run = session.get(Run, run_id)
        if run is None:  # The bot was deleted while its run was in progress.
            return
        verdicts = session.scalars(select(Result.verdict).where(Result.run_id == run_id)).all()
        run.score = score(verdicts)
        run.finished_at = datetime.now(UTC)
        if run.night and run.score is None:
            # The bot is probably down. Failing the run makes the scheduler try again soon.
            run.status, run.error = RunStatus.FAILED, NO_ANSWERS
        else:
            run.status = RunStatus.COMPLETED
            alert_if_worse(session, run, settings)
        session.commit()
        log.info("run %s finished with %d results", run_id, len(verdicts))


def _test_question(
    session: Session,
    provider: LLMProvider,
    settings: Settings,
    connection: BotConnection,
    question: Question,
) -> dict[str, object]:
    """Test one question. Any failure becomes an Error result, so the run carries on."""
    row: dict[str, object] = {
        "agency_id": question.agency_id,
        "question_id": question.id,
        "question_text": question.text,
        "expected_answer": question.expected_answer,
        "verdict": Verdict.ERROR,
        "cost_usd": 0.0,
    }
    try:
        reply = ask(connection, question.text, settings)
        row |= {"bot_answer": reply.text, "response_ms": reply.response_ms}
        evidence = gather_evidence(session, question, reply.text)
        # Give the database connection back while the slow judge works.
        session.commit()
        checked = check_answer(provider, question, reply.text, evidence)
    except (BotError, UserError) as error:
        return row | {"reason": error.message}
    except ProviderError as error:
        return row | {"reason": f"BotGuard could not check this answer. {error}"}
    except Exception:
        log.exception("question %s failed", question.id)
        session.rollback()
        return row | {"reason": "BotGuard could not check this answer."}
    return row | {
        "verdict": checked.verdict,
        "reason": checked.reason,
        "source_document": checked.source_document,
        "source_text": checked.source_text,
        "source_quote": checked.source_quote,
        "confidence": checked.confidence,
        "cost_usd": checked.cost_usd,
    }


def _approved(agency_id: uuid.UUID, bot_id: uuid.UUID) -> tuple[ColumnElement[bool], ...]:
    return (
        Question.agency_id == agency_id,
        Question.bot_id == bot_id,
        Question.status == QuestionStatus.APPROVED,
    )
