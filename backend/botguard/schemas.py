"""Shapes of API requests and responses."""

import json
import re
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
    field_validator,
    model_validator,
)

from botguard.bots.client import PLACEHOLDER
from botguard.models import Bot, Verdict
from botguard.text import clean


def _short(limit: int) -> Any:
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=limit)


Name = Annotated[str, _short(200)]
LongText = Annotated[str, _short(4000)]

# Headers BotGuard sets itself, or that would change how the request is sent.
_RESERVED_HEADERS = {"host", "content-length", "content-type", "transfer-encoding", "connection"}


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def drop_unstorable_characters(cls, value: Any) -> Any:
        return clean(value) if isinstance(value, str) else value


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class BotCreate(Input):
    name: Name
    url: Annotated[str, _short(2000)]
    key: SecretStr | None = None
    auth_header: Annotated[str, _short(100)] = "Authorization"
    auth_prefix: Annotated[str, StringConstraints(max_length=50)] = "Bearer "
    request_template: dict[str, Any] = {"message": PLACEHOLDER}
    reply_path: Annotated[str, _short(200)] = "reply"
    requests_per_minute: int = Field(default=60, ge=1, le=600)
    permission_confirmed: bool

    @field_validator("key")
    @classmethod
    def usable_key(cls, value: SecretStr | None) -> SecretStr | None:
        key = value.get_secret_value().strip() if value else ""
        if not key:
            return None
        if len(key) > 4000 or not re.fullmatch(r"[\x21-\x7e]+", key):
            raise ValueError("The key has spaces or characters that cannot be sent.")
        return SecretStr(key)

    @field_validator("auth_header")
    @classmethod
    def usable_header(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9-]+", value) or value.lower() in _RESERVED_HEADERS:
            raise ValueError("Enter a valid header name, such as Authorization or X-API-Key.")
        return value

    @field_validator("auth_prefix")
    @classmethod
    def usable_prefix(cls, value: str) -> str:
        if not re.fullmatch(r"[\x20-\x7e]*", value):
            raise ValueError("The key prefix has characters that cannot be sent.")
        return value

    @field_validator("request_template")
    @classmethod
    def has_placeholder(cls, value: dict[str, Any]) -> dict[str, Any]:
        if PLACEHOLDER not in json.dumps(value):
            raise ValueError(f"Put {PLACEHOLDER} in the request where the question should go.")
        return value

    @model_validator(mode="after")
    def permission(self) -> Self:
        if not self.permission_confirmed:
            raise ValueError("Confirm that you own this bot or have permission to test it.")
        return self


class BotOut(Output):
    """Leaves out the key on purpose. has_key says only whether one is saved."""

    id: uuid.UUID
    name: str
    url: str
    has_key: bool
    request_template: dict[str, Any]
    reply_path: str
    requests_per_minute: int
    is_sample: bool
    drafting_status: str
    drafting_error: str | None
    created_at: datetime

    @classmethod
    def of(cls, bot: Bot) -> Self:
        fields = {name: getattr(bot, name) for name in cls.model_fields if name != "has_key"}
        return cls(has_key=bot.encrypted_key is not None, **fields)


class BotCreated(BaseModel):
    bot: BotOut
    test_reply: str


class DocumentOut(Output):
    id: uuid.UUID
    filename: str
    size_bytes: int
    status: str
    error: str | None
    created_at: datetime


class SearchHit(BaseModel):
    chunk_id: uuid.UUID
    document: str
    text: str


class DraftRequest(Input):
    count: int = Field(default=20, ge=1, le=50)


class QuestionOut(Output):
    id: uuid.UUID
    text: str
    expected_answer: str
    answerable: bool
    source_document: str | None
    source_text: str | None
    status: str


class QuestionUpdate(Input):
    text: LongText | None = None
    expected_answer: LongText | None = None
    answerable: bool | None = None
    status: Literal["draft", "approved", "rejected"] | None = None


class RunOut(Output):
    id: uuid.UUID
    bot_id: uuid.UUID
    status: str
    score: float | None
    total_questions: int
    checker_version: str
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class FeedbackIn(Input):
    correct_verdict: Verdict
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""


class FeedbackOut(Output):
    correct_verdict: Verdict
    note: str


class ResultOut(Output):
    id: uuid.UUID
    question_text: str
    expected_answer: str
    bot_answer: str | None
    verdict: Verdict
    reason: str
    source_document: str | None
    source_text: str | None
    source_quote: str | None
    confidence: float | None
    response_ms: int | None
    cost_usd: float
    feedback: FeedbackOut | None


class RunDetail(RunOut):
    bot_name: str
    completed_questions: int
    counts: dict[Verdict, int]
    results: list[ResultOut]


class Meta(BaseModel):
    version: str
    llm_provider: str
    llm_model: str | None
    checker_version: str
    max_upload_bytes: int
