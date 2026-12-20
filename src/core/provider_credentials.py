"""Request-scoped provider credential binding.

Secrets are intentionally held only in ContextVars for the duration of a
request. They are never serialized into a project, receipt, or frontend payload.
BYOK requests may bind one credential per provider so mixed-provider workflows
(for example MiniMax text/image plus MuleRouter images) do not require a manual
switch before every call.
"""

from contextvars import ContextVar
from typing import Any, Iterable, Mapping

_credentials: ContextVar[dict[str, dict[str, Any]] | None] = ContextVar("lumenx_provider_credentials", default=None)


def bind_provider_credentials(credentials: Iterable[dict[str, Any]] | Mapping[str, dict[str, Any]] | None):
    """Bind one or more resolved credentials, indexed by provider name."""
    mapping: dict[str, dict[str, Any]] = {}
    if isinstance(credentials, Mapping):
        source = credentials.values() if all(isinstance(value, Mapping) for value in credentials.values()) else [credentials]
    else:
        source = credentials or []
    for credential in source:
        if not isinstance(credential, Mapping):
            continue
        provider = credential.get("provider")
        if isinstance(provider, str) and provider and provider not in mapping:
            mapping[provider] = dict(credential)
    return _credentials.set(mapping or None)


def bind_provider_credential(credential: dict[str, Any] | None):
    """Backward-compatible single-credential binding."""
    return bind_provider_credentials([credential] if credential else [])


def reset_provider_credential(token) -> None:
    _credentials.reset(token)


def current_provider_credential_bindings() -> list[dict[str, Any]]:
    """Return all request-scoped credential bindings for diagnostics."""
    return list((_credentials.get() or {}).values())


def current_provider_credential_binding() -> dict[str, Any] | None:
    """Return the raw request-scoped credential binding, if any.

    Retained for single-credential callers; prefer current_provider_credential.
    """
    values = current_provider_credential_bindings()
    return values[0] if len(values) == 1 else None


def current_provider_credential(provider: str) -> dict[str, Any] | None:
    return (_credentials.get() or {}).get(provider)
