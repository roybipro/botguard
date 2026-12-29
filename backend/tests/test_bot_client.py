import json
import socket
import time

import pytest

from botguard.bots import client as bot_client
from botguard.bots.client import BotConnection, BotError, ask, fill_template, read_path
from botguard.config import Settings
from botguard.errors import UserError

REAL_SLEEP = time.sleep
REAL_LOOKUP = socket.getaddrinfo


@pytest.fixture
def settings(fake_bot) -> Settings:
    return Settings(allowed_internal_hosts=fake_bot.host, bot_timeout_seconds=1, bot_retries=2)


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch) -> None:
    monkeypatch.setattr(bot_client.time, "sleep", lambda seconds: None)


def connection(fake_bot, **changes) -> BotConnection:
    return BotConnection(
        **{
            "url": fake_bot.url,
            "request_template": {"message": "{{question}}"},
            "reply_path": "reply",
            "key": "secret-key",
            **changes,
        }
    )


def test_asks_with_the_key_and_reads_the_reply(fake_bot, settings) -> None:
    reply = ask(connection(fake_bot), "Is it open?", settings)
    assert reply.text == "Hello"
    request = fake_bot.requests[0]
    assert request["json"] == {"message": "Is it open?"}
    assert request["headers"]["Authorization"] == "Bearer secret-key"
    assert request["headers"]["Host"] == fake_bot.host


def test_nested_request_and_reply_formats() -> None:
    template = {"model": "x", "messages": [{"role": "user", "content": "Q: {{question}}"}]}
    assert fill_template(template, 'a "b"')["messages"][0]["content"] == 'Q: a "b"'
    body = {"choices": [{"message": {"content": " yes "}}]}
    assert read_path(body, "choices.0.message.content") == "yes"


@pytest.mark.parametrize(
    ("reply", "code", "calls"),
    [
        ((200, {}, b"<html>"), "reply_not_json", 1),
        ((200, {}, b'{"other": 1}'), "reply_path_missing", 1),
        ((200, {}, b'{"reply": 5}'), "reply_not_text", 1),
        ((200, {}, b'{"reply": "  "}'), "reply_not_text", 1),
        ((200, {}, b"[" * 200_000), "reply_not_json", 1),
        ((200, {}, b"x" * 1_100_000), "reply_too_large", 1),
        ((401, {}, b""), "key_rejected", 1),
        ((404, {}, b""), "wrong_address", 1),
        ((400, {}, b""), "request_rejected", 1),
        ((500, {}, b""), "bot_failed", 3),
        ((429, {}, b""), "bot_failed", 3),
    ],
)
def test_failures_are_explained_and_only_temporary_ones_retried(
    fake_bot, settings, reply, code, calls
) -> None:
    fake_bot.reply = lambda request: reply
    with pytest.raises(BotError) as caught:
        ask(connection(fake_bot), "Hi", settings)
    assert (caught.value.code, len(fake_bot.requests)) == (code, calls)
    assert "secret-key" not in caught.value.message


def test_a_temporary_failure_recovers(fake_bot, settings) -> None:
    replies = [(503, {}, b""), fake_bot.json({"reply": "Back"})]
    fake_bot.reply = lambda request: replies.pop(0)
    assert ask(connection(fake_bot), "Hi", settings).text == "Back"


def test_a_slow_bot_times_out(fake_bot, settings) -> None:
    impatient = settings.model_copy(update={"bot_timeout_seconds": 0.2, "bot_retries": 0})

    def slow(request):
        REAL_SLEEP(0.5)
        return fake_bot.json({"reply": "late"})

    fake_bot.reply = slow
    with pytest.raises(BotError) as caught:
        ask(connection(fake_bot), "Hi", impatient)
    assert caught.value.code == "timeout"


def test_a_redirect_to_an_internal_address_is_blocked(fake_bot, settings) -> None:
    fake_bot.reply = lambda request: (307, {"Location": "http://127.0.0.1:1/admin"}, b"")
    with pytest.raises(UserError) as caught:
        ask(connection(fake_bot), "Hi", settings)
    assert caught.value.code == "address_blocked"


def test_a_redirect_to_another_server_does_not_get_the_key(fake_bot, settings) -> None:
    other = type(fake_bot)()
    try:
        fake_bot.reply = lambda request: (307, {"Location": other.url}, b"")
        both = settings.model_copy(
            update={"allowed_internal_hosts": f"{fake_bot.host},{other.host}"}
        )
        assert ask(connection(fake_bot), "Hi", both).text == "Hello"
        assert "Authorization" not in other.requests[0]["headers"]
    finally:
        other.server.shutdown()
        other.server.server_close()


def test_connects_to_the_address_that_was_checked(fake_bot, settings, monkeypatch) -> None:
    """The name is looked up once, so changing DNS after the check has no effect."""
    port = fake_bot.server.server_port
    lookups = []

    def lookup(host, *args, **kwargs):
        lookups.append(host)
        if host == "bot.example":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]
        return REAL_LOOKUP(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    allowed = settings.model_copy(update={"allowed_internal_hosts": f"bot.example:{port}"})
    ask(connection(fake_bot, url=f"http://bot.example:{port}/chat"), "Hi", allowed)
    assert lookups.count("bot.example") == 1
    assert fake_bot.requests[0]["headers"]["Host"] == f"bot.example:{port}"


def test_replies_lose_characters_the_database_cannot_store(fake_bot, settings) -> None:
    fake_bot.reply = lambda request: (200, {}, json.dumps({"reply": "a\x00b\ud800"}).encode())
    assert ask(connection(fake_bot), "Hi", settings).text == "ab"
