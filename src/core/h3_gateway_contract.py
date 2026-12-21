"""Versioned contract primitives for the Xiangongyun H3 Gateway.

G0 deliberately contains no network or provider operations.  The models in this
module freeze the boundary between LumenX product-owned state and a future
remote H3 execution backend.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal, Mapping

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


CONTRACT_VERSION = "1"
TASK_ID_PATTERN = re.compile(r"^xgy_task_[a-z0-9][a-z0-9_-]{5,127}$")
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class H3GenerationStatus(StrEnum):
    QUEUED = "queued"
    PREPARING = "preparing"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    UNCERTAIN = "uncertain"


class H3ReleaseStatus(StrEnum):
    PENDING = "pending"
    ALLOCATING = "allocating"
    ACTIVE = "active"
    RELEASING = "releasing"
    RELEASED = "released"
    UNCONFIRMED = "unconfirmed"
    FAILED = "failed"


class H3Phase(StrEnum):
    ADMISSION = "admission"
    INSTANCE_BOOT = "instance_boot"
    INSTANCE_READY = "instance_ready"
    INPUT_UPLOAD = "input_upload"
    COMFYUI_SUBMIT = "comfyui_submit"
    INFERENCE = "inference"
    OUTPUT_FETCH = "output_fetch"
    OUTPUT_PERSISTED = "output_persisted"
    RELEASE_REQUESTED = "release_requested"
    RELEASE_CONFIRMING = "release_confirming"


class H3CostStatus(StrEnum):
    KNOWN = "known"
    ESTIMATED = "estimated"
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"


class H3ErrorCode(StrEnum):
    INVALID_REQUEST = "invalid_request"
    UNSUPPORTED_CONTRACT = "unsupported_contract"
    IDEMPOTENCY_CONFLICT = "idempotency_conflict"
    TASK_NOT_FOUND = "task_not_found"
    TASK_STATE_CONFLICT = "task_state_conflict"
    INVALID_MODEL = "invalid_model"
    INVALID_MODE = "invalid_mode"
    INVALID_MEDIA = "invalid_media"
    INPUT_TOO_LARGE = "input_too_large"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    INSTANCE_UNAVAILABLE = "instance_unavailable"
    COMFYUI_NOT_READY = "comfyui_not_ready"
    PROVIDER_SUBMIT_UNKNOWN = "provider_submit_unknown"
    PROVIDER_QUERY_UNAVAILABLE = "provider_query_unavailable"
    OUTPUT_FETCH_FAILED = "output_fetch_failed"
    OUTPUT_VALIDATION_FAILED = "output_validation_failed"
    OUTPUT_EXPIRED = "output_expired"
    RELEASE_UNCONFIRMED = "release_unconfirmed"
    RELEASE_FAILED = "release_failed"
    CANCELLED = "cancelled"


class H3GatewayError(ValueError):
    """A safe, structured error exposed by the Gateway contract."""

    def __init__(self, code: H3ErrorCode | str, message: str, *, retryable: bool = False, status: int = 400):
        self.code = str(code)
        self.message = message
        self.retryable = bool(retryable)
        self.status = status
        super().__init__(message)

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
        }


class H3StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class H3InputMedia(H3StrictModel):
    """A frozen reference-media identity. The bytes travel in multipart data."""

    media_id: str = Field(min_length=1, max_length=256)
    mime_type: Literal["image/png", "image/jpeg", "image/webp"]
    size_bytes: int = Field(gt=0, le=20 * 1024 * 1024)
    sha256: str = Field(pattern=SHA256_PATTERN)


class H3CreateRequest(H3StrictModel):
    contract_version: Literal["1"] = CONTRACT_VERSION
    model: Literal["xiangongyun-h3-r2v"]
    mode: Literal["reference-to-video"]
    prompt: str = Field(min_length=1, max_length=20_000)
    reference_image: H3InputMedia
    duration_sec: Literal[5, 15]
    resolution: Literal["768p"]
    aspect_ratio: Literal["16:9"] = "16:9"
    generate_audio: bool = True
    lumenx_request_id: str = Field(min_length=1, max_length=128)
    lumenx_attempt_id: str = Field(min_length=1, max_length=128)

    @field_validator("lumenx_request_id", "lumenx_attempt_id")
    @classmethod
    def _validate_identity(cls, value: str) -> str:
        if not REQUEST_ID_PATTERN.fullmatch(value):
            raise ValueError("identity must use the approved identifier format")
        return value

    @field_validator("prompt")
    @classmethod
    def _reject_control_characters(cls, value: str) -> str:
        if any(ord(char) < 0x20 and char not in "\n\r\t" for char in value):
            raise ValueError("prompt contains an unsupported control character")
        return value

    def fingerprint_payload(self) -> dict[str, Any]:
        """Return the complete request identity used for idempotency checks."""
        return self.model_dump(mode="json")


class H3Progress(H3StrictModel):
    kind: Literal["completed_items", "elapsed"]
    completed: int | None = Field(default=None, ge=0)
    total: int | None = Field(default=None, ge=0)
    elapsed_sec: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _validate_shape(self) -> "H3Progress":
        if self.kind == "completed_items":
            if self.completed is None or self.total is None or self.completed > self.total:
                raise ValueError("completed_items progress requires a valid completed/total pair")
            if self.elapsed_sec is not None:
                raise ValueError("completed_items progress cannot include elapsed_sec")
        elif self.elapsed_sec is None or self.completed is not None or self.total is not None:
            raise ValueError("elapsed progress requires only elapsed_sec")
        return self


class H3Cost(H3StrictModel):
    status: H3CostStatus
    currency: Literal["CNY"]
    amount: float | None = Field(default=None, ge=0)
    source: Literal["quote", "provider_balance_delta", "estimate", "provider_instance_time", "unknown"]

    @model_validator(mode="after")
    def _validate_amount(self) -> "H3Cost":
        if self.status is H3CostStatus.KNOWN and self.amount is None:
            raise ValueError("known cost requires amount")
        if self.status in {H3CostStatus.UNKNOWN, H3CostStatus.NOT_APPLICABLE} and self.amount is not None:
            raise ValueError("unknown or not_applicable cost must have a null amount")
        if self.status is H3CostStatus.NOT_APPLICABLE and self.source != "unknown":
            raise ValueError("not_applicable cost must use unknown source")
        return self


class H3Output(H3StrictModel):
    output_id: str = Field(min_length=1, max_length=256)
    mime_type: Literal["video/mp4"]
    sha256: str = Field(pattern=SHA256_PATTERN)
    size_bytes: int = Field(gt=0, le=256 * 1024 * 1024)
    width: int = Field(gt=0, le=8192)
    height: int = Field(gt=0, le=8192)
    duration_sec: float = Field(gt=0, le=300)
    has_audio: bool
    expires_at: str | None = None


class H3Error(H3StrictModel):
    code: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=512)
    retryable: bool = False


class H3TaskResponse(H3StrictModel):
    contract_version: Literal["1"] = CONTRACT_VERSION
    task_id: str = Field(pattern=TASK_ID_PATTERN)
    generation_status: H3GenerationStatus
    phase: H3Phase
    release_status: H3ReleaseStatus
    progress: H3Progress | None = None
    output: H3Output | None = None
    cost: H3Cost
    error: H3Error | None = None
    lumenx_request_id: str = Field(min_length=1, max_length=128)
    lumenx_attempt_id: str = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def _validate_state(self) -> "H3TaskResponse":
        if self.generation_status is H3GenerationStatus.SUCCEEDED and self.output is None:
            raise ValueError("succeeded task requires persisted output")
        if self.generation_status is not H3GenerationStatus.SUCCEEDED and self.output is not None:
            raise ValueError("only succeeded task may expose output")
        if self.generation_status in {H3GenerationStatus.FAILED, H3GenerationStatus.CANCELLED, H3GenerationStatus.UNCERTAIN} and self.error is None:
            raise ValueError("terminal non-success task requires a structured error")
        if self.release_status is H3ReleaseStatus.RELEASED and self.phase not in {
            H3Phase.RELEASE_CONFIRMING,
            H3Phase.RELEASE_REQUESTED,
            H3Phase.OUTPUT_PERSISTED,
        }:
            raise ValueError("released task must have reached release or output persistence")
        return self


class H3CancelResponse(H3StrictModel):
    contract_version: Literal["1"] = CONTRACT_VERSION
    task_id: str = Field(pattern=TASK_ID_PATTERN)
    cancel_status: Literal["cancel_requested", "already_terminal"]
    generation_status: H3GenerationStatus
    release_status: H3ReleaseStatus


class H3ModelCapabilities(H3StrictModel):
    id: Literal["xiangongyun-h3-r2v"]
    release_stage: Literal["verified", "preview", "disabled"]
    supported_modes: tuple[Literal["reference-to-video"], ...]
    durations: tuple[Literal[5, 15], ...]
    resolutions: tuple[Literal["768p"], ...]
    dimensions: dict[Literal["768p"], dict[Literal["width", "height"], int]]
    max_input_images: Literal[1]
    audio_status: Literal["verified", "unverified", "unsupported"]


class H3ModelsResponse(H3StrictModel):
    contract_version: Literal["1"] = CONTRACT_VERSION
    models: tuple[H3ModelCapabilities, ...]


@dataclass(frozen=True)
class H3GatewayErrorDefinition:
    code: H3ErrorCode
    status: int
    retryable: bool


ERROR_DEFINITIONS: tuple[H3GatewayErrorDefinition, ...] = (
    H3GatewayErrorDefinition(H3ErrorCode.INVALID_REQUEST, 422, False),
    H3GatewayErrorDefinition(H3ErrorCode.UNSUPPORTED_CONTRACT, 426, False),
    H3GatewayErrorDefinition(H3ErrorCode.IDEMPOTENCY_CONFLICT, 409, False),
    H3GatewayErrorDefinition(H3ErrorCode.TASK_NOT_FOUND, 404, False),
    H3GatewayErrorDefinition(H3ErrorCode.TASK_STATE_CONFLICT, 409, False),
    H3GatewayErrorDefinition(H3ErrorCode.INVALID_MODEL, 422, False),
    H3GatewayErrorDefinition(H3ErrorCode.INVALID_MODE, 422, False),
    H3GatewayErrorDefinition(H3ErrorCode.INVALID_MEDIA, 422, False),
    H3GatewayErrorDefinition(H3ErrorCode.INPUT_TOO_LARGE, 413, False),
    H3GatewayErrorDefinition(H3ErrorCode.PROVIDER_UNAVAILABLE, 503, True),
    H3GatewayErrorDefinition(H3ErrorCode.INSTANCE_UNAVAILABLE, 503, True),
    H3GatewayErrorDefinition(H3ErrorCode.COMFYUI_NOT_READY, 503, True),
    H3GatewayErrorDefinition(H3ErrorCode.PROVIDER_SUBMIT_UNKNOWN, 202, False),
    H3GatewayErrorDefinition(H3ErrorCode.PROVIDER_QUERY_UNAVAILABLE, 503, True),
    H3GatewayErrorDefinition(H3ErrorCode.OUTPUT_FETCH_FAILED, 502, True),
    H3GatewayErrorDefinition(H3ErrorCode.OUTPUT_VALIDATION_FAILED, 422, False),
    H3GatewayErrorDefinition(H3ErrorCode.OUTPUT_EXPIRED, 410, False),
    H3GatewayErrorDefinition(H3ErrorCode.RELEASE_UNCONFIRMED, 503, False),
    H3GatewayErrorDefinition(H3ErrorCode.RELEASE_FAILED, 502, True),
    H3GatewayErrorDefinition(H3ErrorCode.CANCELLED, 409, False),
)


def request_fingerprint(request: H3CreateRequest) -> str:
    """Hash normalized request identity without exposing its contents."""
    encoded = json.dumps(
        request.fingerprint_payload(), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def validate_idempotency_key(value: str) -> str:
    if not isinstance(value, str) or not REQUEST_ID_PATTERN.fullmatch(value):
        raise H3GatewayError(H3ErrorCode.INVALID_REQUEST, "invalid idempotency key", status=422)
    return value


def validate_tenant_scope(value: str) -> str:
    if not isinstance(value, str) or not REQUEST_ID_PATTERN.fullmatch(value):
        raise H3GatewayError(H3ErrorCode.INVALID_REQUEST, "invalid tenant scope", status=422)
    return value


def error_definition(code: H3ErrorCode | str) -> H3GatewayErrorDefinition:
    for definition in ERROR_DEFINITIONS:
        if definition.code.value == str(code):
            return definition
    raise KeyError(code)


def error_from_code(code: H3ErrorCode | str, message: str | None = None) -> H3GatewayError:
    definition = error_definition(code)
    return H3GatewayError(
        definition.code,
        message or definition.code.value,
        retryable=definition.retryable,
        status=definition.status,
    )


__all__ = [
    "CONTRACT_VERSION",
    "ERROR_DEFINITIONS",
    "H3CancelResponse",
    "H3Cost",
    "H3CostStatus",
    "H3CreateRequest",
    "H3Error",
    "H3ErrorCode",
    "H3GatewayError",
    "H3GenerationStatus",
    "H3InputMedia",
    "H3ModelCapabilities",
    "H3ModelsResponse",
    "H3Output",
    "H3Phase",
    "H3Progress",
    "H3ReleaseStatus",
    "H3TaskResponse",
    "error_definition",
    "error_from_code",
    "request_fingerprint",
    "validate_idempotency_key",
    "validate_tenant_scope",
]
