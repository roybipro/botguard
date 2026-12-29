"""Routes for signing up, signing in and account settings."""

import logging

from fastapi import APIRouter, Response
from sqlalchemy.orm import Session

from botguard import accounts
from botguard.api.deps import COOKIE, CurrentUser, Db, SessionToken
from botguard.config import get_settings
from botguard.errors import UserError
from botguard.jobs import add_sample_job, enqueue
from botguard.models import DEFAULT_AGENCY_ID, Agency, User
from botguard.schemas import AccountOut, AccountUpdate, DeleteAccount, SignIn, SignUp

router = APIRouter(tags=["account"])


@router.post("/account", status_code=201)
def sign_up(body: SignUp, session: Db, response: Response) -> AccountOut:
    """Create an agency and its account, and sign in."""
    password = body.password.get_secret_value()
    user = accounts.sign_up(
        session, get_settings(), body.email, password, body.agency_name, body.timezone
    )
    if user.agency_id != DEFAULT_AGENCY_ID:  # Setup already gave that one its sample shop.
        try:
            enqueue(add_sample_job, user.agency_id)
        except UserError:
            # The account works without the sample shop, so do not fail the sign-up.
            logging.getLogger(__name__).error("no sample shop for agency %s", user.agency_id)
    _set_cookie(response, accounts.start_session(session, user))
    return _account(session, user)


@router.post("/session", status_code=201)
def sign_in(body: SignIn, session: Db, response: Response) -> AccountOut:
    user = accounts.sign_in(session, body.email, body.password.get_secret_value())
    _set_cookie(response, accounts.start_session(session, user))
    return _account(session, user)


@router.delete("/session", status_code=204)
def sign_out(session: Db, response: Response, token: SessionToken = None) -> None:
    if token:
        accounts.end_session(session, token)
    response.delete_cookie(COOKIE)


@router.get("/account")
def get_account(user: CurrentUser, session: Db) -> AccountOut:
    return _account(session, user)


@router.patch("/account")
def update_account(
    body: AccountUpdate, user: CurrentUser, session: Db, response: Response
) -> AccountOut:
    if body.new_password:
        _check_password(user, body.current_password.get_secret_value())
    agency = session.get_one(Agency, user.agency_id)
    if body.agency_name is not None:
        agency.name = body.agency_name
    if body.timezone is not None:
        agency.timezone = body.timezone
    if body.wants_alerts is not None:
        user.wants_alerts = body.wants_alerts
    session.commit()
    if body.new_password:
        accounts.set_password(session, user.email, body.new_password.get_secret_value())
        _set_cookie(response, accounts.start_session(session, user))
    return _account(session, user)


@router.post("/account/delete", status_code=204)
def delete_account(body: DeleteAccount, user: CurrentUser, session: Db, response: Response) -> None:
    """Delete the agency and, through the database, everything it has."""
    _check_password(user, body.password.get_secret_value())
    session.delete(session.get_one(Agency, user.agency_id))
    session.commit()
    response.delete_cookie(COOKIE)


def _check_password(user: User, password: str) -> None:
    if not accounts.password_matches(password, user.password_hash):
        raise UserError("wrong_password", "The current password is wrong.")


def _account(session: Session, user: User) -> AccountOut:
    agency = session.get_one(Agency, user.agency_id)
    return AccountOut(
        email=user.email,
        agency_name=agency.name,
        timezone=agency.timezone,
        wants_alerts=user.wants_alerts,
    )


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(accounts.SESSION_LENGTH.total_seconds()),
        httponly=True,
        # Other websites cannot send this cookie with a change, only when following a link here.
        samesite="lax",
        secure=get_settings().public_url.startswith("https://"),
    )
