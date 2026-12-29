"""The PRD's speed target: 50 questions in under 5 minutes when the bot takes 5 seconds."""

import time

import pytest

from botguard.llm.base import get_provider
from botguard.models import Question


@pytest.mark.slow
def test_fifty_questions_finish_in_time(client, sample, session, fake_bot, monkeypatch) -> None:
    for number in range(38):
        session.add(
            Question(
                agency_id=sample.agency_id,
                bot_id=sample.id,
                text=f"Do you sell item {number}?",
                expected_answer="Unknown.",
                answerable=False,
                status="approved",
            )
        )
    sample.requests_per_minute = 60  # the default for a new bot
    session.commit()

    def slow(function, seconds):
        def wrapped(*args):
            time.sleep(seconds)
            return function(*args)

        return wrapped

    provider = get_provider()
    fake_bot.reply = slow(fake_bot.reply, 5)
    monkeypatch.setattr(provider, "judge", slow(provider.judge, 3))  # an unhurried LLM

    started = time.monotonic()
    run = client.post(f"/bots/{sample.id}/runs").json()
    seconds = time.monotonic() - started
    run = client.get(f"/runs/{run['id']}").json()
    assert (run["status"], run["completed_questions"]) == ("completed", 50)
    print(f"\n50 questions took {seconds:.0f} seconds")
    assert seconds < 300
