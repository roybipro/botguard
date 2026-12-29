"""Indexes an uploaded document so it can be searched."""

import logging
import uuid

from sqlalchemy import delete
from sqlalchemy.orm import Session

from botguard.documents.chunk import split_text
from botguard.documents.embed import embed_passages, embedding_model_name
from botguard.documents.extract import extract_text
from botguard.errors import UserError
from botguard.models import Chunk, Document, DocumentStatus

log = logging.getLogger(__name__)


def index_document(session: Session, document_id: uuid.UUID) -> None:
    """Extract, split and embed a document. Safe to run twice."""
    document = session.get(Document, document_id)
    if document is None or document.status != DocumentStatus.PROCESSING:
        return
    try:
        passages = split_text(extract_text(document.filename, document.content or b""))
        vectors = embed_passages(passages)
    except UserError as error:
        document.status = DocumentStatus.FAILED
        document.error = error.message
        document.content = None
        session.commit()
        return

    session.execute(delete(Chunk).where(Chunk.document_id == document.id))
    session.add_all(
        Chunk(
            agency_id=document.agency_id,
            bot_id=document.bot_id,
            document_id=document.id,
            position=position,
            text=passage,
            embedding=vector,
            embedding_model=embedding_model_name(),
        )
        for position, (passage, vector) in enumerate(zip(passages, vectors, strict=True))
    )
    document.status = DocumentStatus.READY
    document.content = None
    session.commit()
    log.info("indexed document %s into %d chunks", document.id, len(passages))
