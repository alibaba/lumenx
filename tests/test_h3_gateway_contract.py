from __future__ import annotations

import hashlib

import pytest
from pydantic import ValidationError

from src.core.h3_gateway_contract import (
    H3Cost,
    H3CostStatus,
    H3CreateRequest,
    H3ErrorCode,
    H3GatewayError,
    H3GenerationStatus,
    H3InputMedia,
    H3Output,
    H3ReleaseStatus,
    request_fingerprint,
)
from src.core.h3_gateway_mock import H3GatewayMock


TENANT = "tenant-test"


def make_request(*, prompt: str = "A slow camera move") -> H3CreateRequest:
    image = b"reference-image"
    return H3CreateRequest(
        model="xiangongyun-h3-r2v",
        mode="reference-to-video",
        prompt=prompt,
        reference_image=H3InputMedia(
            media_id="asset/reference.png",
            mime_type="image/png",
            size_bytes=len(image),
            sha256=hashlib.sha256(image).hexdigest(),
        ),
        duration_sec=5,
        resolution="768p",
        lumenx_request_id="request-001",
        lumenx_attempt_id="attempt-001",
    )


def create_task(mock: H3GatewayMock, request: H3CreateRequest | None = None):
    return mock.create(
        request or make_request(),
        tenant_scope=TENANT,
        idempotency_key="idem-001",
    )


def test_create_is_idempotent_and_conflict_is_structured():
    mock = H3GatewayMock()
    request = make_request()

    first = mock.create(request, tenant_scope=TENANT, idempotency_key="idem-001")
    replay = mock.create(request, tenant_scope=TENANT, idempotency_key="idem-001")

    assert replay.task_id == first.task_id
    assert mock.create_calls == 2
    assert mock.created_task_count == 1
    assert mock.get(first.task_id, tenant_scope=TENANT).cost.status is H3CostStatus.UNKNOWN
    assert mock.get(first.task_id, tenant_scope=TENANT).cost.amount is None

    with pytest.raises(H3GatewayError) as exc:
        mock.create(make_request(prompt="A different request"), tenant_scope=TENANT, idempotency_key="idem-001")
    assert exc.value.code == H3ErrorCode.IDEMPOTENCY_CONFLICT.value
    assert exc.value.status == 409
    assert exc.value.retryable is False


def test_tenant_scope_isolation_hides_task_identity():
    mock = H3GatewayMock()
    task = create_task(mock)

    with pytest.raises(H3GatewayError) as exc:
        mock.get(task.task_id, tenant_scope="other-tenant")
    assert exc.value.code == H3ErrorCode.TASK_NOT_FOUND.value
    assert exc.value.status == 404


def test_happy_path_persists_output_before_release_and_confirms_release():
    mock = H3GatewayMock()
    task = create_task(mock)
    task_id = task.task_id
    output_bytes = b"mock-mp4-output"
    output = H3Output(
        output_id="output-001",
        mime_type="video/mp4",
        sha256=hashlib.sha256(output_bytes).hexdigest(),
        size_bytes=len(output_bytes),
        width=1344,
        height=768,
        duration_sec=5.0,
        has_audio=True,
    )

    mock.advance(task_id, "prepare", tenant_scope=TENANT, instance_id="instance-1")
    mock.advance(task_id, "ready", tenant_scope=TENANT)
    mock.advance(task_id, "submit", tenant_scope=TENANT, prompt_id="prompt-1")
    persisted = mock.advance(
        task_id,
        "output_persisted",
        tenant_scope=TENANT,
        output=output,
        output_bytes=output_bytes,
    )

    assert persisted.generation_status is H3GenerationStatus.SUCCEEDED
    assert persisted.phase == "output_persisted"
    assert persisted.release_status is H3ReleaseStatus.RELEASING
    assert mock.download_output(task_id, tenant_scope=TENANT) == output_bytes
    assert mock.instance_available("instance-1", tenant_scope=TENANT) is False

    mock.advance(task_id, "release_requested", tenant_scope=TENANT)
    mock.advance(task_id, "released", tenant_scope=TENANT)
    final = mock.get(task_id, tenant_scope=TENANT)
    assert final.release_status is H3ReleaseStatus.RELEASED
    assert mock.instance_available("instance-1", tenant_scope=TENANT) is True


def test_output_cannot_be_persisted_before_known_provider_receipt():
    mock = H3GatewayMock()
    task = create_task(mock)
    mock.advance(task.task_id, "prepare", tenant_scope=TENANT)
    mock.advance(task.task_id, "ready", tenant_scope=TENANT)
    output_bytes = b"mock-mp4-output"
    output = H3Output(
        output_id="output-002",
        mime_type="video/mp4",
        sha256=hashlib.sha256(output_bytes).hexdigest(),
        size_bytes=len(output_bytes),
        width=1344,
        height=768,
        duration_sec=5.0,
        has_audio=False,
    )

    with pytest.raises(H3GatewayError) as exc:
        mock.advance(
            task.task_id,
            "output_persisted",
            tenant_scope=TENANT,
            output=output,
            output_bytes=output_bytes,
        )
    assert exc.value.code == H3ErrorCode.TASK_STATE_CONFLICT.value


def test_unknown_submit_is_terminal_for_submission_and_is_never_replayed():
    mock = H3GatewayMock()
    task = create_task(mock)
    mock.advance(task.task_id, "prepare", tenant_scope=TENANT)
    mock.advance(task.task_id, "ready", tenant_scope=TENANT)
    unknown = mock.advance(task.task_id, "submit_unknown", tenant_scope=TENANT)

    assert unknown.generation_status is H3GenerationStatus.UNCERTAIN
    assert unknown.release_status is H3ReleaseStatus.UNCONFIRMED
    assert mock.submit_calls == 1
    with pytest.raises(H3GatewayError) as exc:
        mock.advance(task.task_id, "submit", tenant_scope=TENANT)
    assert exc.value.code == H3ErrorCode.TASK_STATE_CONFLICT.value
    assert mock.submit_calls == 1


def test_release_unconfirmed_blocks_instance_reuse():
    mock = H3GatewayMock()
    task = create_task(mock)
    mock.advance(task.task_id, "prepare", tenant_scope=TENANT, instance_id="instance-2")
    mock.advance(task.task_id, "ready", tenant_scope=TENANT)
    mock.advance(task.task_id, "fail", tenant_scope=TENANT, error_code=H3ErrorCode.PROVIDER_UNAVAILABLE)
    mock.advance(task.task_id, "release_requested", tenant_scope=TENANT)
    mock.advance(task.task_id, "release_unconfirmed", tenant_scope=TENANT)

    status = mock.get(task.task_id, tenant_scope=TENANT)
    assert status.release_status is H3ReleaseStatus.UNCONFIRMED
    assert mock.instance_available("instance-2", tenant_scope=TENANT) is False


def test_cancel_requests_release_without_claiming_inference_was_stopped():
    mock = H3GatewayMock()
    task = create_task(mock)
    cancelled = mock.cancel(task.task_id, tenant_scope=TENANT)

    assert cancelled.cancel_status == "cancel_requested"
    assert cancelled.generation_status is H3GenerationStatus.CANCELLED
    assert cancelled.release_status is H3ReleaseStatus.RELEASING
    assert mock.get(task.task_id, tenant_scope=TENANT).phase == "release_requested"


def test_restart_snapshot_recovers_original_task_without_new_creation():
    mock = H3GatewayMock()
    task = create_task(mock)
    mock.advance(task.task_id, "prepare", tenant_scope=TENANT, instance_id="instance-3")
    mock.advance(task.task_id, "ready", tenant_scope=TENANT)
    mock.advance(task.task_id, "submit", tenant_scope=TENANT, prompt_id="prompt-3")
    snapshot = mock.snapshot()
    restarted = mock.restart()

    recovered = restarted.get(task.task_id, tenant_scope=TENANT)
    assert recovered.phase == "inference"
    assert recovered.generation_status is H3GenerationStatus.RUNNING
    assert recovered.release_status is H3ReleaseStatus.ACTIVE
    assert recovered.task_id == task.task_id
    assert restarted.create_calls == mock.create_calls
    assert snapshot["contract_version"] == "1"


def test_contract_rejects_unknown_fields_and_invalid_cost_zero_semantics():
    with pytest.raises(ValidationError):
        H3CreateRequest.model_validate({**make_request().model_dump(), "unexpected": "value"})

    with pytest.raises(ValidationError):
        H3Cost(status=H3CostStatus.UNKNOWN, currency="CNY", amount=0, source="unknown")

    known = H3Cost(status=H3CostStatus.KNOWN, currency="CNY", amount=0, source="quote")
    assert known.amount == 0


def test_fingerprint_changes_when_frozen_input_changes():
    first = make_request(prompt="first")
    second = make_request(prompt="second")
    assert request_fingerprint(first) != request_fingerprint(second)
