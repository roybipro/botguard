"""Nightly runs, retries and alert emails."""

import smtplib
from datetime import UTC, date, datetime, timedelta

import pytest
from conftest import ACCOUNT, FakeBot
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import func, select, update

from botguard import alerts, jobs, nightly
from botguard.alerts import send_alerts
from botguard.config import Settings, get_settings
from botguard.models import Agency, Alert, Bot, Question, Result, Run
from botguard.nightly import (
    night_start,
    report_unfinished_runs,
    retry_failed_runs,
    start_nightly_runs,
    tick,
)
from botguard.runs import expire_stuck_runs, start_run

MINUTE = timedelta(minutes=1)


def at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


@pytest.fixture
def nights(client, sample, session) -> list[datetime]:
    """Nightly runs are on for the sample bot. Returns 2:30 am in Dhaka on the next three nights."""
    assert client.patch(f"/bots/{sample.id}", json={"nightly": True}).json()["nightly"] is True
    first = night_start(datetime.now(UTC), ACCOUNT["timezone"]).astimezone(UTC)
    return [first + timedelta(days=day, minutes=30) for day in (1, 2, 3)]


@pytest.fixture
def outbox(monkeypatch) -> list[dict]:
    """Emails that would have been sent."""
    sent: list[dict] = []
    monkeypatch.setattr(get_settings(), "smtp_host", "mail.example")

    def send(settings, to, subject, body):
        sent.append({"to": to, "subject": subject, "body": body})

    monkeypatch.setattr(alerts, "send_email", send)
    return sent


def runs(session) -> list[Run]:
    session.expire_all()
    return list(session.scalars(select(Run).order_by(Run.created_at)))


def answer(fake_bot, sample_reply, **changes) -> None:
    """Make the shop bot answer some questions differently. The key is a word in the question."""

    def reply(request):
        for word, text in changes.items():
            if word in request["json"]["message"]:
                return fake_bot.json({"reply": text})
        return sample_reply(request)

    fake_bot.reply = reply


# When a night begins


@pytest.mark.parametrize(
    ("now", "timezone", "start"),
    [
        ("2026-12-29 19:59", "Asia/Dhaka", "2026-12-28 20:00"),
        ("2026-12-29 20:00", "Asia/Dhaka", "2026-12-29 20:00"),
        ("2026-12-30 19:59", "Asia/Dhaka", "2026-12-29 20:00"),
        ("2026-03-08 12:00", "America/New_York", "2026-03-08 07:00"),  # 2 am does not exist
        ("2026-11-01 12:00", "America/New_York", "2026-11-01 07:00"),  # the hour before repeats
        ("2026-06-01 01:30", "Europe/London", "2026-06-01 01:00"),
    ],
)
def test_a_night_begins_at_2_am_local_time(now, timezone, start) -> None:
    assert night_start(at(now), timezone).astimezone(UTC) == at(start)


def test_each_bot_runs_once_a_night(nights, session) -> None:
    start_nightly_runs(session, datetime.now(UTC))
    assert runs(session) == []  # turned on after tonight's start, so nothing yet
    for minute in range(3):
        start_nightly_runs(session, nights[0] + minute * MINUTE)
    start_nightly_runs(session, nights[0] + timedelta(hours=20))
    assert [(run.status, run.score) for run in runs(session)] == [("completed", 54.5)]
    start_nightly_runs(session, nights[1])
    first, second = runs(session)
    assert second.night - first.night == timedelta(days=1)


def test_the_database_refuses_a_second_run_for_the_same_night(nights, sample, session) -> None:
    night = date(2026, 12, 29)
    start_run(session, sample.agency_id, sample.id, "x", night)
    session.execute(update(Run).values(status="completed"))
    session.commit()
    with pytest.raises(Exception, match="already has a run"):
        start_run(session, sample.agency_id, sample.id, "x", night)


def test_bots_with_nightly_runs_off_are_left_alone(client, sample, nights, session) -> None:
    client.patch(f"/bots/{sample.id}", json={"nightly": False})
    start_nightly_runs(session, nights[0])
    assert runs(session) == []


def test_a_new_bot_is_tested_nightly_unless_the_user_says_no(client, fake_bot) -> None:
    body = {"name": "Shop", "url": fake_bot.url, "permission_confirmed": True}
    assert client.post("/bots", json=body).json()["bot"]["nightly"] is True
    assert client.post("/bots", json={**body, "nightly": False}).json()["bot"]["nightly"] is False


def test_a_night_with_no_questions_is_skipped(sample, nights, session) -> None:
    session.execute(update(Question).values(status="draft"))
    session.commit()
    start_nightly_runs(session, nights[0])
    session.execute(update(Question).values(status="approved"))
    session.commit()
    start_nightly_runs(session, nights[0] + timedelta(hours=8))
    assert runs(session) == []  # approving questions in the daytime does not start a run
    start_nightly_runs(session, nights[1])
    assert len(runs(session)) == 1


def test_a_run_started_by_hand_only_delays_the_nightly_one(sample, nights, session) -> None:
    manual = start_run(session, sample.agency_id, sample.id, "x")
    start_nightly_runs(session, nights[0])
    assert len(runs(session)) == 1
    session.execute(update(Run).where(Run.id == manual.id).values(status="completed"))
    session.commit()
    start_nightly_runs(session, nights[0] + MINUTE)
    assert [run.night is None for run in runs(session)] == [True, False]


def test_the_check_limit_is_explained_once(client, nights, session, outbox) -> None:
    session.execute(update(Agency).values(monthly_check_limit=5))
    session.commit()
    for minute in range(3):
        start_nightly_runs(session, nights[0] + minute * MINUTE)
    (run,) = runs(session)
    assert (run.status, run.total_questions) == ("failed", 0)
    assert "only 5 of this month’s 5 are left" in run.error
    report_unfinished_runs(session, get_settings(), nights[0])
    send_alerts(session, get_settings())
    assert outbox[0]["subject"] == "Fern & Clay (sample shop): the nightly test did not finish"
    assert run.error in outbox[0]["body"]


# Retries


def test_a_failed_run_continues_without_duplicates(nights, session, monkeypatch) -> None:
    start_nightly_runs(session, nights[0])
    # As if the worker died with most answers saved and some still to ask.
    kept = set(session.scalars(select(Result.id).where(Result.verdict == "supported")))
    session.query(Result).where(Result.verdict.in_(["contradicted", "not_found"])).delete()
    session.execute(update(Run).values(status="failed", finished_at=nights[0], score=None))
    session.commit()

    retry_failed_runs(session, nights[0] + 5 * MINUTE)
    assert runs(session)[0].status == "failed"  # too soon
    retry_failed_runs(session, nights[0] + 11 * MINUTE)
    (run,) = runs(session)
    assert (run.status, run.score, run.attempts) == ("completed", 54.5, 2)
    results = session.scalars(select(Result)).all()
    assert len(results) == len({result.question_id for result in results}) == 12
    assert kept <= {result.id for result in results}


def test_a_bot_that_is_down_is_tried_three_times_and_reported_once(
    nights, session, fake_bot, outbox
) -> None:
    fake_bot.reply = lambda _: FakeBot.json({"error": "down"}, 404)

    def one_night(start: datetime) -> Run:
        start_nightly_runs(session, start)
        for attempt in range(1, 5):
            session.execute(update(Run).where(Run.night.is_not(None)).values(finished_at=start))
            session.execute(update(Run).values(created_at=start))
            session.commit()
            retry_failed_runs(session, start + attempt * 11 * MINUTE)
        report_unfinished_runs(session, get_settings(), start + timedelta(hours=1))
        send_alerts(session, get_settings())
        return runs(session)[-1]

    run = one_night(nights[0])
    assert (run.status, run.attempts) == ("failed", 3)
    assert "None of the bot’s answers" in run.error
    assert session.scalar(select(func.count()).select_from(Result)) == 12
    assert len(outbox) == 1
    session.execute(update(Run).values(created_at=nights[0]))
    session.commit()
    one_night(nights[1])
    assert len(outbox) == 1  # still down, which the user already knows


def test_a_retry_waits_while_another_run_is_active(nights, sample, session) -> None:
    start_nightly_runs(session, nights[0])
    session.execute(update(Run).values(status="failed", finished_at=nights[0]))
    session.commit()
    start_run(session, sample.agency_id, sample.id, "x")
    retry_failed_runs(session, nights[0] + 11 * MINUTE)
    assert [run.status for run in runs(session)] == ["failed", "queued"]


def test_a_queue_that_is_down_counts_as_a_failed_attempt(nights, session, monkeypatch) -> None:
    class DeadQueue:
        def enqueue_call(self, *args, **options):
            raise RedisConnectionError("no")

    monkeypatch.setattr(jobs, "get_queue", lambda name: DeadQueue())
    start_nightly_runs(session, nights[0])
    assert [(run.status, run.attempts) for run in runs(session)] == [("failed", 1)]


def test_a_nightly_run_may_wait_longer_in_the_queue(sample, session) -> None:
    run = start_run(session, sample.agency_id, sample.id, "x", date(2026, 12, 29))
    run.queued_at = datetime.now(UTC) - timedelta(hours=2)
    session.commit()
    expire_stuck_runs(session, Run.bot_id == sample.id)
    assert runs(session)[0].status == "queued"
    run.queued_at = datetime.now(UTC) - timedelta(hours=7)
    session.commit()
    expire_stuck_runs(session, Run.bot_id == sample.id)
    assert runs(session)[0].status == "failed"


# Alerts


def test_an_alert_names_the_questions_that_broke(client, sample, session, fake_bot, outbox) -> None:
    path = f"/bots/{sample.id}/runs"
    good = fake_bot.reply
    client.post(path)
    client.post(path)
    send_alerts(session, get_settings())
    assert outbox == []  # the same mistakes as before are not news

    answer(fake_bot, good, express="Express delivery costs $20.")
    run = client.post(path).json()
    send_alerts(session, get_settings())
    send_alerts(session, get_settings())
    (email,) = outbox
    assert email["to"] == [ACCOUNT["email"]]
    assert email["subject"] == (
        "Fern & Clay (sample shop): score fell from 54.5% to 45.5% "
        "and a question that passed now fails"
    )
    assert "- How much does express delivery cost?" in email["body"]
    assert f"http://localhost:3000/runs/{run['id']}" in email["body"]
    assert client.get(f"/runs/{run['id']}").json()["alert"]["sent_at"]


def test_a_broken_question_is_reported_even_if_the_score_holds(
    client, sample, session, fake_bot, outbox
) -> None:
    good = fake_bot.reply
    client.post(f"/bots/{sample.id}/runs")
    answer(
        fake_bot,
        good,
        express="Express delivery costs $20.",
        shipping="Shipping is free on orders over $75.",
    )
    client.post(f"/bots/{sample.id}/runs")
    send_alerts(session, get_settings())
    assert [email["subject"].split(": ")[1] for email in outbox] == [
        "a question that passed now fails"
    ]


def test_a_night_of_errors_does_not_hide_a_change(
    client, sample, session, fake_bot, outbox
) -> None:
    path = f"/bots/{sample.id}/runs"
    good = fake_bot.reply
    client.post(path)
    fake_bot.reply = lambda _: FakeBot.json({"error": "down"}, 404)
    client.post(path)
    answer(fake_bot, good, express="Express delivery costs $20.")
    client.post(path)
    send_alerts(session, get_settings())
    assert len(outbox) == 1


def test_edited_questions_and_other_checkers_are_not_compared(
    client, sample, session, fake_bot, outbox
) -> None:
    path = f"/bots/{sample.id}/runs"
    client.post(path)
    session.execute(update(Run).values(checker_version="another checker", score=100))
    session.commit()
    client.post(path)
    question = session.scalar(select(Question).where(Question.text.contains("express")))
    edit = {"text": "What does express delivery cost?", "expected_answer": "$99."}
    client.patch(f"/questions/{question.id}", json=edit)
    good = fake_bot.reply
    answer(fake_bot, good, express="Express delivery costs $20.")
    session.execute(update(Run).values(score=46))
    session.commit()
    client.post(path)
    send_alerts(session, get_settings())
    assert outbox == []


def test_an_email_that_fails_is_tried_again_later(client, sample, session, outbox, monkeypatch):
    client.post(f"/bots/{sample.id}/runs")
    session.execute(update(Run).values(score=90))
    session.commit()
    run = client.post(f"/bots/{sample.id}/runs").json()
    working = alerts.send_email

    def broken(*args):
        raise smtplib.SMTPServerDisconnected("owner@agency.example")

    monkeypatch.setattr(alerts, "send_email", broken)
    send_alerts(session, get_settings())
    alert = client.get(f"/runs/{run['id']}").json()["alert"]
    assert (alert["sent_at"], alert["error"]) == (None, alerts.NOT_SENT)
    monkeypatch.setattr(alerts, "send_email", working)
    send_alerts(session, get_settings())
    assert outbox == []  # not again within 15 minutes
    session.execute(update(Alert).values(tried_at=datetime.now(UTC) - timedelta(minutes=16)))
    session.commit()
    send_alerts(session, get_settings())
    assert len(outbox) == 1


def test_alerts_respect_settings_and_agencies(client, sample, session, outbox) -> None:
    second = {**ACCOUNT, "email": "second@agency.example"}
    type(client)(client.app).post("/account", json=second)
    client.patch("/account", json={"wants_alerts": False})
    client.post(f"/bots/{sample.id}/runs")
    session.execute(update(Run).values(score=90))
    session.commit()
    client.post(f"/bots/{sample.id}/runs")
    send_alerts(session, get_settings())
    assert outbox == []


def test_a_bot_name_cannot_add_email_headers(client, sample, session) -> None:
    session.execute(update(Bot).values(name="Shop\r\nBcc: victim@shop.example"))
    session.commit()
    client.post(f"/bots/{sample.id}/runs")
    session.execute(update(Run).values(score=90))
    session.commit()
    client.post(f"/bots/{sample.id}/runs")
    assert session.scalar(select(Alert.subject)).startswith("Shop Bcc: victim@shop.example: score")


def test_one_broken_step_does_not_stop_the_scheduler(nights, session, outbox, monkeypatch) -> None:
    def broken(*args):
        raise RuntimeError("boom")

    monkeypatch.setattr(nightly, "retry_failed_runs", broken)
    tick(nights[0])
    assert len(runs(session)) == 1


def test_an_email_password_is_never_sent_unencrypted() -> None:
    with pytest.raises(ValueError, match="encrypted"):
        Settings(smtp_password="x", smtp_security="none")
