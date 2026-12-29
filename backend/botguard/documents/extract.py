"""Turns an uploaded file into plain text."""

import io
from pathlib import PurePath

from pypdf import PdfReader

from botguard.errors import UserError
from botguard.text import clean

SUPPORTED = {".pdf", ".md", ".markdown", ".txt"}


def check_filename(filename: str) -> str:
    """Return a safe display name, or raise if the type is not supported."""
    name = PurePath(clean(filename).replace("\\", "/")).name[-255:]
    if PurePath(name).suffix.lower() not in SUPPORTED:
        raise UserError("unsupported_file", "Upload a PDF, Markdown or text file.")
    return name


def extract_text(filename: str, content: bytes) -> str:
    if PurePath(filename).suffix.lower() == ".pdf":
        text = _pdf_text(content)
        empty = "No text was found in this PDF. Scanned pages need text recognition (OCR) first."
    else:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise UserError(
                "unreadable_file", "This file is not UTF-8 text. Save it as UTF-8 and try again."
            ) from error
        empty = "This file is empty."
    text = clean(text)
    if not text.strip():
        raise UserError("empty_file", empty)
    return text


def _pdf_text(content: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted and not reader.decrypt(""):
            raise UserError("locked_file", "This PDF has a password. Remove it and try again.")
        return "\n\n".join(page.extract_text() for page in reader.pages)
    except UserError:
        raise
    except Exception as error:  # pypdf raises many types on damaged files
        raise UserError("unreadable_file", "This PDF is damaged and could not be read.") from error
