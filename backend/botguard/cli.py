"""Command line: botguard setup | api | worker | sample-bot | evaluate FILE"""

import argparse
import sys
from pathlib import Path

import uvicorn

from botguard.config import get_settings
from botguard.logs import configure_logging


def main() -> None:
    parser = argparse.ArgumentParser(prog="botguard")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("scheduler", help="start nightly runs and send alert emails")
    reset = commands.add_parser("reset-password", help="set a new password for an account")
    reset.add_argument("email")
    commands.add_parser("setup", help="create the encryption key, tables and sample shop")
    for name, help_text in (("api", "run the web API"), ("sample-bot", "run the sample bot")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--host", default="127.0.0.1")
        command.add_argument("--port", type=int, default=8000 if name == "api" else 9000)
    worker = commands.add_parser("worker", help="run background jobs")
    worker.add_argument("queues", nargs="*", help="tests, documents, or both if left out")
    evaluate = commands.add_parser("evaluate", help="measure the checker on labelled answers")
    evaluate.add_argument("file", type=Path)
    args = parser.parse_args()
    configure_logging()

    if args.command == "setup":
        setup()
    elif args.command == "scheduler":
        from botguard.nightly import run_scheduler

        run_scheduler()
    elif args.command == "reset-password":
        reset_password(args.email)
    elif args.command == "api":
        uvicorn.run("botguard.api.app:create_app", factory=True, host=args.host, port=args.port)
    elif args.command == "sample-bot":
        uvicorn.run("botguard.sample.bot:app", host=args.host, port=args.port)
    elif args.command == "worker":
        work(args.queues)
    else:
        from botguard.evaluate import evaluate_file

        print(evaluate_file(args.file))


def setup() -> None:
    from alembic import command
    from alembic.config import Config

    from botguard.crypto import encrypt
    from botguard.db import new_session
    from botguard.sample.seed import ensure_agency, seed_sample

    encrypt("check")  # Creates the key file if there is none, or fails now if the key is bad.
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent.parent / "migrations"))
    command.upgrade(config, "head")
    with new_session() as session:
        ensure_agency(session)
        added = seed_sample(session, get_settings())
    print("Sample shop added." if added else "Sample shop already there.")


def reset_password(email: str) -> None:
    import getpass

    from botguard.accounts import set_password
    from botguard.db import new_session
    from botguard.schemas import MIN_PASSWORD

    password = getpass.getpass("New password (it stays hidden): ")
    if len(password) < MIN_PASSWORD:
        sys.exit(f"Use at least {MIN_PASSWORD} characters. Nothing changed.")
    with new_session() as session:
        if not set_password(session, email, password):
            sys.exit("No account has that email. Nothing changed.")
    print("Password changed. Every browser was signed out.")


def work(names: list[str]) -> None:
    from rq import SimpleWorker, Worker

    from botguard.jobs import QUEUES, get_queue

    if unknown := set(names) - set(QUEUES):
        sys.exit(f"Unknown queue: {', '.join(sorted(unknown))}. Use {' or '.join(QUEUES)}.")
    queues = [get_queue(name) for name in names or QUEUES]
    # macOS can crash a forked process that uses the network, so run jobs in this one there.
    worker = SimpleWorker if sys.platform == "darwin" else Worker
    worker(queues, connection=queues[0].connection).work()
