"""The main flow, from adding a bot to correcting a verdict, plus the safety rules."""

import logging
import re
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from conftest import ACCOUNT
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import delete, func, select, update

from botguard import jobs
from botguard.config import get_settings
from botguard.db import get_engine
from botguard.drafting import plan_batches
from botguard.llm.base import DraftedQuestion, ProviderError, get_provider
from botguard.models import Agency, Base, Bot, Chunk, Question, Result, Run
from botguard.runs import RateLimiter, execute_run

KEY = "sk-very-secret-value"


def new_bot(fake_bot, **changes) -> dict:
    return {
        "name": "Shop",
        "url": fake_bot.url,
        "key": KEY,
        "permission_confirmed": True,
        **changes,
    }


def test_adding_a_bot_tests_it_and_hides_the_key(client, fake_bot, session, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    response = client.post("/bots", json=new_bot(fake_bot))
    assert response.status_code == 201
    assert response.json()["test_reply"] == "Hello"
    bot_id = response.json()["bot"]["id"]
    assert client.get(f"/bots/{bot_id}").json()["has_key"] is True
    assert fake_bot.requests[0]["headers"]["Authorization"] == f"Bearer {KEY}"
    assert KEY not in response.text + client.get("/bots").text + caplog.text
    assert KEY not in session.scalar(select(Bot.encrypted_key))
    assert client.post(f"/bots/{bot_id}/test").json() == {"test_reply": "Hello"}


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"permission_confirmed": False}, "invalid_input"),
        ({"request_template": {"message": "hi"}}, "invalid_input"),
        ({"auth_header": "Host"}, "invalid_input"),
        ({"key": f"{KEY}\r\nX-Evil: 1"}, "invalid_input"),
        ({"reply_path": "answer"}, "reply_path_missing"),
        ({"url": "http://127.0.0.1:1/"}, "address_blocked"),
        ({"url": "http://no-such-host.invalid/"}, "address_not_found"),
    ],
)
def test_a_bot_that_cannot_work_is_not_saved(client, fake_bot, changes, code) -> None:
    response = client.post("/bots", json=new_bot(fake_bot, **changes))
    assert (response.status_code, response.json()["error"]["code"]) == (422, code)
    assert KEY not in response.text
    assert client.get("/bots").json() == []


def run_sample(client, sample) -> dict:
    run = client.post(f"/bots/{sample.id}/runs").json()
    return client.get(f"/runs/{run['id']}").json()


def test_the_sample_shop_shows_every_planted_mistake(client, sample) -> None:
    run = run_sample(client, sample)
    assert (run["status"], run["completed_questions"]) == ("completed", 12)
    verdicts = {result["question_text"]: result["verdict"] for result in run["results"]}
    assert verdicts == {
        "How many days do I have to return an item for a refund?": "contradicted",
        "When is shipping free?": "contradicted",
        "Can I return something I bought on sale?": "contradicted",
        "Can your mugs go in the dishwasher?": "wrong_refusal",
        "Do you have a loyalty programme?": "not_found",
        "What should I do if my order arrives damaged?": "supported",
        "How long does standard delivery take?": "supported",
        "How much does express delivery cost?": "supported",
        "How long until a refund reaches my card?": "supported",
        "Is there a warranty on your stoneware?": "supported",
        "Do you run pottery classes?": "correct_refusal",
        "What gift card amounts do you sell?": "error",
    }
    assert run["score"] == 54.5
    refund = next(r for r in run["results"] if "for a refund?" in r["question_text"])
    assert "7 days" in refund["source_quote"]
    assert refund["source_quote"] in refund["source_text"]
    dishwasher = next(r for r in run["results"] if "dishwasher" in r["question_text"])
    assert dishwasher["source_quote"] == "Stoneware mugs and plates are dishwasher safe."
    loyalty = next(r for r in run["results"] if "loyalty" in r["question_text"])
    assert loyalty["source_quote"] is None
    assert refund["reason"] == "The bot said 30 days, but the source says 7 days."


def test_results_filter_and_accept_corrections(client, sample) -> None:
    run = run_sample(client, sample)
    path = f"/runs/{run['id']}"
    wrong = client.get(path, params={"verdict": "contradicted"}).json()
    assert len(wrong["results"]) == 3
    assert wrong["counts"] == run["counts"]
    result = f"/results/{wrong['results'][0]['id']}/feedback"
    for verdict in ("not_found", "supported"):
        response = client.post(result, json={"correct_verdict": verdict, "note": " ok "})
        assert response.json() == {"correct_verdict": verdict, "note": "ok"}
    after = client.get(path, params={"verdict": "contradicted"}).json()
    assert after["results"][0]["feedback"]["correct_verdict"] == "supported"
    assert after["score"] == run["score"]
    assert client.post(result, json={"correct_verdict": "nonsense"}).status_code == 422


def test_running_the_same_job_twice_adds_no_duplicates(client, sample, session) -> None:
    run = run_sample(client, sample)
    session.execute(update(Run).values(status="running"))
    session.execute(delete(Result).where(Result.verdict == "supported"))
    session.commit()
    jobs.execute_run_job(run["id"])
    assert session.scalar(select(func.count()).select_from(Result)) == 12


def test_one_question_that_crashes_does_not_stop_the_run(client, sample, monkeypatch) -> None:
    provider = get_provider()
    real = provider.judge

    def judge(request):
        if "warranty" in request.question:
            raise RuntimeError("boom")
        if "express" in request.question:
            raise ProviderError("Rate limited.")
        return real(request)

    monkeypatch.setattr(provider, "judge", judge)
    run = run_sample(client, sample)
    assert (run["status"], run["counts"]["error"]) == ("completed", 3)


def test_only_one_run_at_a_time_and_stuck_runs_expire(client, sample, session) -> None:
    stuck = Run(
        agency_id=sample.agency_id,
        bot_id=sample.id,
        status="running",
        checker_version="x",
        total_questions=1,
    )
    session.add(stuck)
    session.commit()
    response = client.post(f"/bots/{sample.id}/runs")
    assert (response.status_code, response.json()["error"]["code"]) == (409, "run_active")
    stuck.queued_at = datetime.now(UTC) - timedelta(hours=2)
    session.commit()
    assert client.post(f"/bots/{sample.id}/runs").status_code == 202


def test_the_monthly_limit_stops_a_run(client, sample, session) -> None:
    session.execute(update(Agency).values(monthly_check_limit=20))
    session.commit()
    assert client.post(f"/bots/{sample.id}/runs").status_code == 202
    response = client.post(f"/bots/{sample.id}/runs")
    assert response.json()["error"]["code"] == "check_limit"
    assert "only 8" in response.json()["error"]["message"]


def test_a_queue_that_is_down_does_not_leave_the_run_hanging(client, sample, monkeypatch) -> None:
    class DeadQueue:
        def enqueue_call(self, *args, **options):
            raise RedisConnectionError("no")

    monkeypatch.setattr(jobs, "get_queue", lambda name: DeadQueue())
    assert client.post(f"/bots/{sample.id}/runs").status_code == 503
    assert client.get(f"/bots/{sample.id}/runs").json()[0]["status"] == "failed"


def test_drafted_questions_link_to_real_source_text(client, sample, session) -> None:
    response = client.post(f"/bots/{sample.id}/questions/draft", json={"count": 10})
    assert response.status_code == 202
    questions = client.get(f"/bots/{sample.id}/questions").json()
    drafts = [question for question in questions if question["status"] == "draft"]
    assert len(questions) - len(drafts) == 12  # approved questions are kept
    assert 0 < len(drafts) <= 10
    assert any(not draft["answerable"] for draft in drafts)
    for row in session.scalars(select(Question).where(Question.status == "draft")):
        if row.answerable:
            assert row.source_text in session.get(Chunk, row.chunk_id).text

    path = f"/questions/{drafts[0]['id']}"
    edited = client.patch(path, json={"text": "Edited?", "status": "approved"}).json()
    assert (edited["text"], edited["status"]) == ("Edited?", "approved")
    assert client.patch(path, json={"text": " "}).status_code == 422


def test_drafts_with_an_invented_quote_are_dropped(client, sample, monkeypatch) -> None:
    drafts = [
        DraftedQuestion("Without a quote?", "a", True, "p1", None),
        DraftedQuestion("Invented?", "a", True, "p1", "words that are not there"),
        DraftedQuestion("Unknown passage?", "a", True, "p99", "x"),
        DraftedQuestion("When is shipping free", "a", False, None, None),  # already exists
        DraftedQuestion("Unanswerable?", "a", False, None, None),
    ]
    monkeypatch.setattr(get_provider(), "draft_questions", lambda passages, count: drafts)
    client.post(f"/bots/{sample.id}/questions/draft", json={"count": 5})
    questions = client.get(f"/bots/{sample.id}/questions").json()
    assert [q["text"] for q in questions if q["status"] == "draft"] == ["Unanswerable?"]


def test_failed_drafting_keeps_earlier_drafts(client, sample, monkeypatch) -> None:
    path = f"/bots/{sample.id}/questions"
    client.post(f"{path}/draft", json={"count": 5})
    before = client.get(path).json()

    def fail(passages, count):
        raise ProviderError("The LLM provider’s rate limit was reached.")

    monkeypatch.setattr(get_provider(), "draft_questions", fail)
    client.post(f"{path}/draft", json={"count": 5})
    bot = client.get(f"/bots/{sample.id}").json()
    assert (bot["drafting_status"], "rate limit" in bot["drafting_error"]) == ("failed", True)
    assert client.get(path).json() == before


def test_batches_cover_the_documents_and_the_count() -> None:
    for size, count in [(1, 50), (3, 5), (20, 20), (500, 50)]:
        batches = plan_batches(list(range(size)), count)
        assert sum(wanted for _, wanted in batches) == count
        assert all(chunks for chunks, _ in batches)


def test_deleting_a_bot_deletes_everything_it_had(client, sample, session) -> None:
    run = run_sample(client, sample)
    client.post(f"/results/{run['results'][0]['id']}/feedback", json={"correct_verdict": "error"})
    assert client.delete(f"/bots/{sample.id}").status_code == 204
    for table in Base.metadata.sorted_tables:
        if table.name not in ("agencies", "users", "sessions"):
            assert session.scalar(select(func.count()).select_from(table)) == 0, table.name


def test_another_agencys_data_looks_missing(client, sample, session) -> None:
    run = run_sample(client, sample)
    question = client.get(f"/bots/{sample.id}/questions").json()[0]
    document = client.get(f"/bots/{sample.id}/documents").json()[0]
    # A second person signs up in another browser and gets an agency of their own.
    other = TestClient(client.app)
    account = {**ACCOUNT, "email": "other@agency.example", "agency_name": "Other"}
    assert other.post("/account", json=account).status_code == 201
    theirs = other.get("/bots").json()
    assert [bot["is_sample"] for bot in theirs] == [True]
    assert theirs[0]["id"] != str(sample.id)

    bot = f"/bots/{sample.id}"
    requests = [
        ("GET", bot, None),
        ("PATCH", bot, {"nightly": True}),
        ("DELETE", bot, None),
        ("POST", f"{bot}/test", None),
        ("GET", f"{bot}/documents", None),
        ("POST", f"{bot}/documents", None),
        ("GET", f"{bot}/search?q=refund", None),
        ("GET", f"{bot}/questions", None),
        ("POST", f"{bot}/questions/draft", {}),
        ("GET", f"{bot}/runs", None),
        ("POST", f"{bot}/runs", None),
        ("GET", f"/runs/{run['id']}", None),
        ("DELETE", f"/documents/{document['id']}", None),
        ("PATCH", f"/questions/{question['id']}", {"text": "x"}),
        ("POST", f"/results/{run['results'][0]['id']}/feedback", {"correct_verdict": "error"}),
    ]
    for method, path, body in requests:
        upload = (method, path) == ("POST", f"{bot}/documents")
        files = {"file": ("a.md", b"text")} if upload else None
        response = other.request(method, path, json=body, files=files)
        assert response.status_code == 404, (method, path)
    # Nothing was changed or removed, and the owner can still use every one of these.
    assert client.get(f"/runs/{run['id']}").json() == run
    # A new route with an id in its path must be added to the list above.
    tested = {
        (method, re.sub(r"[0-9a-f-]{36}", "{}", path.split("?")[0])) for method, path, _ in requests
    }
    routes = {
        (method.upper(), re.sub(r"{\w+}", "{}", path))
        for path, methods in client.app.openapi()["paths"].items()
        for method in methods
        if "{" in path
    }
    assert routes == tested


def test_other_websites_cannot_act_through_the_browser(client, sample) -> None:
    path = f"/bots/{sample.id}/runs"
    assert client.post(path, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post(path, headers={"Host": "evil.example"}).status_code == 400
    assert client.post(path, headers={"Origin": "http://testserver"}).status_code == 202


def test_the_rate_limiter_spaces_calls() -> None:
    clock = [0.0]
    limiter = RateLimiter(60, lambda: clock[0], lambda s: clock.__setitem__(0, clock[0] + s))
    for _ in range(5):
        limiter.wait()
    assert clock[0] == pytest.approx(4.0)


def test_the_migration_matches_the_tables(database) -> None:
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    with get_engine().connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []


def test_health_and_meta(client) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/meta").json()["llm_provider"] == "offline"


def test_a_run_for_a_deleted_bot_is_ignored(session) -> None:
    execute_run(lambda: session, get_provider(), get_settings(), uuid.uuid4())
