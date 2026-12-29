"""Encryption for bot keys."""

import os
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet

from botguard.config import get_settings


def load_or_create_key(path: Path) -> bytes:
    """Return the key in path, creating it (owner-readable only) the first time."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return path.read_bytes().strip()
    key = Fernet.generate_key()
    with os.fdopen(descriptor, "wb") as file:
        file.write(key)
    return key


@lru_cache
def _cipher() -> Fernet:
    settings = get_settings()
    if settings.secret_key and settings.secret_key.get_secret_value():
        return Fernet(settings.secret_key.get_secret_value().encode())
    return Fernet(load_or_create_key(settings.secret_key_file))


def encrypt(plaintext: str) -> str:
    return _cipher().encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    return _cipher().decrypt(token.encode()).decode()
