"""Routes for uploading and searching documents."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, UploadFile
from sqlalchemy import select

from botguard.api.deps import AgencyId, Db, OwnedBot, owned
from botguard.config import get_settings
from botguard.documents.extract import check_filename
from botguard.documents.search import search_chunks
from botguard.errors import UserError
from botguard.jobs import enqueue, index_document_job
from botguard.models import Document
from botguard.schemas import DocumentOut, SearchHit

router = APIRouter(tags=["documents"])


@router.get("/bots/{bot_id}/documents")
def list_documents(bot: OwnedBot, session: Db) -> list[DocumentOut]:
    documents = session.scalars(
        select(Document)
        .where(Document.agency_id == bot.agency_id, Document.bot_id == bot.id)
        .order_by(Document.created_at, Document.id)
    )
    return [DocumentOut.model_validate(document) for document in documents]


@router.post("/bots/{bot_id}/documents", status_code=202)
def upload_document(bot: OwnedBot, file: UploadFile, session: Db) -> DocumentOut:
    filename = check_filename(file.filename or "")
    limit = get_settings().max_upload_bytes
    content = file.file.read(limit + 1)
    if len(content) > limit:
        raise UserError("file_too_large", f"Files can be up to {limit // (1024 * 1024)} MB.", 413)
    document = Document(
        id=uuid.uuid4(),
        agency_id=bot.agency_id,
        bot_id=bot.id,
        filename=filename,
        size_bytes=len(content),
        content=content,
    )
    session.add(document)
    session.commit()
    enqueue(index_document_job, document.id)
    return DocumentOut.model_validate(document)


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: uuid.UUID, session: Db, agency_id: AgencyId) -> None:
    session.delete(owned(session, Document, document_id, agency_id, "document"))
    session.commit()


@router.get("/bots/{bot_id}/search")
def search(
    bot: OwnedBot, session: Db, q: Annotated[str, Query(min_length=1, max_length=1000)]
) -> list[SearchHit]:
    chunks = search_chunks(session, bot.agency_id, bot.id, q.replace("\x00", ""))
    return [
        SearchHit(chunk_id=chunk.id, document=chunk.document.filename, text=chunk.text)
        for chunk in chunks
    ]
