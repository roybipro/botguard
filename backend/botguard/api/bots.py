"""Routes for bots."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter
from sqlalchemy import select

from botguard.api.deps import AgencyId, Db, OwnedBot
from botguard.bots.client import BotConnection, ask, connection_for
from botguard.config import get_settings
from botguard.crypto import encrypt
from botguard.models import Bot
from botguard.schemas import BotCreate, BotCreated, BotOut, BotUpdate

router = APIRouter(prefix="/bots", tags=["bots"])

TEST_MESSAGE = "Hello, what can you help me with?"


@router.get("")
def list_bots(session: Db, agency_id: AgencyId) -> list[BotOut]:
    bots = session.scalars(
        select(Bot).where(Bot.agency_id == agency_id).order_by(Bot.created_at, Bot.id)
    )
    return [BotOut.of(bot) for bot in bots]


@router.post("", status_code=201)
def add_bot(body: BotCreate, session: Db, agency_id: AgencyId) -> BotCreated:
    """Send a test message, and save the bot only if the reply can be read."""
    key = body.key.get_secret_value() if body.key else None
    connection = BotConnection(
        url=body.url,
        request_template=body.request_template,
        reply_path=body.reply_path,
        auth_header=body.auth_header,
        auth_prefix=body.auth_prefix,
        key=key,
    )
    # Fail fast here: the user is waiting and can simply press the button again.
    settings = get_settings().model_copy(update={"bot_retries": 0})
    reply = ask(connection, TEST_MESSAGE, settings)
    bot = Bot(
        id=uuid.uuid4(),
        agency_id=agency_id,
        name=body.name,
        url=body.url,
        encrypted_key=encrypt(key) if key else None,
        auth_header=body.auth_header,
        auth_prefix=body.auth_prefix,
        request_template=body.request_template,
        reply_path=body.reply_path,
        requests_per_minute=body.requests_per_minute,
        permission_confirmed_at=datetime.now(UTC),
        nightly_from=datetime.now(UTC) if body.nightly else None,
    )
    session.add(bot)
    session.commit()
    return BotCreated(bot=BotOut.of(bot), test_reply=reply.text[:2000])


@router.get("/{bot_id}")
def get_bot(bot: OwnedBot) -> BotOut:
    return BotOut.of(bot)


@router.patch("/{bot_id}")
def update_bot(bot: OwnedBot, body: BotUpdate, session: Db) -> BotOut:
    """Turn nightly runs on or off. Turning them on starts with the coming night."""
    if body.nightly != bot.nightly:
        bot.nightly_from = datetime.now(UTC) if body.nightly else None
        session.commit()
    return BotOut.of(bot)


@router.post("/{bot_id}/test")
def test_bot(bot: OwnedBot) -> dict[str, str]:
    settings = get_settings().model_copy(update={"bot_retries": 0})
    return {"test_reply": ask(connection_for(bot), TEST_MESSAGE, settings).text[:2000]}


@router.delete("/{bot_id}", status_code=204)
def delete_bot(bot: OwnedBot, session: Db) -> None:
    """Delete the bot and, through the database, its documents, questions, runs and results."""
    session.delete(bot)
    session.commit()
