"""Sends a question to a customer's bot and reads the answer."""

import json
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlunsplit

import httpx

from botguard.bots.address import Target, resolve
from botguard.config import Settings
from botguard.crypto import decrypt
from botguard.errors import UserError
from botguard.models import Bot
from botguard.text import clean

PLACEHOLDER = "{{question}}"
MAX_REPLY_BYTES = 1_000_000
MAX_REDIRECTS = 3


@dataclass(frozen=True)
class BotConnection:
    url: str
    request_template: dict[str, Any]
    reply_path: str
    auth_header: str = "Authorization"
    auth_prefix: str = "Bearer "
    key: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class BotReply:
    text: str
    response_ms: int


class BotError(UserError):
    """The bot could not be reached or its reply could not be read."""

    def __init__(self, code: str, message: str, *, retry: bool = False) -> None:
        super().__init__(code, message)
        self.retry = retry


def connection_for(bot: Bot) -> BotConnection:
    return BotConnection(
        url=bot.url,
        request_template=bot.request_template,
        reply_path=bot.reply_path,
        auth_header=bot.auth_header,
        auth_prefix=bot.auth_prefix,
        key=decrypt(bot.encrypted_key) if bot.encrypted_key else None,
    )


def fill_template(template: Any, question: str) -> Any:
    if isinstance(template, str):
        return template.replace(PLACEHOLDER, question)
    if isinstance(template, list):
        return [fill_template(item, question) for item in template]
    if isinstance(template, dict):
        return {key: fill_template(value, question) for key, value in template.items()}
    return template


def read_path(body: Any, path: str) -> str:
    """Follow a dotted path such as choices.0.message.content to the reply text."""
    value = body
    for part in path.split("."):
        if isinstance(value, dict) and part in value:
            value = value[part]
        elif isinstance(value, list) and part.isdecimal() and int(part) < len(value):
            value = value[int(part)]
        else:
            raise BotError(
                "reply_path_missing",
                f"The bot replied, but its reply has no “{path}” field. Check the reply path.",
            )
    if not isinstance(value, str) or not value.strip():
        raise BotError("reply_not_text", f"The bot replied, but “{path}” is empty or is not text.")
    return clean(value).strip()


def ask(connection: BotConnection, question: str, settings: Settings) -> BotReply:
    """Ask one question, retrying failures that may be temporary."""
    attempt = 0
    while True:
        try:
            return _ask_once(connection, question, settings)
        except BotError as error:
            if not error.retry or attempt >= settings.bot_retries:
                raise
            time.sleep(0.5 * 2**attempt)
            attempt += 1


def _ask_once(connection: BotConnection, question: str, settings: Settings) -> BotReply:
    started = time.monotonic()
    deadline = started + settings.bot_timeout_seconds
    payload = fill_template(connection.request_template, question)
    url = connection.url
    key = connection.key

    with httpx.Client(trust_env=False, follow_redirects=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            # Every hop is checked again, so a redirect cannot lead to an internal address.
            target = resolve(url, settings.internal_host_set)
            headers = {"Host": target.parts.netloc, "Accept": "application/json"}
            if key:
                headers[connection.auth_header] = f"{connection.auth_prefix}{key}"
            status, location, body = _post(client, target, headers, payload, deadline)
            if status not in (301, 302, 303, 307, 308):
                reply = _read_reply(status, body, connection.reply_path)
                return BotReply(reply, round((time.monotonic() - started) * 1000))
            if status not in (307, 308) or not location:
                raise BotError(
                    "redirected",
                    "The bot address redirects somewhere else. Enter the final address instead.",
                )
            next_url = urljoin(url, location)
            if _origin(next_url) != _origin(url):
                key = None  # Never hand the customer's key to a different server.
            url = next_url
    raise BotError("redirected", "The bot address redirects too many times.")


def _origin(url: str) -> tuple[str, str]:
    parts = httpx.URL(url)
    return parts.scheme, parts.netloc.decode().lower()


def _post(
    client: httpx.Client,
    target: Target,
    headers: dict[str, str],
    payload: Any,
    deadline: float,
) -> tuple[int, str | None, bytes]:
    ip = f"[{target.ip}]" if ":" in target.ip else target.ip
    # Connect to the checked IP; TLS still verifies the certificate against the real host name.
    url = urlunsplit(
        (
            target.parts.scheme,
            f"{ip}:{target.port}",
            target.parts.path or "/",
            target.parts.query,
            "",
        )
    )
    timed_out = BotError("timeout", "The bot did not answer in time.", retry=True)
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise timed_out
    try:
        with client.stream(
            "POST",
            url,
            json=payload,
            headers=headers,
            timeout=remaining,
            extensions={"sni_hostname": target.host},
        ) as response:
            body = bytearray()
            for part in response.iter_bytes(65536):
                body += part
                if len(body) > MAX_REPLY_BYTES:
                    raise BotError("reply_too_large", "The bot’s reply is larger than 1 MB.")
                # httpx limits each read, so a slow drip needs this check on the total.
                if time.monotonic() > deadline:
                    raise timed_out
            return response.status_code, response.headers.get("location"), bytes(body)
    except httpx.TimeoutException as error:
        raise timed_out from error
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as error:
        raise BotError(
            "connection_failed",
            f"BotGuard could not connect to {target.host}. Check that the bot is online.",
            retry=True,
        ) from error


def _read_reply(status: int, body: bytes, reply_path: str) -> str:
    if status in (401, 403):
        raise BotError("key_rejected", f"The bot rejected the key (HTTP {status}). Check the key.")
    if status == 404:
        raise BotError("wrong_address", "Nothing answers at this address (HTTP 404).")
    if status == 429 or status >= 500:
        raise BotError("bot_failed", f"The bot returned an error (HTTP {status}).", retry=True)
    if status >= 400:
        raise BotError(
            "request_rejected",
            f"The bot rejected the request (HTTP {status}). Check the request format.",
        )
    try:
        parsed = json.loads(body)
    except (ValueError, RecursionError) as error:
        raise BotError("reply_not_json", "The bot’s reply is not JSON.") from error
    return read_path(parsed, reply_path)
