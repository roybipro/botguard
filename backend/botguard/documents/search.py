"""Finds source text with embeddings and keywords together."""

import uuid

from sqlalchemy import cast, func, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.types import Text

from botguard.documents.embed import embed_query, embedding_model_name
from botguard.models import Chunk

CANDIDATES = 20
# The usual constant for reciprocal rank fusion; it stops one first place from dominating.
RANK_CONSTANT = 60


def search_chunks(
    session: Session, agency_id: uuid.UUID, bot_id: uuid.UUID, query: str, limit: int = 4
) -> list[Chunk]:
    """Rank chunks by meaning and by keywords, then merge the two rankings."""
    owned = (Chunk.agency_id == agency_id, Chunk.bot_id == bot_id)
    by_meaning = session.scalars(
        select(Chunk.id)
        .where(*owned, Chunk.embedding_model == embedding_model_name())
        .order_by(Chunk.embedding.cosine_distance(embed_query(query)), Chunk.id)
        .limit(CANDIDATES)
    ).all()

    # Any matching word counts. PostgreSQL would otherwise require every word of the question.
    all_words = cast(func.plainto_tsquery("english", query), Text)
    any_word = cast(func.replace(all_words, " & ", " | "), TSQUERY)
    by_keyword = session.scalars(
        select(Chunk.id)
        .where(*owned, Chunk.search.op("@@")(any_word))
        .order_by(func.ts_rank_cd(Chunk.search, any_word).desc(), Chunk.id)
        .limit(CANDIDATES)
    ).all()

    scores: dict[uuid.UUID, float] = {}
    for ranking in (by_meaning, by_keyword):
        for rank, chunk_id in enumerate(ranking):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1 / (RANK_CONSTANT + rank)
    best = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))[:limit]

    chunks = session.scalars(
        select(Chunk).where(*owned, Chunk.id.in_(best)).options(joinedload(Chunk.document))
    )
    return sorted(chunks, key=lambda chunk: best.index(chunk.id))
