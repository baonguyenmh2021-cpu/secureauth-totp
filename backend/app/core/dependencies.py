"""HTTP auth dependencies. Server-side wiring only; no default security adapter."""
from dataclasses import dataclass
from ipaddress import ip_address
from os import environ
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.modules.auth.service import AuthSecurityPort, RequestContext

DbSession = Annotated[Session, Depends(get_db)]


@dataclass(frozen=True, slots=True)
class AuthHttpPolicy:
    origins: frozenset[str]
    secure: bool

    @property
    def cookie_name(self) -> str:
        return "__Host-secureauth_session" if self.secure else "secureauth_session"


def get_auth_policy() -> AuthHttpPolicy:
    """Only explicit local development permits HTTP cookies. Origins are exact."""
    development = settings.APP_ENV == "development"
    configured = environ.get("AUTH_ALLOWED_ORIGINS")
    defaults = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:8000,http://127.0.0.1:8000"
    )
    origins = frozenset(x.strip() for x in (configured if configured is not None
                        else defaults if development else "").split(",") if x.strip())
    for origin in origins:
        parsed = urlsplit(origin)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username or parsed.password or parsed.path or parsed.query
            or parsed.fragment or "*" in origin):
            raise ValueError("Invalid AUTH_ALLOWED_ORIGINS")
        if development and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Development cookies require loopback origins")
        if not development and parsed.scheme != "https":
            raise ValueError("HTTPS origin is required outside development")
    return AuthHttpPolicy(origins, secure=not development)


def get_auth_security(request: Request) -> AuthSecurityPort | None:
    # Set by trusted application startup only after the TV5 adapter is accepted.
    # Never read the adapter from headers, JSON or query parameters.
    return getattr(request.app.state, "auth_security", None)


def current_token(request: Request) -> str | None:
    return request.cookies.get(request.state.auth_policy.cookie_name)


def request_context(request: Request) -> RequestContext:
    if request.client is None:
        raise ValueError("Missing peer address")
    # Do not parse X-Forwarded-For / X-Real-IP ourselves. ASGI peer must be trusted.
    address = str(ip_address(request.client.host))
    return RequestContext(UUID(request.state.auth_request_id), address)
