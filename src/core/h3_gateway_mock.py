"""Offline H3 Gateway mock used by contract and recovery tests.

The mock is intentionally provider-free. It never opens a socket, reads cloud
credentials, starts a GPU, or mutates a LumenX project. Tests advance tasks by
explicit events so every uncertain boundary is deterministic.
"""

from __future__ import annotations

import copy
import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any

from .h3_gateway_contract import (
    CONTRACT_VERSION,
    H3CancelResponse,
    H3Cost,
    H3CostStatus,
    H3CreateRequest,
    H3Error,
    H3ErrorCode,
    H3GatewayError,
    H3GenerationStatus,
    H3InputMedia,
    H3ModelsResponse,
    H3Output,
    H3Phase,
    H3Progress,
    H3ReleaseStatus,
    H3TaskResponse,
    error_from_code,
    request_fingerprint,
    validate_idempotency_key,
    validate_tenant_scope,
)


@dataclass
class _MockTask:
    task_id: str
    tenant_scope: str
    idempotency_key: str
    fingerprint: str
    request: H3CreateRequest
    generation_status: H3GenerationStatus = H3GenerationStatus.QUEUED
    phase: H3Phase = H3Phase.ADMISSION
    release_status: H3ReleaseStatus = H3ReleaseStatus.PENDING
    progress: H3Progress | None = None
    output: H3Output | None = None
    cost: H3Cost = field(
        default_factory=lambda: H3Cost(
            status=H3CostStatus.UNKNOWN,
            currency="CNY",
            amount=None,
            source="provider_instance_time",
        )
    )
    error: H3Error | None = None
    provider_task_id: str | None = None
    prompt_id: str | None = None
    instance_id: str | None = None
    output_bytes: bytes | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def response(self) -> H3TaskResponse:
        return H3TaskResponse(
            contract_version=CONTRACT_VERSION,
            task_id=self.task_id,
            generation_status=self.generation_status,
            phase=self.phase,
            release_status=self.release_status,
            progress=self.progress,
            output=self.output,
            cost=self.cost,
            error=self.error,
            lumenx_request_id=self.request.lumenx_request_id,
            lumenx_attempt_id=self.request.lumenx_attempt_id,
        )

    def snapshot(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "tenant_scope": self.tenant_scope,
            "idempotency_key": self.idempotency_key,
            "fingerprint": self.fingerprint,
            "request": self.request.model_dump(mode="json"),
            "generation_status": self.generation_status.value,
            "phase": self.phase.value,
            "release_status": self.release_status.value,
            "progress": self.progress.model_dump(mode="json") if self.progress else None,
            "output": self.output.model_dump(mode="json") if self.output else None,
            "cost": self.cost.model_dump(mode="json"),
            "error": self.error.model_dump(mode="json") if self.error else None,
            "provider_task_id": self.provider_task_id,
            "prompt_id": self.prompt_id,
            "instance_id": self.instance_id,
            "output_bytes_hex": self.output_bytes.hex() if self.output_bytes is not None else None,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_snapshot(cls, raw: dict[str, Any]) -> "_MockTask":
        request = H3CreateRequest.model_validate(raw["request"])
        task = cls(
            task_id=raw["task_id"],
            tenant_scope=raw["tenant_scope"],
            idempotency_key=raw["idempotency_key"],
            fingerprint=raw["fingerprint"],
            request=request,
            generation_status=H3GenerationStatus(raw["generation_status"]),
            phase=H3Phase(raw["phase"]),
            release_status=H3ReleaseStatus(raw["release_status"]),
            progress=H3Progress.model_validate(raw["progress"]) if raw.get("progress") else None,
            output=H3Output.model_validate(raw["output"]) if raw.get("output") else None,
            cost=H3Cost(
                status=H3CostStatus(raw["cost"]["status"]),
                currency=raw["cost"]["currency"],
                amount=raw["cost"].get("amount"),
                source=raw["cost"]["source"],
            ),
            error=H3Error.model_validate(raw["error"]) if raw.get("error") else None,
            provider_task_id=raw.get("provider_task_id"),
            prompt_id=raw.get("prompt_id"),
            instance_id=raw.get("instance_id"),
            output_bytes=(bytes.fromhex(raw["output_bytes_hex"]) if raw.get("output_bytes_hex") else None),
            created_at=float(raw["created_at"]),
            updated_at=float(raw["updated_at"]),
        )
        return task


class H3GatewayMock:
    """Deterministic in-memory implementation of the G0 Gateway contract."""

    def __init__(self, *, tasks: list[dict[str, Any]] | None = None, next_id: int = 1) -> None:
        self._tasks: dict[str, _MockTask] = {}
        self._idempotency: dict[tuple[str, str], str] = {}
        self.create_calls = 0
        self.submit_calls = 0
        self.release_calls = 0
        self._next_id = next_id
        for raw in tasks or []:
            task = _MockTask.from_snapshot(raw)
            self._tasks[task.task_id] = task
            self._idempotency[(task.tenant_scope, task.idempotency_key)] = task.task_id

    @property
    def created_task_count(self) -> int:
        return len(self._tasks)

    def health(self) -> dict[str, Any]:
        return {"contract_version": CONTRACT_VERSION, "status": "ok"}

    def models(self) -> H3ModelsResponse:
        from .h3_gateway_contract import H3ModelCapabilities

        return H3ModelsResponse(
            models=(
                H3ModelCapabilities(
                    id="xiangongyun-h3-r2v",
                    release_stage="verified",
                    supported_modes=("reference-to-video",),
                    durations=(5, 15),
                    resolutions=("768p",),
                    dimensions={"768p": {"width": 1344, "height": 768}},
                    max_input_images=1,
                    audio_status="unverified",
                ),
            )
        )

    def create(
        self,
        request: H3CreateRequest,
        *,
        tenant_scope: str,
        idempotency_key: str,
        reference_bytes: bytes | None = None,
    ) -> H3TaskResponse:
        tenant_scope = validate_tenant_scope(tenant_scope)
        idempotency_key = validate_idempotency_key(idempotency_key)
        self.create_calls += 1
        fingerprint = request_fingerprint(request)
        existing_id = self._idempotency.get((tenant_scope, idempotency_key))
        if existing_id is not None:
            existing = self._tasks[existing_id]
            if existing.fingerprint != fingerprint:
                raise error_from_code(
                    H3ErrorCode.IDEMPOTENCY_CONFLICT,
                    "idempotency key is already bound to a different request",
                )
            return existing.response()

        task_id = f"xgy_task_{self._next_id:08x}"
        self._next_id += 1
        task = _MockTask(
            task_id=task_id,
            tenant_scope=tenant_scope,
            idempotency_key=idempotency_key,
            fingerprint=fingerprint,
            request=request,
        )
        self._tasks[task_id] = task
        self._idempotency[(tenant_scope, idempotency_key)] = task_id
        return task.response()

    def get(self, task_id: str, *, tenant_scope: str) -> H3TaskResponse:
        task = self._owned_task(task_id, tenant_scope)
        return task.response()

    def cancel(self, task_id: str, *, tenant_scope: str) -> H3CancelResponse:
        task = self._owned_task(task_id, tenant_scope)
        if task.generation_status in {
            H3GenerationStatus.SUCCEEDED,
            H3GenerationStatus.FAILED,
            H3GenerationStatus.CANCELLED,
            H3GenerationStatus.UNCERTAIN,
        }:
            return H3CancelResponse(
                task_id=task.task_id,
                cancel_status="already_terminal",
                generation_status=task.generation_status,
                release_status=task.release_status,
            )
        task.generation_status = H3GenerationStatus.CANCELLED
        task.phase = H3Phase.RELEASE_REQUESTED
        task.release_status = H3ReleaseStatus.RELEASING
        task.error = H3Error(code=H3ErrorCode.CANCELLED.value, message="task cancellation requested")
        self._touch(task)
        return H3CancelResponse(
            task_id=task.task_id,
            cancel_status="cancel_requested",
            generation_status=task.generation_status,
            release_status=task.release_status,
        )

    def download_output(self, task_id: str, *, tenant_scope: str) -> bytes:
        task = self._owned_task(task_id, tenant_scope)
        if task.output is None or task.output_bytes is None:
            raise error_from_code(H3ErrorCode.OUTPUT_FETCH_FAILED, "output is not persisted",)
        return bytes(task.output_bytes)

    def advance(
        self,
        task_id: str,
        event: str,
        *,
        tenant_scope: str,
        output_bytes: bytes | None = None,
        output: H3Output | None = None,
        provider_task_id: str | None = None,
        prompt_id: str | None = None,
        instance_id: str | None = None,
        error_code: H3ErrorCode | str | None = None,
        error_message: str | None = None,
    ) -> H3TaskResponse:
        """Advance a task through an explicit deterministic test event."""
        task = self._owned_task(task_id, tenant_scope)
        if event == "prepare":
            self._require(task, {H3GenerationStatus.QUEUED}, event)
            task.generation_status = H3GenerationStatus.PREPARING
            task.phase = H3Phase.INSTANCE_BOOT
            task.release_status = H3ReleaseStatus.ALLOCATING
            task.instance_id = instance_id or "mock-instance-1"
        elif event == "ready":
            self._require(task, {H3GenerationStatus.PREPARING}, event)
            task.generation_status = H3GenerationStatus.RUNNING
            task.phase = H3Phase.INSTANCE_READY
            task.release_status = H3ReleaseStatus.ACTIVE
            task.progress = H3Progress(kind="completed_items", completed=0, total=1)
            task.instance_id = instance_id or task.instance_id or "mock-instance-1"
        elif event == "submit":
            self._require(task, {H3GenerationStatus.RUNNING}, event)
            self.submit_calls += 1
            task.phase = H3Phase.INFERENCE
            task.provider_task_id = provider_task_id or f"mock-provider-{task.task_id}"
            task.prompt_id = prompt_id or f"mock-prompt-{task.task_id}"
            task.progress = H3Progress(kind="completed_items", completed=0, total=1)
        elif event == "submit_unknown":
            self._require(task, {H3GenerationStatus.RUNNING}, event)
            self.submit_calls += 1
            task.generation_status = H3GenerationStatus.UNCERTAIN
            task.phase = H3Phase.COMFYUI_SUBMIT
            task.release_status = H3ReleaseStatus.UNCONFIRMED
            task.error = self._error(error_code or H3ErrorCode.PROVIDER_SUBMIT_UNKNOWN, error_message or "provider submission result is unknown")
        elif event == "inference":
            self._require(task, {H3GenerationStatus.RUNNING}, event)
            if not task.prompt_id:
                raise H3GatewayError(H3ErrorCode.TASK_STATE_CONFLICT, "cannot query inference without prompt_id", status=409)
            task.phase = H3Phase.INFERENCE
        elif event == "output_persisted":
            self._require(task, {H3GenerationStatus.RUNNING}, event)
            if not task.prompt_id:
                raise H3GatewayError(H3ErrorCode.TASK_STATE_CONFLICT, "cannot persist output before provider receipt", status=409)
            if output is None or output_bytes is None:
                raise H3GatewayError(H3ErrorCode.OUTPUT_VALIDATION_FAILED, "persisted output metadata and bytes are required", status=422)
            digest = hashlib.sha256(output_bytes).hexdigest()
            if output.sha256 != digest or output.size_bytes != len(output_bytes):
                raise H3GatewayError(H3ErrorCode.OUTPUT_VALIDATION_FAILED, "output metadata does not match bytes", status=422)
            task.output = output
            task.output_bytes = bytes(output_bytes)
            task.generation_status = H3GenerationStatus.SUCCEEDED
            task.phase = H3Phase.OUTPUT_PERSISTED
            task.release_status = H3ReleaseStatus.RELEASING
            task.progress = H3Progress(kind="completed_items", completed=1, total=1)
        elif event == "fail":
            self._require(task, {H3GenerationStatus.QUEUED, H3GenerationStatus.PREPARING, H3GenerationStatus.RUNNING}, event)
            task.generation_status = H3GenerationStatus.FAILED
            task.phase = H3Phase.RELEASE_REQUESTED
            task.release_status = H3ReleaseStatus.RELEASING
            task.error = self._error(error_code or H3ErrorCode.PROVIDER_UNAVAILABLE, error_message or "mock provider failure")
        elif event == "release_requested":
            if task.generation_status not in {
                H3GenerationStatus.SUCCEEDED,
                H3GenerationStatus.FAILED,
                H3GenerationStatus.CANCELLED,
                H3GenerationStatus.UNCERTAIN,
            }:
                raise H3GatewayError(H3ErrorCode.TASK_STATE_CONFLICT, "release requires a terminal generation state", status=409)
            self.release_calls += 1
            task.phase = H3Phase.RELEASE_CONFIRMING
            task.release_status = H3ReleaseStatus.RELEASING
        elif event == "released":
            self._require_release_confirmation(task, event)
            task.phase = H3Phase.RELEASE_CONFIRMING
            task.release_status = H3ReleaseStatus.RELEASED
        elif event == "release_unconfirmed":
            self._require_release_confirmation(task, event)
            task.phase = H3Phase.RELEASE_CONFIRMING
            task.release_status = H3ReleaseStatus.UNCONFIRMED
            task.error = self._error(H3ErrorCode.RELEASE_UNCONFIRMED, "instance shutdown could not be confirmed")
        elif event == "release_failed":
            self._require_release_confirmation(task, event)
            task.phase = H3Phase.RELEASE_CONFIRMING
            task.release_status = H3ReleaseStatus.FAILED
            task.error = self._error(H3ErrorCode.RELEASE_FAILED, "instance release failed")
        else:
            raise H3GatewayError(H3ErrorCode.INVALID_REQUEST, f"unknown mock event: {event}", status=422)
        self._touch(task)
        return task.response()

    def instance_available(self, instance_id: str, *, tenant_scope: str) -> bool:
        """Return whether an instance is safe to reuse under the release contract."""
        tenant_scope = validate_tenant_scope(tenant_scope)
        for task in self._tasks.values():
            if task.tenant_scope != tenant_scope or task.instance_id != instance_id:
                continue
            if task.release_status is not H3ReleaseStatus.RELEASED:
                return False
        return True

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-safe durable snapshot for restart tests."""
        return {
            "contract_version": CONTRACT_VERSION,
            "next_id": self._next_id,
            "tasks": [task.snapshot() for task in self._tasks.values()],
            "counters": {
                "create_calls": self.create_calls,
                "submit_calls": self.submit_calls,
                "release_calls": self.release_calls,
            },
        }

    def restart(self) -> "H3GatewayMock":
        """Rebuild a new mock instance from its durable snapshot."""
        snapshot = json.loads(json.dumps(self.snapshot(), ensure_ascii=False))
        restarted = H3GatewayMock(tasks=snapshot["tasks"], next_id=snapshot["next_id"])
        counters = snapshot.get("counters", {})
        restarted.create_calls = int(counters.get("create_calls", 0))
        restarted.submit_calls = int(counters.get("submit_calls", 0))
        restarted.release_calls = int(counters.get("release_calls", 0))
        return restarted

    def _owned_task(self, task_id: str, tenant_scope: str) -> _MockTask:
        tenant_scope = validate_tenant_scope(tenant_scope)
        task = self._tasks.get(task_id)
        if task is None or task.tenant_scope != tenant_scope:
            raise error_from_code(H3ErrorCode.TASK_NOT_FOUND, "task not found",)
        return task

    @staticmethod
    def _touch(task: _MockTask) -> None:
        task.updated_at = time.time()

    @staticmethod
    def _require(task: _MockTask, allowed: set[H3GenerationStatus], event: str) -> None:
        if task.generation_status not in allowed:
            raise H3GatewayError(
                H3ErrorCode.TASK_STATE_CONFLICT,
                f"event {event} is invalid for {task.generation_status.value}",
                status=409,
            )

    @staticmethod
    def _require_release_confirmation(task: _MockTask, event: str) -> None:
        if task.phase not in {H3Phase.RELEASE_REQUESTED, H3Phase.RELEASE_CONFIRMING, H3Phase.OUTPUT_PERSISTED}:
            raise H3GatewayError(
                H3ErrorCode.TASK_STATE_CONFLICT,
                f"event {event} requires release confirmation phase",
                status=409,
            )

    @staticmethod
    def _error(code: H3ErrorCode | str, message: str) -> H3Error:
        definition = error_from_code(code, message)
        return H3Error(code=definition.code, message=definition.message, retryable=definition.retryable)


__all__ = ["H3GatewayMock"]
