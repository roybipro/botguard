"""Shared fixtures. Tests use a real PostgreSQL, because search and locking depend on it."""

import json
import os
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from typing import Any

import pytest

os.environ["BOTGUARD_DATABASE_URL"] = os.environ.get(
    "BOTGUARD_TEST_DATABASE_URL",
    "postgresql+psycopg://botguard:botguard@localhost:55432/botguard_test",
)
os.environ["BOTGUARD_EMBEDDER"] = "hash"
os.environ["BOTGUARD_LLM_PROVIDER"] = "offline"
os.environ["BOTGUARD_SECRET_KEY"] = "dGVzdC1vbmx5LWtleS10ZXN0LW9ubHkta2V5LTEyMzQ="

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from botguard import accounts, jobs
from botguard.api.app import create_app
from botguard.config import get_settings
from botguard.db import get_engine, new_session
from botguard.sample.bot import app as sample_app
from botguard.sample.seed import ensure_agency, seed_sample

ACCOUNT = {
    "email": "owner@agency.example",
    "password": "a long password",
    "agency_name": "First agency",
    "timezone": "Asia/Dhaka",
}
accounts.SCRYPT_N = 2**4  # Real password hashing is slow on purpose, which tests do not need.

Reply = tuple[int, dict[str, str], bytes]
BACKEND = Path(__file__).parent.parent


@pytest.fixture(scope="session")
def database() -> None:
    assert get_engine().url.database.endswith("_test"), "refusing to wipe a non-test database"
    with get_engine().begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    config = Config()
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    command.upgrade(config, "head")


@pytest.fixture
def session(database: None) -> Iterator[Any]:
    with get_engine().begin() as connection:
        connection.execute(text("TRUNCATE agencies CASCADE"))
    with new_session() as session:
        ensure_agency(session)
        yield session


class FakeBot:
    """A real HTTP server on this computer whose reply each test chooses."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.reply: Callable[[dict[str, Any]], Reply] = lambda _: self.json({"reply": "Hello"})
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                request = {
                    "path": self.path,
                    "headers": dict(self.headers.items()),
                    "json": json.loads(body),
                }
                fake.requests.append(request)
                status, headers, content = fake.reply(request)
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            def log_message(self, *args: Any) -> None:
                pass

        class Server(ThreadingHTTPServer):
            def server_bind(self) -> None:
                TCPServer.server_bind(self)  # HTTPServer adds a name lookup that can take 35 s
                self.server_name, self.server_port = "127.0.0.1", self.server_address[1]

        self.server = Server(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server.server_port}"
        self.url = f"http://{self.host}/chat"
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()

    @staticmethod
    def json(body: Any, status: int = 200) -> Reply:
        return status, {"Content-Type": "application/json"}, json.dumps(body).encode()


@pytest.fixture
def fake_bot(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeBot]:
    """Starts the fake bot and exempts only its exact address from the private-address block."""
    bot = FakeBot()
    monkeypatch.setattr(get_settings(), "allowed_internal_hosts", bot.host)
    yield bot
    bot.server.shutdown()
    bot.server.server_close()


@pytest.fixture
def visitor(session: Any, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """The API for someone not signed in. Background jobs run at once instead of being queued."""

    class InlineQueue:
        def enqueue_call(self, job: Any, args: Any, **options: Any) -> None:
            job(*args)

    monkeypatch.setattr(jobs, "get_queue", lambda name: InlineQueue())
    return TestClient(create_app(), raise_server_exceptions=False)


@pytest.fixture
def client(visitor: TestClient) -> TestClient:
    """The API, signed in to the first account, which owns the built-in agency."""
    assert visitor.post("/account", json=ACCOUNT).status_code == 201
    return visitor


@pytest.fixture
def sample(session: Any, fake_bot: FakeBot) -> Iterator[Any]:
    """The seeded sample shop, answered by the real sample bot code."""
    with TestClient(sample_app) as shop:

        def reply(request: dict[str, Any]) -> Reply:
            return fake_bot.json(shop.post("/chat", json=request["json"]).json())

        fake_bot.reply = reply
        settings = get_settings().model_copy(update={"sample_bot_url": fake_bot.url})
        bot = seed_sample(session, settings)
        assert bot
        bot.requests_per_minute = 60_000  # no need to be polite to a test server
        session.commit()
        yield bot
