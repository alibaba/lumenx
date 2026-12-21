"""Atelier-owned Gateway execution state. No transport or credential material."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ...core.h3_gateway_contract import H3Cost, H3CostStatus, H3CreateRequest, H3Output, H3Phase, H3Progress, TASK_ID_PATTERN
from ...utils.request_identity import fingerprint_request


class H3Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    execution_contract: Literal["atelier-h3-gateway-v1"]
    attempt_id: str
    binding: str = Field(pattern=r"^[0-9a-f]{64}$")
    request: H3CreateRequest
    fingerprint: str
    phase: Literal["accepted", "submitting", "observed", "cancelled", "completed"] = "accepted"
    gateway_task_id: str | None = Field(None, pattern=TASK_ID_PATTERN)
    generation_status: Literal["queued", "preparing", "running", "succeeded", "failed", "cancelled", "uncertain"] | None = None
    release_status: Literal["pending", "allocating", "active", "releasing", "released", "unconfirmed", "failed"] | None = None
    gateway_phase: str | None = None
    submitted_at: float | None = Field(None, allow_inf_nan=False)
    last_polled_at: float | None = Field(None, allow_inf_nan=False)
    progress: H3Progress | None = None
    cost: H3Cost | None = None
    output: H3Output | None = None
    prepared_ref: str | None = None
    cancel_requested: bool = False

    @field_validator("cost", mode="before")
    @classmethod
    def restore_cost(cls, value):
        if isinstance(value, dict):
            return {**value, "status": H3CostStatus(value.get("status"))}
        return value

    @staticmethod
    def identity(request, binding):
        return fingerprint_request({"request": request.model_dump(mode="json"), "binding": binding},
                                   entrypoint="atelier-h3-gateway-v1")

    @model_validator(mode="after")
    def validate_record(self):
        if self.attempt_id != self.request.lumenx_attempt_id or self.fingerprint != self.identity(self.request, self.binding):
            raise ValueError("Invalid H3 execution identity")
        remote = self.phase in {"observed", "completed"}
        if self.gateway_phase is not None:
            H3Phase(self.gateway_phase)
        if (self.submitted_at is not None) != (remote or self.phase == "submitting"):
            raise ValueError("Invalid H3 submit time")
        for value in (self.gateway_task_id, self.generation_status, self.release_status, self.gateway_phase, self.cost):
            if (value is not None) != remote:
                raise ValueError("Invalid H3 task receipt")
        if self.cancel_requested and not remote:
            raise ValueError("Missing H3 cancellation identity")
        if (self.output is not None) != (self.generation_status == "succeeded"):
            raise ValueError("Missing H3 output proof")
        if ((self.phase == "completed" and not self.prepared_ref)
                or (self.prepared_ref is not None and not self.output)):
            raise ValueError("Invalid H3 publication proof")
        return self

    @property
    def artifact(self):
        if self.phase == "completed":
            return {"relative_path": self.prepared_ref, "sha256": self.output.sha256, "size_bytes": self.output.size_bytes}
        return None

    @property
    def release_pending(self):
        return self.release_status in {"pending", "allocating", "active", "releasing"}


def validate_attempt(attempt, error):
    r = attempt.provider_execution
    sources = attempt.input_media or []
    if (attempt.schema_version != 1 or attempt.skill_binding or len(sources) != 1
            or sources[0].role != "reference_image" or sources[0].ordinal != 0):
        raise error("Invalid H3 manual reference")
    expected = f"video/atelier-{attempt.candidate_id}-{attempt.attempt_id}.mp4"
    if r.prepared_ref is not None and r.prepared_ref != expected:
        raise error("Invalid H3 media destination")
    if attempt.output_ref != (expected if r.phase == "completed" else None):
        raise error("Invalid H3 candidate output")
    required = {"completed": "completed", "cancelled": "cancelled"}.get(r.phase)
    if r.generation_status in {"failed", "cancelled"}:
        required = r.generation_status
    if required:
        valid = attempt.status == required
    elif r.phase == "accepted":
        valid = attempt.status in {"pending", "needs_confirmation"}
    else:
        valid = attempt.status in {"processing", "needs_confirmation"}
    if not valid or bool(attempt.error_code) != (attempt.status in {"failed", "needs_confirmation"}):
        raise error("Invalid H3 candidate state")


def validate_transition(before, after, error):
    old, new = before.provider_execution, after.provider_execution
    if not isinstance(old, H3Record) or not isinstance(new, H3Record) or old.fingerprint != new.fingerprint:
        raise error("H3 execution binding changed")
    allowed = {"accepted": {"accepted", "submitting", "cancelled"}, "submitting": {"submitting", "observed"},
               "observed": {"observed", "completed"}, "completed": {"completed"}, "cancelled": {"cancelled"}}
    if new.phase not in allowed[old.phase] or (old.cancel_requested and not new.cancel_requested):
        raise error("Invalid H3 transition")
    for field in ("gateway_task_id", "prepared_ref", "output", "submitted_at"):
        if getattr(old, field) is not None and getattr(old, field) != getattr(new, field):
            raise error("H3 task or artifact changed")
    if old.release_status == "released" and new.release_status != "released":
        raise error("H3 release confirmation cannot be rolled back")
    if new.phase == "completed" and old.prepared_ref is None:
        raise error("H3 publication requires a saved proof")
    if before.status in {"completed", "cancelled", "failed"}:
        # Only release observations may change once the product result is final.
        if (before.status != after.status or before.error_code != after.error_code
                or old.model_copy(update={"release_status": new.release_status, "gateway_phase": new.gateway_phase,
                                          "last_polled_at": new.last_polled_at, "cost": new.cost}) != new):
            raise error("H3 terminal result changed")
