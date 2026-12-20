"""Platform-only configuration with safe defaults."""

from dataclasses import dataclass
import os
from pathlib import Path
from urllib.parse import urlsplit
if os.environ.get("LUMENX_TEST_ISOLATED") != "1":
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:
        pass


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class PlatformConfig:
    enabled: bool = False
    database_url: str = "sqlite:///output/platform.db"
    session_ttl_seconds: int = 86_400
    password_min_length: int = 12
    credentials_key: str | None = None
    skill_queue_backend: str = "sqlite"
    skill_redis_url: str | None = None
    skill_postgres_url: str | None = None
    registration_invite_required: bool = False
    media_billing_providers: frozenset[str] = frozenset({"mulerouter", "minimax"})
    alipay_app_id: str | None = None
    alipay_private_key: str | None = None
    alipay_public_key: str | None = None
    alipay_notify_url: str | None = None
    alipay_return_url: str | None = None
    alipay_gateway: str = "https://openapi.alipay.com/gateway.do"

    def __post_init__(self) -> None:
        required = (self.alipay_app_id, self.alipay_private_key, self.alipay_public_key, self.alipay_notify_url)
        if any(required) and not all(required):
            raise ValueError("incomplete Alipay configuration")
        for name, value in (
            ("LUMENX_ALIPAY_GATEWAY", self.alipay_gateway),
            ("LUMENX_ALIPAY_NOTIFY_URL", self.alipay_notify_url),
            ("LUMENX_ALIPAY_RETURN_URL", self.alipay_return_url),
        ):
            if not value:
                continue
            parts = urlsplit(value)
            if parts.scheme != "https" or not parts.hostname or parts.username is not None or any(ch.isspace() for ch in value):
                raise ValueError(f"{name} must be an HTTPS URL")

    @property
    def alipay_enabled(self) -> bool:
        return all((self.alipay_app_id, self.alipay_private_key, self.alipay_public_key, self.alipay_notify_url))

    @classmethod
    def from_env(cls) -> "PlatformConfig":
        ttl = int(os.getenv("LUMENX_PLATFORM_SESSION_TTL_SECONDS", "86400"))
        password_min_length = int(os.getenv("LUMENX_PLATFORM_PASSWORD_MIN_LENGTH", "12"))
        if not 900 <= ttl <= 2_592_000:
            raise ValueError("LUMENX_PLATFORM_SESSION_TTL_SECONDS must be between 900 and 2592000")
        if password_min_length < 12:
            raise ValueError("LUMENX_PLATFORM_PASSWORD_MIN_LENGTH must be at least 12")
        return cls(
            enabled=_bool_env("LUMENX_PLATFORM_ENABLED"),
            database_url=os.getenv("LUMENX_PLATFORM_DB_URL", cls.database_url),
            session_ttl_seconds=ttl,
            password_min_length=password_min_length,
            credentials_key=os.getenv("LUMENX_PLATFORM_CREDENTIALS_KEY"),
            skill_queue_backend=os.getenv("LUMENX_SKILL_QUEUE_BACKEND", "sqlite"),
            skill_redis_url=os.getenv("LUMENX_SKILL_REDIS_URL") or None,
            skill_postgres_url=os.getenv("LUMENX_SKILL_POSTGRES_URL") or None,
            registration_invite_required=_bool_env("LUMENX_PLATFORM_REGISTRATION_INVITE_REQUIRED", True),
            media_billing_providers=cls._media_billing_providers(),
            alipay_app_id=os.getenv("LUMENX_ALIPAY_APP_ID") or None,
            alipay_private_key=os.getenv("LUMENX_ALIPAY_PRIVATE_KEY") or None,
            alipay_public_key=os.getenv("LUMENX_ALIPAY_PUBLIC_KEY") or None,
            alipay_notify_url=os.getenv("LUMENX_ALIPAY_NOTIFY_URL") or None,
            alipay_return_url=os.getenv("LUMENX_ALIPAY_RETURN_URL") or None,
            alipay_gateway=os.getenv("LUMENX_ALIPAY_GATEWAY") or cls.alipay_gateway,
        )

    @staticmethod
    def _media_billing_providers() -> frozenset[str]:
        raw = os.getenv("LUMENX_PLATFORM_MEDIA_BILLING_PROVIDERS", "mulerouter,minimax")
        providers = frozenset(part.strip().lower() for part in raw.split(",") if part.strip())
        if not providers <= {"dashscope", "mulerouter", "minimax"}:
            raise ValueError("LUMENX_PLATFORM_MEDIA_BILLING_PROVIDERS supports only dashscope, mulerouter and minimax")
        return providers

    def sqlite_path(self) -> Path:
        if not self.database_url.startswith("sqlite:///"):
            raise ValueError("the first platform implementation only accepts sqlite:/// URLs")
        return Path(self.database_url.removeprefix("sqlite:///"))

