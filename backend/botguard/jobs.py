"""Background jobs. The API adds them to the queue and the worker runs them."""

import logging
import uuid
from functools import lru_cache
from typing import Any

from redis import Redis
from redis.exceptions import RedisError
from rq import Callback, Queue

from botguard.config import get_settings
from botguard.db import new_session
from botguard.documents.index import index_document
from botguard.drafting import draft_questions
from botguard.errors import UserError
from botguard.llm.base import get_provider
from botguard.models import Bot, Document, DocumentStatus, DraftingStatus
from botguard.runs import RUN_TIMEOUT, STOPPED, execute_run, fail_run
from botguard.sample.seed import seed_sample

# Separate queues, so that a long document cannot hold up a test run.
TESTS = "tests"
DOCUMENTS = "documents"
QUEUES = (TESTS, DOCUMENTS)

RUN_SECONDS = int(RUN_TIMEOUT.total_seconds())
# A 10 MB text file has about 12,000 passages, which takes a laptop around 25 minutes.
DOCUMENT_SECONDS = 2 * 60 * 60

log = logging.getLogger(__name__)


@lru_cache
def get_queue(name: str) -> Queue:
    return Queue(name, connection=Redis.from_url(get_settings().redis_url))


def index_document_job(document_id: str) -> None:
    with new_session() as session:
        index_document(session, uuid.UUID(document_id))


def draft_questions_job(bot_id: str, count: int) -> None:
    with new_session() as session:
        draft_questions(session, get_provider(), uuid.UUID(bot_id), count)


def execute_run_job(run_id: str) -> None:
    execute_run(new_session, get_provider(), get_settings(), uuid.UUID(run_id))


def add_sample_job(agency_id: str) -> None:
    with new_session() as session:
        seed_sample(session, get_settings(), uuid.UUID(agency_id))


def record_failure(job: Any, connection: Any, kind: Any, error: Any, traceback: Any) -> None:
    """Show the user that a job crashed instead of leaving it “in progress”."""
    mark_failed(job.func_name.rsplit(".", 1)[-1], job.args[0])


def mark_failed(job_name: str, target: str) -> None:
    target_id = uuid.UUID(target)
    with new_session() as session:
        if job_name == execute_run_job.__name__:
            fail_run(session, target_id, STOPPED)
        elif job_name == index_document_job.__name__:
            document = session.get(Document, target_id)
            if document and document.status == DocumentStatus.PROCESSING:
                document.status = DocumentStatus.FAILED
                document.error = "This file could not be processed. Delete it and try again."
                document.content = None
        elif job_name == draft_questions_job.__name__:
            bot = session.get(Bot, target_id)
            if bot and bot.drafting_status == DraftingStatus.WORKING:
                bot.drafting_status = DraftingStatus.FAILED
                bot.drafting_error = "Drafting stopped before it finished. Try again."
        session.commit()


def enqueue(job: Any, target: uuid.UUID, *args: Any) -> None:
    is_document = job in (index_document_job, add_sample_job)
    try:
        get_queue(DOCUMENTS if is_document else TESTS).enqueue_call(
            job,
            args=(str(target), *args),
            timeout=DOCUMENT_SECONDS if is_document else RUN_SECONDS,
            result_ttl=0,
            failure_ttl=7 * 24 * 3600,
            on_failure=Callback(record_failure),
        )
    except RedisError as error:
        log.error("could not reach the job queue: %s", type(error).__name__)
        mark_failed(job.__name__, str(target))
        raise UserError(
            "queue_unavailable", "The background worker cannot be reached. Try again soon.", 503
        ) from error
