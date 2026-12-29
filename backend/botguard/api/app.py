"""The BotGuard web API."""

import logging
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from sqlalchemy import text
from starlette.middleware.trustedhost import TrustedHostMiddleware

from botguard import __version__
from botguard.accounts import has_accounts
from botguard.api import accounts, bots, documents, questions, runs
from botguard.api.deps import Db
from botguard.config import get_settings, split_list
from botguard.errors import UserError
from botguard.llm.base import get_provider
from botguard.logs import configure_logging
from botguard.schemas import Meta

# Room for the multipart wrapping around a file of the largest allowed size.
MULTIPART_OVERHEAD = 100_000


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status)


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    app = FastAPI(title="BotGuard API", version=__version__)
    origins = set(split_list(settings.allowed_origins))

    @app.middleware("http")
    async def guard(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # Another website must not be able to act through a signed-in browser.
        origin = request.headers.get("origin")
        own_origin = f"{request.url.scheme}://{request.url.netloc}"
        if origin and origin.lower() != own_origin and origin.lower() not in origins:
            return error_response(403, "origin_blocked", "This website may not call BotGuard.")
        length = request.headers.get("content-length", "0")
        if length.isdecimal() and int(length) > settings.max_upload_bytes + MULTIPART_OVERHEAD:
            limit = settings.max_upload_bytes // (1024 * 1024)
            return error_response(413, "file_too_large", f"Files can be up to {limit} MB.")
        return await call_next(request)

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=split_list(settings.allowed_hosts))

    @app.exception_handler(UserError)
    async def user_error(_: Request, error: UserError) -> JSONResponse:
        return error_response(error.status, error.code, error.message)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(_: Request, error: RequestValidationError) -> JSONResponse:
        # Never echo the input: it may hold a bot key.
        first = error.errors()[0]
        field = ".".join(str(part) for part in first["loc"][1:])
        message = first["msg"].removeprefix("Value error, ")
        if first["type"] != "value_error" and field:
            message = f"{field}: {message}"
        return error_response(422, "invalid_input", message)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception) -> JSONResponse:
        logging.getLogger(__name__).error("request to %s failed", request.url.path)
        return error_response(500, "internal", "Something went wrong in BotGuard.")

    @app.get("/health", tags=["system"])
    def health(session: Db) -> dict[str, str]:
        session.execute(text("SELECT 1"))
        return {"status": "ok"}

    @app.get("/meta", tags=["system"])
    def meta(session: Db) -> Meta:
        """How this copy is set up. The privacy, sign-up and settings pages show this."""
        accounts_exist = has_accounts(session)
        offline = settings.llm_provider == "offline"
        return Meta(
            version=__version__,
            llm_provider=settings.llm_provider,
            llm_model=None if offline else settings.llm_model,
            checker_version=get_provider().version,
            max_upload_bytes=settings.max_upload_bytes,
            email=settings.email,
            has_accounts=accounts_exist,
            sign_up_open=settings.allow_sign_up or not accounts_exist,
        )

    for module in (accounts, bots, documents, questions, runs):
        app.include_router(module.router)
    return app
