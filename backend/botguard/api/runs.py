"""Routes for test runs, results and corrections."""

import uuid

from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload

from botguard.api.deps import AgencyId, Db, OwnedBot, owned
from botguard.jobs import enqueue, execute_run_job
from botguard.llm.base import get_provider
from botguard.models import Alert, Bot, Feedback, Result, Run, Verdict, now
from botguard.runs import start_run
from botguard.schemas import AlertOut, FeedbackIn, FeedbackOut, ResultOut, RunDetail, RunOut

router = APIRouter(tags=["runs"])


@router.get("/bots/{bot_id}/runs")
def list_runs(bot: OwnedBot, session: Db) -> list[RunOut]:
    runs = session.scalars(
        select(Run)
        .where(Run.agency_id == bot.agency_id, Run.bot_id == bot.id)
        .order_by(Run.created_at.desc())
        .limit(50)
    )
    return [RunOut.model_validate(run) for run in runs]


@router.post("/bots/{bot_id}/runs", status_code=202)
def create_run(bot: OwnedBot, session: Db) -> RunOut:
    run = start_run(session, bot.agency_id, bot.id, get_provider().version)
    enqueue(execute_run_job, run.id)
    return RunOut.model_validate(run)


@router.get("/runs/{run_id}")
def get_run(
    run_id: uuid.UUID, session: Db, agency_id: AgencyId, verdict: Verdict | None = None
) -> RunDetail:
    """Progress and results. counts always covers the whole run, even when filtering."""
    run = owned(session, Run, run_id, agency_id, "run")
    of_run = (Result.agency_id == agency_id, Result.run_id == run.id)
    counts = {
        Verdict(name): total
        for name, total in session.execute(
            select(Result.verdict, func.count()).where(*of_run).group_by(Result.verdict)
        )
    }
    query = select(Result).where(*of_run).options(selectinload(Result.feedback))
    if verdict:
        query = query.where(Result.verdict == verdict)
    results = session.scalars(query.order_by(Result.created_at, Result.id))
    alert = session.scalar(
        select(Alert).where(Alert.agency_id == agency_id, Alert.run_id == run.id)
    )
    return RunDetail(
        **RunOut.model_validate(run).model_dump(),
        bot_name=session.get_one(Bot, run.bot_id).name,
        completed_questions=sum(counts.values()),
        alert=AlertOut.model_validate(alert) if alert else None,
        counts=counts,
        results=[ResultOut.model_validate(result) for result in results],
    )


@router.post("/results/{result_id}/feedback")
def correct_verdict(
    result_id: uuid.UUID, body: FeedbackIn, session: Db, agency_id: AgencyId
) -> FeedbackOut:
    """Save the user's correction. It never changes the stored verdict or score."""
    result = owned(session, Result, result_id, agency_id, "result")
    values = {"correct_verdict": body.correct_verdict, "note": body.note}
    session.execute(
        insert(Feedback)
        .values(
            id=uuid.uuid4(), created_at=now(), agency_id=agency_id, result_id=result.id, **values
        )
        .on_conflict_do_update(index_elements=[Feedback.result_id], set_=values)
    )
    session.commit()
    return FeedbackOut(correct_verdict=body.correct_verdict, note=body.note)
