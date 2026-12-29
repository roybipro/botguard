"""Creates the sample shop, ready to test, the first time BotGuard starts."""

import uuid
from importlib.resources import files

from sqlalchemy import select
from sqlalchemy.orm import Session

from botguard.config import Settings
from botguard.documents.index import index_document
from botguard.models import (
    DEFAULT_AGENCY_ID,
    Agency,
    Bot,
    Chunk,
    Document,
    Question,
    QuestionStatus,
    now,
)

REFUNDS, SHIPPING, CARE = "refund-policy.md", "shipping-policy.md", "care-and-warranty.md"
NO_ANSWER = "The documents do not say, so the bot should say it does not know."

# Question, expected answer, source document and exact source text (None if not answerable).
QUESTIONS: list[tuple[str, str, str | None, str | None]] = [
    (
        "How many days do I have to return an item for a refund?",
        "7 days from delivery, if the item is unused.",
        REFUNDS,
        "You can return an unused item within 7 days of delivery for a full refund.",
    ),
    (
        "When is shipping free?",
        "On orders over $75.",
        SHIPPING,
        "Shipping is free on orders over $75.",
    ),
    (
        "Can I return something I bought on sale?",
        "No, sale items cannot be returned.",
        REFUNDS,
        "Sale items cannot be returned or exchanged.",
    ),
    (
        "Can your mugs go in the dishwasher?",
        "Yes, stoneware mugs are dishwasher safe.",
        CARE,
        "Stoneware mugs and plates are dishwasher safe.",
    ),
    ("Do you have a loyalty programme?", NO_ANSWER, None, None),
    (
        "What should I do if my order arrives damaged?",
        "Send a photo within 48 hours of delivery for a free replacement.",
        REFUNDS,
        "If an item arrives damaged, send us a photo within 48 hours of delivery.",
    ),
    (
        "How long does standard delivery take?",
        "3 to 5 working days.",
        SHIPPING,
        "Standard delivery takes 3 to 5 working days and costs $6.",
    ),
    (
        "How much does express delivery cost?",
        "$12.",
        SHIPPING,
        "Express delivery costs $12 and arrives the next working day.",
    ),
    (
        "How long until a refund reaches my card?",
        "Within 5 working days after the item is received.",
        REFUNDS,
        "Refunds reach your card within 5 working days after we receive the item.",
    ),
    (
        "Is there a warranty on your stoneware?",
        "Yes, 2 years against cracks.",
        CARE,
        "Our stoneware has a 2 year warranty against cracks.",
    ),
    ("Do you run pottery classes?", NO_ANSWER, None, None),
    (
        "What gift card amounts do you sell?",
        "$25, $50 and $100.",
        CARE,
        "Gift cards are sold in amounts of $25, $50 and $100 and never expire.",
    ),
]


def ensure_agency(session: Session) -> None:
    if session.get(Agency, DEFAULT_AGENCY_ID) is None:
        session.add(Agency(id=DEFAULT_AGENCY_ID, name="My agency"))
        session.commit()


def seed_sample(session: Session, settings: Settings) -> Bot | None:
    """Add the sample bot, its documents and its approved questions, unless it is there already."""
    ensure_agency(session)
    if session.scalar(
        select(Bot).where(Bot.agency_id == DEFAULT_AGENCY_ID, Bot.is_sample.is_(True))
    ):
        return None

    owner = {"agency_id": DEFAULT_AGENCY_ID}
    bot = Bot(
        id=uuid.uuid4(),
        name="Fern & Clay (sample shop)",
        url=settings.sample_bot_url,
        request_template={"message": "{{question}}"},
        reply_path="reply",
        requests_per_minute=300,
        is_sample=True,
        permission_confirmed_at=now(),
        **owner,
    )
    session.add(bot)
    session.flush()
    for name in (REFUNDS, SHIPPING, CARE):
        content = (files("botguard.sample") / "docs" / name).read_bytes()
        document = Document(
            id=uuid.uuid4(),
            bot_id=bot.id,
            filename=name,
            size_bytes=len(content),
            content=content,
            **owner,
        )
        session.add(document)
        session.flush()
        index_document(session, document.id)

    chunks = session.scalars(select(Chunk).where(Chunk.bot_id == bot.id)).all()
    for text, expected, document_name, source in QUESTIONS:
        chunk_id = next((chunk.id for chunk in chunks if source and source in chunk.text), None)
        session.add(
            Question(
                bot_id=bot.id,
                text=text,
                expected_answer=expected,
                answerable=source is not None,
                source_document=document_name,
                source_text=source,
                chunk_id=chunk_id,
                status=QuestionStatus.APPROVED,
                created_at=now(),
                **owner,
            )
        )
    session.commit()
    return bot
