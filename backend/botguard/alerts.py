"""Decides when a run deserves an email, writes it, and sends it."""

import logging
import smtplib
import ssl
import uuid
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.orm import Session

from botguard.checking.verdicts import PASSING
from botguard.config import Settings
from botguard.models import Alert, Bot, Result, Run, RunStatus, User, Verdict

log = logging.getLogger(__name__)

SCORE_DROP = 5.0
MOST_LISTED = 20
RETRY_AFTER = timedelta(minutes=15)
# News this old is no longer useful. It also stops a flood when email is first set up.
GIVE_UP_AFTER = timedelta(days=1)
NOT_SENT = "The email could not be sent. BotGuard keeps trying for a day."
NOBODY = "Alert emails are turned off in your settings."


def alert_if_worse(session: Session, run: Run, settings: Settings) -> None:
    """Save an alert if the score fell or a question that passed now fails. The caller commits."""
    if run.score is None:
        return
    # Verdicts from different checkers cannot be compared.
    earlier = (
        Run.agency_id == run.agency_id,
        Run.bot_id == run.bot_id,
        Run.checker_version == run.checker_version,
        Run.status == RunStatus.COMPLETED,
        Run.created_at < run.created_at,
    )
    before = session.scalar(
        select(Run.score)
        .where(*earlier, Run.score.is_not(None))
        .order_by(Run.created_at.desc())
        .limit(1)
    )
    if before is None:
        return
    broken = _now_failing(session, run, earlier)
    dropped = round(before - run.score, 1) >= SCORE_DROP
    if not broken and not dropped:
        return

    name = _bot_name(session, run)
    parts = []
    if dropped:
        parts.append(f"score fell from {before:g}% to {run.score:g}%")
    if len(broken) == 1:
        parts.append("a question that passed now fails")
    elif broken:
        parts.append(f"{len(broken)} questions that passed now fail")
    lines = [f"BotGuard tested {name} and it got worse.", ""]
    lines += [f"Score: {run.score:g}%. The run before scored {before:g}%.", ""]
    if broken:
        lines += ["Passed before, fails now:"]
        lines += [f"- {question}" for question in broken[:MOST_LISTED]]
        if len(broken) > MOST_LISTED:
            lines.append(f"- and {len(broken) - MOST_LISTED} more")
        lines.append("")
    _save(session, run, f"{name}: {' and '.join(parts)}", lines, settings)


def alert_unfinished(session: Session, run: Run, settings: Settings) -> None:
    """Save an alert for a nightly run that failed for good. The caller commits."""
    name = _bot_name(session, run)
    lines = [f"BotGuard could not finish last night’s test of {name}.", "", run.error or "", ""]
    _save(session, run, f"{name}: the nightly test did not finish", lines, settings)


def _now_failing(session: Session, run: Run, earlier: tuple[object, ...]) -> list[str]:
    """Questions that fail in this run and passed the last time they were checked."""
    last = (
        select(Result.question_id, Result.question_text, Result.expected_answer, Result.verdict)
        .join(Run, Run.id == Result.run_id)
        # Skip errors, so a bot that was down one night does not hide a change.
        .where(*earlier, Result.verdict != Verdict.ERROR)  # type: ignore[arg-type]
        .ext(distinct_on(Result.question_id))
        .order_by(Result.question_id, Run.created_at.desc())
        .subquery()
    )
    return list(
        session.scalars(
            select(Result.question_text)
            .join(last, last.c.question_id == Result.question_id)
            .where(
                Result.run_id == run.id,
                Result.verdict.not_in([*PASSING, Verdict.ERROR]),
                last.c.verdict.in_(PASSING),
                # An edited question is a different test, so its verdicts cannot be compared.
                last.c.question_text == Result.question_text,
                last.c.expected_answer == Result.expected_answer,
            )
            .order_by(Result.created_at, Result.id)
        )
    )


def _bot_name(session: Session, run: Run) -> str:
    # One line, because it goes in the email's subject.
    return " ".join(session.get_one(Bot, run.bot_id).name.split())


def _save(session: Session, run: Run, subject: str, lines: list[str], settings: Settings) -> None:
    site = settings.public_url.rstrip("/")
    lines = [
        *lines,
        "See every answer beside its source:",
        f"{site}/runs/{run.id}",
        "",
        f"Stop these emails: {site}/settings",
    ]
    session.execute(
        insert(Alert)
        .values(
            id=uuid.uuid4(),
            created_at=datetime.now(UTC),
            agency_id=run.agency_id,
            run_id=run.id,
            subject=subject,
            body="\n".join(lines),
        )
        .on_conflict_do_nothing(index_elements=[Alert.run_id])
    )


def send_alerts(session: Session, settings: Settings) -> None:
    """Send every alert still waiting. One that fails is tried again later."""
    if settings.email == "off":
        return
    now = datetime.now(UTC)
    waiting = session.scalars(
        select(Alert.id).where(
            Alert.sent_at.is_(None),
            Alert.created_at > now - GIVE_UP_AFTER,
            or_(Alert.tried_at.is_(None), Alert.tried_at < now - RETRY_AFTER),
        )
    ).all()
    for alert_id in waiting:
        # The lock stops a second scheduler from sending the same email.
        alert = session.scalar(
            select(Alert)
            .where(Alert.id == alert_id, Alert.sent_at.is_(None))
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if alert is None:
            continue
        alert.tried_at = now
        recipients = session.scalars(
            select(User.email).where(User.agency_id == alert.agency_id, User.wants_alerts)
        ).all()
        if not recipients:
            alert.error = NOBODY
        else:
            try:
                send_email(settings, list(recipients), alert.subject, alert.body)
                alert.sent_at, alert.error = datetime.now(UTC), None
            except (OSError, smtplib.SMTPException) as error:
                # The error text can hold an address, so log only its type.
                log.error("alert %s was not sent: %s", alert.id, type(error).__name__)
                alert.error = NOT_SENT
        session.commit()


def send_email(settings: Settings, to: list[str], subject: str, body: str) -> None:
    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = ", ".join(to)
    message["Subject"] = subject
    message.set_content(body)
    tls = ssl.create_default_context()
    server: smtplib.SMTP
    if settings.smtp_security == "tls":
        server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=30, context=tls)
    else:
        server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30)
    with server:
        if settings.smtp_security == "starttls":
            server.starttls(context=tls)
        if settings.smtp_username:
            server.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        server.send_message(message)
