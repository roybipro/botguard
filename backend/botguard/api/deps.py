"""Who is calling, and lookups that never cross agencies."""

import uuid
from typing import Annotated

from fastapi import Cookie, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from botguard.accounts import user_for
from botguard.db import session_dependency
from botguard.errors import UserError, not_found
from botguard.models import AgencyOwned, Bot, User

COOKIE = "botguard_session"

Db = Annotated[Session, Depends(session_dependency)]
SessionToken = Annotated[str | None, Cookie(alias=COOKIE, include_in_schema=False)]


def current_user(session: Db, token: SessionToken = None) -> User:
    user = user_for(session, token) if token else None
    if user is None:
        raise UserError("not_signed_in", "Sign in to continue.", 401)
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def current_agency(user: CurrentUser) -> uuid.UUID:
    return user.agency_id


AgencyId = Annotated[uuid.UUID, Depends(current_agency)]


def owned[Row: AgencyOwned](
    session: Session, model: type[Row], row_id: uuid.UUID, agency_id: uuid.UUID, thing: str
) -> Row:
    """Fetch a row of this agency. Another agency's row looks exactly like a missing one."""
    row = session.scalar(select(model).where(model.id == row_id, model.agency_id == agency_id))
    if row is None:
        raise not_found(thing)
    return row


def owned_bot(bot_id: uuid.UUID, session: Db, agency_id: AgencyId) -> Bot:
    return owned(session, Bot, bot_id, agency_id, "bot")


OwnedBot = Annotated[Bot, Depends(owned_bot)]
