"""Who is calling, and lookups that never cross agencies."""

import uuid
from typing import Annotated

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from botguard.db import session_dependency
from botguard.errors import not_found
from botguard.models import DEFAULT_AGENCY_ID, AgencyOwned, Bot


def current_agency() -> uuid.UUID:
    """Release 1 has no login. Release 2 replaces this function, and no route changes."""
    return DEFAULT_AGENCY_ID


Db = Annotated[Session, Depends(session_dependency)]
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
