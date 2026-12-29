"""Command line: botguard setup | api | worker | sample-bot | check-llm | evaluate FILE"""

import argparse
import sys
from pathlib import Path

import uvicorn

from botguard.config import get_settings
from botguard.logs import configure_logging


def main() -> None:
    parser = argparse.ArgumentParser(prog="botguard")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="create the encryption key, tables and sample shop")
    for name, help_text in (("api", "run the web API"), ("sample-bot", "run the sample bot")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--host", default="127.0.0.1")
        command.add_argument("--port", type=int, default=8000 if name == "api" else 9000)
    worker = commands.add_parser("worker", help="run background jobs")
    worker.add_argument("queues", nargs="*", help="tests, documents, or both if left out")
    commands.add_parser("check-llm", help="send one small paid request to test the API key")
    evaluate = commands.add_parser("evaluate", help="measure the checker on labelled answers")
    evaluate.add_argument("file", type=Path)
    args = parser.parse_args()
    configure_logging()

    if args.command == "setup":
        setup()
    elif args.command == "api":
        uvicorn.run("botguard.api.app:create_app", factory=True, host=args.host, port=args.port)
    elif args.command == "sample-bot":
        uvicorn.run("botguard.sample.bot:app", host=args.host, port=args.port)
    elif args.command == "worker":
        work(args.queues)
    elif args.command == "check-llm":
        check_llm()
    else:
        from botguard.evaluate import evaluate_file

        print(evaluate_file(args.file))


def setup() -> None:
    from alembic import command
    from alembic.config import Config

    from botguard.crypto import encrypt
    from botguard.db import new_session
    from botguard.sample.seed import seed_sample

    encrypt("check")  # Creates the key file if there is none, or fails now if the key is bad.
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent.parent / "migrations"))
    command.upgrade(config, "head")
    with new_session() as session:
        added = seed_sample(session, get_settings())
    print("Sample shop added." if added else "Sample shop already there.")


def work(names: list[str]) -> None:
    from rq import SimpleWorker, Worker

    from botguard.jobs import QUEUES, get_queue

    if unknown := set(names) - set(QUEUES):
        sys.exit(f"Unknown queue: {', '.join(sorted(unknown))}. Use {' or '.join(QUEUES)}.")
    queues = [get_queue(name) for name in names or QUEUES]
    # macOS can crash a forked process that uses the network, so run jobs in this one there.
    worker = SimpleWorker if sys.platform == "darwin" else Worker
    worker(queues, connection=queues[0].connection).work()


def check_llm() -> None:
    from botguard.llm.base import CheckRequest, Claim, Passage, ProviderError, get_provider

    if get_settings().llm_provider == "offline":
        sys.exit("BOTGUARD_LLM_PROVIDER is offline, so there is no key to check.")
    provider = get_provider()
    request = CheckRequest(
        question="How many days do I have to return an item?",
        expected_answer="7 days.",
        bot_answer="You have 30 days to return it.",
        evidence=[Passage("1", "refunds.md", "You can return an item within 7 days of delivery.")],
    )
    try:
        judgement = provider.judge(request)
    except ProviderError as error:
        sys.exit(f"The check failed. {error}")
    if judgement.claim != Claim.CONTRADICTED:
        sys.exit(f"The key works, but {provider.version} missed an obvious mistake.")
    print(
        f"The key works. {provider.version} caught the test mistake for ${judgement.cost_usd:.4f}."
    )
