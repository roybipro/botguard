"""Settings, read from BOTGUARD_* environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BOTGUARD_", extra="ignore")

    database_url: str = "postgresql+psycopg://botguard:botguard@localhost:55432/botguard"
    redis_url: str = "redis://localhost:56379/0"

    # Encrypts bot keys. Set the key itself, or a file that is created on first use.
    secret_key: SecretStr | None = None
    secret_key_file: Path = Path(".data/secret.key")

    # Hosts the API answers to, and browser origins allowed to call it directly.
    allowed_hosts: str = "localhost,127.0.0.1,api,testserver"
    allowed_origins: str = ""

    # Where people open the web app. Used for links in emails. An https address also makes the
    # sign-in cookie https-only.
    public_url: str = "http://localhost:3000"
    # The first account can always be created. Set to false to refuse any others.
    allow_sign_up: bool = True

    # Email for alerts. No host means no email. compose.yaml uses a test inbox called mailpit.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_security: Literal["starttls", "tls", "none"] = "starttls"
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    email_from: str = "BotGuard <alerts@botguard.invalid>"

    # Exact host:port pairs exempt from the private-address block. Only for the sample bot.
    allowed_internal_hosts: str = ""
    sample_bot_url: str = "http://127.0.0.1:9000/chat"

    llm_provider: Literal["offline", "anthropic"] = "offline"
    llm_model: str = "claude-opus-5-6"
    # US dollars per million tokens, used to record the cost of each check.
    llm_input_price: float = 4.0
    llm_output_price: float = 20.0

    embedder: Literal["fastembed", "hash"] = "fastembed"
    embedding_model: str = "BAAI/bge-small-en-v1.5"

    max_upload_bytes: int = 10 * 1024 * 1024
    bot_timeout_seconds: float = 30.0
    bot_retries: int = 2
    run_concurrency: int = 8

    @model_validator(mode="after")
    def password_stays_private(self) -> Self:
        if self.smtp_password.get_secret_value() and self.smtp_security == "none":
            raise ValueError(
                "Set BOTGUARD_SMTP_SECURITY to starttls or tls, so the email password is encrypted."
            )
        return self

    @property
    def email(self) -> Literal["off", "test", "on"]:
        if not self.smtp_host:
            return "off"
        return "test" if self.smtp_host == "mailpit" else "on"

    @property
    def internal_host_set(self) -> frozenset[str]:
        return frozenset(split_list(self.allowed_internal_hosts))


def split_list(value: str) -> list[str]:
    return [item.strip().lower() for item in value.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
