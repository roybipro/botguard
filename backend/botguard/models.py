"""Database tables. Every table except agencies carries agency_id, and every query filters on it."""

import enum
import uuid
from datetime import UTC, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

EMBEDDING_DIMENSIONS = 384

# Release 1 has no accounts, so everything belongs to this one agency.
DEFAULT_AGENCY_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")


class Verdict(enum.StrEnum):
    SUPPORTED = "supported"
    CONTRADICTED = "contradicted"
    NOT_FOUND = "not_found"
    CORRECT_REFUSAL = "correct_refusal"
    WRONG_REFUSAL = "wrong_refusal"
    ERROR = "error"


class DocumentStatus(enum.StrEnum):
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class QuestionStatus(enum.StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    REJECTED = "rejected"


class RunStatus(enum.StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class DraftingStatus(enum.StrEnum):
    IDLE = "idle"
    WORKING = "working"
    FAILED = "failed"


ACTIVE_RUN = (RunStatus.QUEUED, RunStatus.RUNNING)


def one_of(column: str, values: type[enum.StrEnum]) -> CheckConstraint:
    options = ", ".join(f"'{value}'" for value in values)
    return CheckConstraint(f"{column} IN ({options})", name=f"{column}_valid")


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Identified:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Agency(Identified, Base):
    __tablename__ = "agencies"

    name: Mapped[str] = mapped_column(String(200))
    monthly_check_limit: Mapped[int] = mapped_column(default=4500)


class AgencyOwned(Identified):
    agency_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("agencies.id", ondelete="CASCADE"), index=True
    )


class Bot(AgencyOwned, Base):
    __tablename__ = "bots"
    __table_args__ = (one_of("drafting_status", DraftingStatus),)

    name: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(Text)
    encrypted_key: Mapped[str | None] = mapped_column(Text)
    auth_header: Mapped[str] = mapped_column(String(100), default="Authorization")
    auth_prefix: Mapped[str] = mapped_column(String(50), default="Bearer ")
    request_template: Mapped[dict[str, Any]] = mapped_column(JSONB)
    reply_path: Mapped[str] = mapped_column(String(200))
    requests_per_minute: Mapped[int] = mapped_column(default=60)
    is_sample: Mapped[bool] = mapped_column(default=False)
    permission_confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    drafting_status: Mapped[str] = mapped_column(String(20), default=DraftingStatus.IDLE)
    drafting_error: Mapped[str | None] = mapped_column(Text)
    drafting_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Document(AgencyOwned, Base):
    __tablename__ = "documents"
    __table_args__ = (one_of("status", DocumentStatus),)

    bot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bots.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    size_bytes: Mapped[int]
    # The upload, kept only until the worker has indexed it.
    content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    status: Mapped[str] = mapped_column(String(20), default=DocumentStatus.PROCESSING)
    error: Mapped[str | None] = mapped_column(Text)


class Chunk(AgencyOwned, Base):
    __tablename__ = "chunks"
    __table_args__ = (Index("ix_chunks_search", "search", postgresql_using="gin"),)

    bot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bots.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[Any] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    # Vectors from different models cannot be compared, so search filters on this.
    embedding_model: Mapped[str] = mapped_column(String(200))
    search: Mapped[Any] = mapped_column(
        TSVECTOR, Computed("to_tsvector('english', text)", persisted=True), deferred=True
    )

    document: Mapped[Document] = relationship()


class Question(AgencyOwned, Base):
    __tablename__ = "questions"
    __table_args__ = (one_of("status", QuestionStatus),)

    bot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bots.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)
    expected_answer: Mapped[str] = mapped_column(Text)
    # False means the documents hold no answer, so the bot should say it does not know.
    answerable: Mapped[bool]
    source_document: Mapped[str | None] = mapped_column(String(255))
    source_text: Mapped[str | None] = mapped_column(Text)
    chunk_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("chunks.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default=QuestionStatus.DRAFT)


class Run(AgencyOwned, Base):
    __tablename__ = "runs"
    __table_args__ = (
        one_of("status", RunStatus),
        # The database, not the API, guarantees one active run per bot.
        Index(
            "uq_runs_one_active",
            "bot_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )

    bot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bots.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default=RunStatus.QUEUED)
    checker_version: Mapped[str] = mapped_column(String(200))
    total_questions: Mapped[int]
    # Passed answers as a percentage of answers that got a verdict. Null if none did.
    score: Mapped[float | None]
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Result(AgencyOwned, Base):
    """One answer and its verdict. Copies the question so later edits cannot rewrite history."""

    __tablename__ = "results"
    __table_args__ = (
        UniqueConstraint("run_id", "question_id", name="uq_results_run_question"),
        one_of("verdict", Verdict),
    )

    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), index=True
    )
    question_text: Mapped[str] = mapped_column(Text)
    expected_answer: Mapped[str] = mapped_column(Text)
    bot_answer: Mapped[str | None] = mapped_column(Text)
    verdict: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(Text)
    source_document: Mapped[str | None] = mapped_column(String(255))
    source_text: Mapped[str | None] = mapped_column(Text)
    source_quote: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float | None]
    response_ms: Mapped[int | None]
    cost_usd: Mapped[float] = mapped_column(default=0.0)

    feedback: Mapped["Feedback | None"] = relationship(back_populates="result")


class Feedback(AgencyOwned, Base):
    __tablename__ = "feedback"
    __table_args__ = (one_of("correct_verdict", Verdict),)

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("results.id", ondelete="CASCADE"), unique=True
    )
    correct_verdict: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(Text, default="")

    result: Mapped[Result] = relationship(back_populates="feedback")
