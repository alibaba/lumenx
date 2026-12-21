from __future__ import annotations

import hashlib

import pytest

from src.core.h3_execution_backend import (
    H3GatewayReceiptStore,
    RemoteH3GatewayBackend,
)
from src.core.h3_gateway_contract import H3CreateRequest, H3GatewayError, H3InputMedia, H3Output
from src.core.h3_gateway_mock import H3GatewayMock
from src.utils.json_storage import DirectoryWriterLock


def make_request(*, attempt_id="attempt-1"):
    reference = b"reference-image"
    return H3CreateRequest(
        model="xiangongyun-h3-r2v",
        mode="reference-to-video",
        prompt="camera moves forward",
        reference_image=H3InputMedia(
            media_id="media-1", mime_type="image/png", size_bytes=len(reference),
            sha256=hashlib.sha256(reference).hexdigest(),
        ),
        duration_sec=5,
        resolution="768p",
        lumenx_request_id="request-1",
        lumenx_attempt_id=attempt_id,
    ), reference


def make_backend(tmp_path):
    lock = DirectoryWriterLock(tmp_path)
    return (
        RemoteH3GatewayBackend(
            H3GatewayMock(),
            receipt_store=H3GatewayReceiptStore(tmp_path, writer_lock=lock),
            output_root=tmp_path,
            writer_lock=lock,
        ),
        lock,
    )


class FlakyGateway(H3GatewayMock):
    def create(self, *args, **kwargs):
        self.create_calls += 1
        raise H3GatewayError("provider_submit_unknown", "submission is unknown", status=202)


def test_unknown_submission_is_not_retried(tmp_path):
    lock = DirectoryWriterLock(tmp_path)
    client = FlakyGateway()
    backend = RemoteH3GatewayBackend(
        client, receipt_store=H3GatewayReceiptStore(tmp_path, writer_lock=lock),
        output_root=tmp_path, writer_lock=lock,
    )
    request, reference = make_request()
    with pytest.raises(H3GatewayError):
        backend.submit(request, tenant_scope="tenant-a", idempotency_key="h3:attempt-1", reference_bytes=reference)
    with pytest.raises(H3GatewayError, match="without resubmission"):
        backend.submit(request, tenant_scope="tenant-a", idempotency_key="h3:attempt-1", reference_bytes=reference)
    assert client.create_calls == 1
    assert backend.receipts.get(request.lumenx_attempt_id).phase == "submission_unknown"


def test_remote_backend_durable_submit_and_restart_query(tmp_path):
    backend, _ = make_backend(tmp_path)
    request, reference = make_request()
    first = backend.submit(
        request, tenant_scope="tenant-a", idempotency_key="h3:attempt-1", reference_bytes=reference,
    )
    receipt = backend.receipts.get(request.lumenx_attempt_id)
    assert first.task_id.startswith("xgy_task_")
    assert receipt is not None
    assert receipt.phase == "submitted"
    assert receipt.gateway_task_id == first.task_id

    restarted_store = H3GatewayReceiptStore(tmp_path)
    restarted = RemoteH3GatewayBackend(
        backend.client, receipt_store=restarted_store, output_root=tmp_path,
        writer_lock=restarted_store.writer_lock,
    )
    replay = restarted.submit(
        request, tenant_scope="tenant-a", idempotency_key="h3:attempt-1", reference_bytes=reference,
    )
    assert replay.task_id == first.task_id
    assert backend.client.create_calls == 1


def test_remote_backend_imports_only_verified_gateway_output(tmp_path):
    backend, _ = make_backend(tmp_path)
    request, reference = make_request()
    task = backend.submit(
        request, tenant_scope="tenant-a", idempotency_key="h3:attempt-1", reference_bytes=reference,
    )
    payload = b"generated-mp4"
    output = H3Output(
        output_id="output-1", mime_type="video/mp4", sha256=hashlib.sha256(payload).hexdigest(),
        size_bytes=len(payload), width=1344, height=768, duration_sec=5, has_audio=True,
    )
    backend.client.advance(task.task_id, "prepare", tenant_scope="tenant-a")
    backend.client.advance(task.task_id, "ready", tenant_scope="tenant-a")
    backend.client.advance(task.task_id, "submit", tenant_scope="tenant-a")
    backend.client.advance(task.task_id, "output_persisted", tenant_scope="tenant-a", output=output, output_bytes=payload)

    relative, digest, size = backend.fetch_output(
        task.task_id, tenant_scope="tenant-a", output_ref="video/attempt-1.mp4",
    )
    assert (relative, digest, size) == ("video/attempt-1.mp4", output.sha256, len(payload))
    receipt = backend.receipts.get(request.lumenx_attempt_id)
    assert receipt is not None
    assert receipt.phase == "completed"
    assert (tmp_path / relative).read_bytes() == payload


def test_remote_backend_rejects_output_proof_mismatch(tmp_path):
    backend, _ = make_backend(tmp_path)
    request, reference = make_request()
    task = backend.submit(
        request, tenant_scope="tenant-a", idempotency_key="h3:attempt-1", reference_bytes=reference,
    )
    payload = b"generated-mp4"
    output = H3Output(
        output_id="output-1", mime_type="video/mp4", sha256=hashlib.sha256(payload).hexdigest(),
        size_bytes=len(payload), width=1344, height=768, duration_sec=5, has_audio=False,
    )
    backend.client.advance(task.task_id, "prepare", tenant_scope="tenant-a")
    backend.client.advance(task.task_id, "ready", tenant_scope="tenant-a")
    backend.client.advance(task.task_id, "submit", tenant_scope="tenant-a")
    backend.client.advance(task.task_id, "output_persisted", tenant_scope="tenant-a", output=output, output_bytes=payload)
    backend.client._tasks[task.task_id].output_bytes = b"tampered"
    with pytest.raises(ValueError, match="proof"):
        backend.fetch_output(task.task_id, tenant_scope="tenant-a", output_ref="video/attempt-1.mp4")
    assert not (tmp_path / "video/attempt-1.mp4").exists()
