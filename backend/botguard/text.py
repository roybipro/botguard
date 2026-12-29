"""Small text helpers shared by indexing, drafting and checking."""

import re


def clean(text: str) -> str:
    """Drop characters PostgreSQL cannot store and normalise line endings."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    return text.encode("utf-8", "ignore").decode("utf-8")


def locate_quote(quote: str, source: str) -> str | None:
    """Return the exact passage of source that matches quote, ignoring case and spacing.

    A model may change spacing when it copies text. The returned value is always a literal
    slice of source, so anything shown as proof really is in the document.
    """
    words = quote.split()
    if not words:
        return None
    pattern = r"\s+".join(re.escape(word) for word in words)
    match = re.search(pattern, source, re.IGNORECASE)
    return match.group(0) if match else None
