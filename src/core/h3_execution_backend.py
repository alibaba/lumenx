"""LumenX-side H3 execution backends and Gateway receipt handling.

G1 keeps product-owned execution receipts in LumenX while allowing the execution
mechanism to be selected behind one Core protocol. The remote implementation
speaks only the versioned Gateway contract. It never accepts provider lifecycle
parameters or persists secrets.
"""

from __future__ import annotations

import hashlib
import re
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, ContextManager, Protocol, runtime_checkable
from urllib.parse import urlparse

import requests

from .h3_gateway_contract import (
    H3CancelResponse,
    H3CreateRequest,
    H3ErrorCode,
    H3GatewayError,
    error_from_code,
    H3ModelsResponse,
    H3TaskResponse,
    TASK_ID_PATTERN,
    request_fingerprint,
    validate_idempotency_key,
    validate_tenant_scope,
)
from ..utils.json_storage import DirectoryWriterLock, atomic_write_json, read_json
from ..utils.media_versions import store_media_stream


RECEIPT_SCHEMA_VERSION = 1
_RECEIPT_NAME = "h3-gateway-receipts.json"
_HASH = re.compile(r"^[0-9a-f]{64}$")


class H3ExecutionBackend(Protocol):
    """Neutral Core seam shared by local and remote H3 execution paths."""

    def models(self) -> H3ModelsResponse: ...

    def submit(
        self,
        request: H3CreateRequest,
        *,
        tenant_scope: str,
        idempotency_key: str,
        reference_bytes: bytes,
    ) -> H3TaskResponse: ...

    def get(self, task_id: str, *, tenant_scope: str) -> H3TaskResponse: ...

    def cancel(self, task_id: str, *, tenant_scope: str) -> H3CancelResponse: ...

    def fetch_output(
        self,
        task_id: str,
        *,
        tenant_scope: str,
        output_ref: str,
    ) -> tuple[str, str, int]: ...


@dataclass(frozen=True)
class H3GatewayReceipt:
    """Secret-free LumenX receipt for one Gateway attempt."""

    attempt_id: str
    request_id: str
    tenant_scope: str
    idempotency_key: str
    request_fingerprint: str
    gateway_task_id: str | None
    phase: str
    output_ref: str | None = None
    prepared_artifact: dict[str, Any] | None = None
    artifact: dict[str, Any] | None = None
    last_response: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": RECEIPT_SCHEMA_VERSION,
            "attempt_id": self.attempt_id,
            "request_id": self.request_id,
            "tenant_scope": self.tenant_scope,
            "idempotency_key": self.idempotency_key,
            "request_fingerprint": self.request_fingerprint,
            "gateway_task_id": self.gateway_task_id,
            "phase": self.phase,
            "output_ref": self.output_ref,
            "prepared_artifact": self.prepared_artifact,
            "artifact": self.artifact,
            "last_response": self.last_response,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "H3GatewayReceipt":
        if not isinstance(raw, dict) or raw.get("schema_version") != RECEIPT_SCHEMA_VERSION:
            raise ValueError("invalid H3 Gateway receipt schema")
        if raw.get("phase") not in {"accepted", "submission_unknown", "submitted", "observed", "output_prepared", "completed", "cancelled"}:
            raise ValueError("invalid H3 Gateway receipt phase")
        if not isinstance(raw.get("request_fingerprint"), str) or not _HASH.fullmatch(raw["request_fingerprint"]):
            raise ValueError("invalid H3 Gateway request fingerprint")
        for key in ("attempt_id", "request_id", "tenant_scope", "idempotency_key"):
            if not isinstance(raw.get(key), str) or not raw[key]:
                raise ValueError(f"invalid H3 Gateway receipt {key}")
        task_id = raw.get("gateway_task_id")
        if task_id is not None and (not isinstance(task_id, str) or not TASK_ID_PATTERN.fullmatch(task_id)):
            raise ValueError("invalid Gateway task identity")
        return cls(
            attempt_id=raw["attempt_id"], request_id=raw["request_id"],
            tenant_scope=raw["tenant_scope"], idempotency_key=raw["idempotency_key"],
            request_fingerprint=raw["request_fingerprint"], gateway_task_id=task_id,
            phase=raw["phase"], output_ref=raw.get("output_ref"),
            prepared_artifact=raw.get("prepared_artifact"), artifact=raw.get("artifact"),
            last_response=raw.get("last_response"),
        )


class H3GatewayReceiptStore:
    """Single-file durable receipt store guarded by the product writer lease."""

    def __init__(self, data_dir: str | Path, *, writer_lock: DirectoryWriterLock | None = None):
        self.data_dir = Path(data_dir).resolve()
        self.writer_lock = writer_lock or DirectoryWriterLock(self.data_dir)
        self._path = self.data_dir / _RECEIPT_NAME

    def _read(self) -> dict[str, H3GatewayReceipt]:
        raw = read_json(self._path, dict)
        if not isinstance(raw, dict):
            raise ValueError("invalid H3 Gateway receipt store")
        return {key: H3GatewayReceipt.from_dict(value) for key, value in raw.items()}

    def _write(self, records: dict[str, H3GatewayReceipt]) -> None:
        atomic_write_json(self._path, {key: value.to_dict() for key, value in records.items()})

    @contextmanager
    def _locked(self):
        self.writer_lock.acquire()
        try:
            yield
        finally:
            self.writer_lock.close()

    def get(self, attempt_id: str) -> H3GatewayReceipt | None:
        with self._locked():
            return self._read().get(attempt_id)

    def put(self, receipt: H3GatewayReceipt) -> H3GatewayReceipt:
        with self._locked():
            records = self._read()
            existing = records.get(receipt.attempt_id)
            if existing is not None and existing.request_fingerprint != receipt.request_fingerprint:
                raise ValueError("attempt is already bound to a different request")
            records[receipt.attempt_id] = receipt
            self._write(records)
        return receipt


@runtime_checkable
class GatewayClient(Protocol):
    def models(self) -> H3ModelsResponse: ...
    def create(self, request: H3CreateRequest, *, tenant_scope: str, idempotency_key: str, reference_bytes: bytes | None = None) -> H3TaskResponse: ...
    def get(self, task_id: str, *, tenant_scope: str) -> H3TaskResponse: ...
    def cancel(self, task_id: str, *, tenant_scope: str) -> H3CancelResponse: ...
    def download_output(self, task_id: str, *, tenant_scope: str) -> bytes: ...


class H3GatewayHttpClient:
    """Small authenticated HTTP transport for the Gateway v1 contract.

    The bearer token remains process memory only. Response bodies are validated
    into contract models before they cross the adapter boundary.
    """

    def __init__(self, base_url: str, token: str, *, timeout: float = 30.0, session: requests.Session | None = None):
        parsed = urlparse(base_url)
        if (parsed.scheme != "https" or not parsed.hostname or "@" in parsed.netloc or parsed.path not in {"", "/"}
                or parsed.query or parsed.fragment or parsed.params):
            raise ValueError("Gateway base URL must be an HTTPS origin without credentials or query parameters")
        if not isinstance(token, str) or not token.strip():
            raise ValueError("Gateway token is required")
        if type(timeout) not in {int, float} or timeout <= 0:
            raise ValueError("Gateway timeout must be positive")
        self.base_url = base_url.rstrip("/")
        self._token = token.strip()
        self.timeout = timeout
        self._session = session or requests.Session()

    def _request(self, method: str, path: str, **kwargs):
        headers = dict(kwargs.pop("headers", {}))
        headers["Authorization"] = f"Bearer {self._token}"
        headers.setdefault("Accept", "application/json")
        try:
            response = self._session.request(method, f"{self.base_url}{path}", headers=headers, timeout=self.timeout, allow_redirects=False, **kwargs)
        except requests.RequestException as exc:
            raise error_from_code(H3ErrorCode.PROVIDER_UNAVAILABLE, "Gateway is unavailable") from exc
        if not 200 <= response.status_code < 300:
            code = None
            try:
                payload = response.json()
                error = payload.get("error") if isinstance(payload, dict) else None
                code = error.get("code") if isinstance(error, dict) else None
            except (ValueError, TypeError):
                pass
            finally:
                response.close()
            try:
                raise error_from_code(code or H3ErrorCode.PROVIDER_UNAVAILABLE, "Gateway request failed")
            except KeyError:
                raise error_from_code(H3ErrorCode.PROVIDER_UNAVAILABLE, "Gateway request failed")
        return response

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/v1/health").json()

    def models(self) -> H3ModelsResponse:
        return H3ModelsResponse.model_validate_json(self._request("GET", "/v1/models").content)

    def create(self, request: H3CreateRequest, *, tenant_scope: str, idempotency_key: str, reference_bytes: bytes | None = None) -> H3TaskResponse:
        tenant_scope = validate_tenant_scope(tenant_scope)
        idempotency_key = validate_idempotency_key(idempotency_key)
        if reference_bytes is None or len(reference_bytes) != request.reference_image.size_bytes:
            raise ValueError("reference bytes are required for Gateway multipart submission")
        fields = request.model_dump(mode="json")
        media = fields.pop("reference_image")
        fields.update({key: str(value).lower() if isinstance(value, bool) else str(value) for key, value in fields.items()})
        response = self._request(
            "POST", "/v1/video/generations",
            headers={"Idempotency-Key": idempotency_key, "X-Tenant-Scope": tenant_scope},
            data=fields,
            files={"reference_image": (media["media_id"], reference_bytes, media["mime_type"])},
        )
        return H3TaskResponse.model_validate_json(response.content)

    def _task_path(self, task_id: str) -> str:
        if not isinstance(task_id, str) or not TASK_ID_PATTERN.fullmatch(task_id):
            raise ValueError("invalid Gateway task id")
        return f"/v1/video/generations/{task_id}"

    def get(self, task_id: str, *, tenant_scope: str) -> H3TaskResponse:
        tenant_scope = validate_tenant_scope(tenant_scope)
        return H3TaskResponse.model_validate_json(self._request("GET", self._task_path(task_id), headers={"X-Tenant-Scope": tenant_scope}).content)

    def cancel(self, task_id: str, *, tenant_scope: str) -> H3CancelResponse:
        tenant_scope = validate_tenant_scope(tenant_scope)
        return H3CancelResponse.model_validate_json(self._request("POST", f"{self._task_path(task_id)}/cancel", headers={"X-Tenant-Scope": tenant_scope}).content)

    def download_output(self, task_id: str, *, tenant_scope: str) -> bytes:
        headers = {"Accept": "video/mp4", "X-Tenant-Scope": validate_tenant_scope(tenant_scope)}
        with self._request("GET", f"{self._task_path(task_id)}/output", headers=headers, stream=True) as response:
            if response.headers.get("Content-Type", "").split(";")[0].strip().lower() != "video/mp4":
                raise error_from_code(H3ErrorCode.OUTPUT_VALIDATION_FAILED)
            data = bytearray()
            try:
                for chunk in response.iter_content(64 * 1024):
                    if len(data) + len(chunk) > 256 * 1024 * 1024:
                        raise error_from_code(H3ErrorCode.OUTPUT_VALIDATION_FAILED)
                    data.extend(chunk)
            except requests.RequestException:
                raise error_from_code(H3ErrorCode.OUTPUT_FETCH_FAILED) from None
            return bytes(data)


class RemoteH3GatewayBackend:
    """LumenX adapter for the versioned Gateway contract."""

    def __init__(
        self,
        client: GatewayClient,
        *,
        receipt_store: H3GatewayReceiptStore,
        output_root: str | Path,
        writer_lock: DirectoryWriterLock,
        storage_guard: Callable[[], ContextManager[None]] | None = None,
        max_output_bytes: int = 256 * 1024 * 1024,
    ) -> None:
        if not isinstance(client, GatewayClient):
            raise TypeError("client must implement GatewayClient")
        self.client = client
        self.receipts = receipt_store
        self.output_root = Path(output_root).resolve()
        self.writer_lock = writer_lock
        self.storage_guard = storage_guard or (lambda: nullcontext())
        self.max_output_bytes = max_output_bytes

    def models(self) -> H3ModelsResponse:
        return self.client.models()

    def submit(self, request: H3CreateRequest, *, tenant_scope: str, idempotency_key: str, reference_bytes: bytes) -> H3TaskResponse:
        tenant_scope = validate_tenant_scope(tenant_scope)
        if not isinstance(reference_bytes, bytes) or hashlib.sha256(reference_bytes).hexdigest() != request.reference_image.sha256:
            raise ValueError("reference bytes do not match the admitted media identity")
        if len(reference_bytes) != request.reference_image.size_bytes:
            raise ValueError("reference bytes do not match the admitted media size")
        fingerprint = request_fingerprint(request)
        existing = self.receipts.get(request.lumenx_attempt_id)
        if existing is not None:
            if existing.request_fingerprint != fingerprint or existing.idempotency_key != idempotency_key:
                raise ValueError("attempt receipt conflicts with the submitted request")
            if existing.gateway_task_id:
                return self.get(existing.gateway_task_id, tenant_scope=tenant_scope)
            raise error_from_code(
                H3ErrorCode.PROVIDER_SUBMIT_UNKNOWN,
                "Gateway submission outcome is unknown and must be reconciled without resubmission",
            )
        receipt = H3GatewayReceipt(
            attempt_id=request.lumenx_attempt_id, request_id=request.lumenx_request_id,
            tenant_scope=tenant_scope, idempotency_key=idempotency_key,
            request_fingerprint=fingerprint, gateway_task_id=None, phase="accepted",
        )
        # This write is the durable admission boundary. A retry keeps the same key.
        self.receipts.put(receipt)
        try:
            response = self.client.create(
                request, tenant_scope=tenant_scope, idempotency_key=idempotency_key,
                reference_bytes=reference_bytes,
            )
        except H3GatewayError:
            self.receipts.put(H3GatewayReceipt(**{**receipt.__dict__, "phase": "submission_unknown"}))
            raise
        self.receipts.put(H3GatewayReceipt(
            **{**receipt.__dict__, "gateway_task_id": response.task_id, "phase": "submitted", "last_response": response.model_dump(mode="json")}
        ))
        return response

    def get(self, task_id: str, *, tenant_scope: str) -> H3TaskResponse:
        response = self.client.get(task_id, tenant_scope=tenant_scope)
        receipt = self._receipt_for_task(task_id)
        if receipt:
            self.receipts.put(H3GatewayReceipt(**{**receipt.__dict__, "phase": "observed", "last_response": response.model_dump(mode="json")}))
        return response

    def cancel(self, task_id: str, *, tenant_scope: str) -> H3CancelResponse:
        response = self.client.cancel(task_id, tenant_scope=tenant_scope)
        receipt = self._receipt_for_task(task_id)
        if receipt:
            self.receipts.put(H3GatewayReceipt(**{**receipt.__dict__, "phase": "cancelled", "last_response": response.model_dump(mode="json")}))
        return response

    def fetch_output(self, task_id: str, *, tenant_scope: str, output_ref: str) -> tuple[str, str, int]:
        response = self.get(task_id, tenant_scope=tenant_scope)
        if response.output is None or response.generation_status.value != "succeeded":
            raise ValueError("Gateway output is not persisted")
        payload = self.client.download_output(task_id, tenant_scope=tenant_scope)
        output = response.output
        if len(payload) != output.size_bytes or hashlib.sha256(payload).hexdigest() != output.sha256:
            raise ValueError("Gateway output proof does not match downloaded bytes")
        receipt = self._receipt_for_task(task_id)
        if receipt is None:
            raise ValueError("Gateway task has no LumenX receipt")
        prepared = {"task_id": task_id, "output_ref": output_ref, "sha256": output.sha256, "size_bytes": output.size_bytes}
        self.receipts.put(H3GatewayReceipt(**{**receipt.__dict__, "phase": "output_prepared", "output_ref": output_ref, "prepared_artifact": prepared}))
        self.writer_lock.acquire()
        try:
            relative, digest, size = store_media_stream(
                [payload], output_ref=output_ref, output_root=self.output_root,
                writer_lock=self.writer_lock, storage_guard=self.storage_guard,
                max_bytes=self.max_output_bytes, publish_policy="no_overwrite",
            )
        finally:
            self.writer_lock.close()
        artifact = {"task_id": task_id, "output_ref": relative, "sha256": digest, "size_bytes": size}
        self.receipts.put(H3GatewayReceipt(**{**receipt.__dict__, "phase": "completed", "output_ref": relative, "prepared_artifact": prepared, "artifact": artifact, "last_response": response.model_dump(mode="json")}))
        return relative, digest, size

    def _receipt_for_task(self, task_id: str) -> H3GatewayReceipt | None:
        with self.receipts._locked():
            for receipt in self.receipts._read().values():
                if receipt.gateway_task_id == task_id:
                    return receipt
        return None


class LocalXiangongyunH3Backend:
    """Thin compatibility wrapper for the existing local Xiangongyun scheduler.

    The wrapped object owns its current queue semantics. G1 only gives it the
    same Core-shaped seam, so routing can be introduced without rewriting the
    production scheduler.
    """

    def __init__(self, delegate: H3ExecutionBackend):
        self.delegate = delegate

    def models(self) -> H3ModelsResponse:
        return self.delegate.models()

    def submit(self, request: H3CreateRequest, *, tenant_scope: str, idempotency_key: str, reference_bytes: bytes) -> H3TaskResponse:
        return self.delegate.submit(request, tenant_scope=tenant_scope, idempotency_key=idempotency_key, reference_bytes=reference_bytes)

    def get(self, task_id: str, *, tenant_scope: str) -> H3TaskResponse:
        return self.delegate.get(task_id, tenant_scope=tenant_scope)

    def cancel(self, task_id: str, *, tenant_scope: str) -> H3CancelResponse:
        return self.delegate.cancel(task_id, tenant_scope=tenant_scope)

    def fetch_output(self, task_id: str, *, tenant_scope: str, output_ref: str) -> tuple[str, str, int]:
        return self.delegate.fetch_output(task_id, tenant_scope=tenant_scope, output_ref=output_ref)


__all__ = [
    "GatewayClient", "H3ExecutionBackend", "H3GatewayHttpClient", "H3GatewayReceipt",
    "H3GatewayReceiptStore", "LocalXiangongyunH3Backend", "RemoteH3GatewayBackend",
]
