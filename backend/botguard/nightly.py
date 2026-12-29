"""The scheduler: starts nightly runs, retries the ones that fail, and sends alerts.

It looks at every agency's bots, because no person is asking. Each step passes the bot's own
agency_id on, so the work itself never crosses agencies.
"""

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, aliased

from botguard.alerts import alert_unfinished, send_alerts
from botguard.config import Settings, get_settings
from botguard.db import new_session
from botguard.errors import UserError
from botguard.jobs import enqueue, execute_run_job
from botguard.llm.base import get_provider
from botguard.models import Agency, Alert, Bot, Result, Run, RunStatus, Verdict
from botguard.runs import expire_stuck_runs, start_run

log = logging.getLogger(__name__)

START_HOUR = 2  # In the agency's own time zone.
MAX_ATTEMPTS = 3
RETRY_AFTER = timedelta(minutes=10)
# A failed night is retried only until the next one is near.
STILL_TONIGHT = timedelta(hours=20)


def run_scheduler() -> None:
    log.info("scheduler started")
    while True:
        tick(datetime.now(UTC))
        time.sleep(60 - time.time() % 60)


def tick(now: datetime) -> None:
    """One minute's work. A step that breaks does not stop the others or the next minute."""
    settings = get_settings()
    steps: list[Callable[[Session], None]] = [
        lambda session: start_nightly_runs(session, now),
        lambda session: retry_failed_runs(session, now),
        lambda session: report_unfinished_runs(session, settings, now),
        lambda session: send_alerts(session, settings),
    ]
    for step in steps:
        try:
            with new_session() as session:
                step(session)
        except Exception:
            log.exception("a scheduler step failed")


def night_start(now: datetime, timezone: str) -> datetime:
    """When the latest night began: the last time it was 2 am in this time zone."""
    zone = ZoneInfo(timezone)
    start = now.astimezone(zone).replace(hour=START_HOUR, minute=0, second=0, microsecond=0, fold=0)
    # Compare in UTC, because clock changes make local times jump.
    if start.astimezone(UTC) > now:
        start -= timedelta(days=1)
    return start


def start_nightly_runs(session: Session, now: datetime) -> None:
    bots = session.execute(
        select(Bot, Agency.timezone)
        .join(Agency, Agency.id == Bot.agency_id)
        .where(Bot.nightly_from.is_not(None))
        .order_by(Bot.created_at)
    ).all()
    for bot, timezone in bots:
        start = night_start(now, timezone)
        if bot.nightly_from is None or bot.nightly_from > start.astimezone(UTC):
            continue
        night = start.date()
        if session.scalar(select(Run.id).where(Run.bot_id == bot.id, Run.night == night)):
            continue
        # Read these first: a refused run rolls the session back.
        bot_id, agency_id, version = bot.id, bot.agency_id, get_provider().version
        try:
            run = start_run(session, agency_id, bot_id, version, night)
        except UserError as error:
            session.rollback()
            if error.code == "no_questions":
                # Nothing to test tonight. Questions approved later today wait for the next night.
                session.execute(update(Bot).where(Bot.id == bot_id).values(nightly_from=now))
            elif error.code == "check_limit":
                # Save it as a failed run, so the user can see why there are no results.
                session.add(
                    Run(
                        agency_id=agency_id,
                        bot_id=bot_id,
                        night=night,
                        status=RunStatus.FAILED,
                        error=error.message,
                        attempts=MAX_ATTEMPTS,
                        total_questions=0,
                        checker_version=version,
                        finished_at=now,
                    )
                )
            # Otherwise a run is already in progress, and the next minute tries again.
            session.commit()
            continue
        _enqueue(run)


def retry_failed_runs(session: Session, now: datetime) -> None:
    """Continue a failed nightly run. It stays one run and keeps the answers it already has."""
    expire_stuck_runs(session)
    session.commit()
    failed = session.scalars(
        select(Run).where(
            Run.night.is_not(None),
            Run.status == RunStatus.FAILED,
            Run.attempts < MAX_ATTEMPTS,
            Run.finished_at < now - RETRY_AFTER,
            Run.created_at > now - STILL_TONIGHT,
        )
    ).all()
    for run in failed:
        other = aliased(Run)
        busy = select(other.id).where(
            other.bot_id == run.bot_id, other.status.in_((RunStatus.QUEUED, RunStatus.RUNNING))
        )
        # One statement, so two schedulers cannot both restart it.
        restarted = session.scalar(
            update(Run)
            .where(Run.id == run.id, Run.status == RunStatus.FAILED, ~busy.exists())
            .values(
                status=RunStatus.QUEUED,
                attempts=Run.attempts + 1,
                queued_at=now,
                started_at=None,
                finished_at=None,
                error=None,
            )
            .returning(Run.id)
        )
        if restarted:
            # Ask again only the questions that got no usable answer.
            session.execute(
                delete(Result).where(Result.run_id == run.id, Result.verdict == Verdict.ERROR)
            )
        session.commit()
        if restarted:
            _enqueue(run)


def report_unfinished_runs(session: Session, settings: Settings, now: datetime) -> None:
    """Send one alert when a bot's nightly runs start failing, not one every night."""
    failed = session.scalars(
        select(Run)
        .outerjoin(Alert, Alert.run_id == Run.id)
        .where(
            Alert.id.is_(None),
            Run.night.is_not(None),
            Run.status == RunStatus.FAILED,
            Run.attempts >= MAX_ATTEMPTS,
            Run.finished_at > now - STILL_TONIGHT,
        )
    ).all()
    for run in failed:
        before = session.scalar(
            select(Run.status)
            .where(Run.bot_id == run.bot_id, Run.night < run.night)
            .order_by(Run.night.desc())
            .limit(1)
        )
        if before != RunStatus.FAILED:
            alert_unfinished(session, run, settings)
    session.commit()


def _enqueue(run: Run) -> None:
    try:
        enqueue(execute_run_job, run.id)
    except UserError:
        # The run is now marked as failed, so it is retried like any other.
        log.error("nightly run %s could not be queued", run.id)
