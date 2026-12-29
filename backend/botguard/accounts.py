"""Accounts: passwords, signing in, and which agency a browser belongs to."""

import hashlib
import hmac
import secrets
import uuid
from base64 import b64decode, b64encode
from datetime import UTC, datetime, timedelta
from functools import lru_cache

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from botguard.config import Settings
from botguard.errors import UserError
from botguard.models import DEFAULT_AGENCY_ID, Agency, User, UserSession

# Slow and memory-hungry on purpose. With r=8 and p=3, this is one of OWASP's suggested settings.
# Changing it makes saved passwords stop matching.
SCRYPT_N = 2**15
SESSION_LENGTH = timedelta(days=30)
MAX_FAILED_SIGN_INS = 10
LOCK_LENGTH = timedelta(minutes=15)


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    key = hashlib.scrypt(
        password.encode(), salt=salt, n=SCRYPT_N, r=8, p=3, maxmem=64 * 1024 * 1024, dklen=32
    )
    return f"{b64encode(salt).decode()}${b64encode(key).decode()}"


def password_matches(password: str, saved: str) -> bool:
    salt = b64decode(saved.split("$")[0])
    return hmac.compare_digest(hash_password(password, salt), saved)


@lru_cache
def _nobodys_hash() -> str:
    return hash_password(secrets.token_urlsafe())


def sign_up(
    session: Session, settings: Settings, email: str, password: str, agency_name: str, timezone: str
) -> User:
    """Create an account with its own agency. The first one takes over the built-in agency."""
    password_hash = hash_password(password)
    # Locking the built-in agency stops two people from both being first.
    agency = session.scalar(select(Agency).where(Agency.id == DEFAULT_AGENCY_ID).with_for_update())
    first = not has_accounts(session)
    if not first and not settings.allow_sign_up:
        raise UserError("sign_up_closed", "New accounts are not open on this BotGuard.", 403)
    if agency is None or not first:
        agency = Agency(id=uuid.uuid4())
        session.add(agency)
    agency.name = agency_name
    agency.timezone = timezone
    session.flush()
    user = User(id=uuid.uuid4(), agency_id=agency.id, email=email, password_hash=password_hash)
    session.add(user)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise UserError(
            "email_taken", "An account with this email already exists. Sign in instead.", 409
        ) from error
    return user


def has_accounts(session: Session) -> bool:
    return bool(session.scalar(select(func.count()).select_from(User)))


def sign_in(session: Session, email: str, password: str) -> User:
    now = datetime.now(UTC)
    # Locking the row counts guesses sent at the same time one by one.
    user = session.scalar(select(User).where(User.email == email).with_for_update())
    if user and user.locked_until and user.locked_until > now:
        raise UserError(
            "too_many_attempts", "Too many wrong passwords. Wait 15 minutes and try again.", 429
        )
    # Do the slow check for unknown emails too, so timing does not show which ones exist.
    correct = password_matches(password, user.password_hash if user else _nobodys_hash())
    if user is None or not correct:
        if user:
            user.failed_sign_ins += 1
            if user.failed_sign_ins >= MAX_FAILED_SIGN_INS:
                user.failed_sign_ins, user.locked_until = 0, now + LOCK_LENGTH
        session.commit()
        raise UserError("wrong_sign_in", "The email or password is wrong.", 401)
    user.failed_sign_ins, user.locked_until = 0, None
    session.commit()
    return user


def start_session(session: Session, user: User) -> str:
    """Return the secret for the browser's cookie. Only its hash is saved."""
    now = datetime.now(UTC)
    token = secrets.token_urlsafe(32)
    session.execute(
        delete(UserSession).where(UserSession.user_id == user.id, UserSession.expires_at < now)
    )
    session.add(
        UserSession(
            agency_id=user.agency_id,
            user_id=user.id,
            token_hash=_token_hash(token),
            expires_at=now + SESSION_LENGTH,
        )
    )
    session.commit()
    return token


def user_for(session: Session, token: str) -> User | None:
    return session.scalar(
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(
            UserSession.token_hash == _token_hash(token),
            UserSession.expires_at > datetime.now(UTC),
        )
    )


def end_session(session: Session, token: str) -> None:
    session.execute(delete(UserSession).where(UserSession.token_hash == _token_hash(token)))
    session.commit()


def set_password(session: Session, email: str, password: str) -> bool:
    """Change a password and sign out every browser. False if there is no such account."""
    user = session.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        return False
    user.password_hash = hash_password(password)
    user.failed_sign_ins, user.locked_until = 0, None
    session.execute(delete(UserSession).where(UserSession.user_id == user.id))
    session.commit()
    return True


def _token_hash(token: str) -> str:
    # The token is long and random, so a fast hash is enough.
    return hashlib.sha256(token.encode()).hexdigest()
