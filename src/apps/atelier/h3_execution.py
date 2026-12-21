"""Advance Gateway tasks through the Atelier ledger, never a second receipt file."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

from ...core.h3_execution_backend import GatewayClient
from ...core.h3_gateway_contract import (
    H3CreateRequest, H3GatewayError, H3InputMedia, validate_tenant_scope,
)
from ...utils import media_versions as media
from ...utils.json_storage import StorageConflictError
from ...utils.media_probe import MediaProbeError, probe_frozen_image, probe_media_file
from .generation_preview import require_generation_source
from .h3_record import H3Record

MAX_IMAGE = 20 * 1024 * 1024


@dataclass(frozen=True)
class AtelierH3Runtime:
    client: GatewayClient = field(repr=False)
    tenant_scope: str
    credential_ref: str = field(repr=False)
    durations: tuple[int, ...] = (5,)

    @property
    def binding(self):
        validate_tenant_scope(self.tenant_scope)
        if not self.credential_ref.strip():
            raise ValueError("Missing H3 binding")
        origin = getattr(self.client, "base_url", "offline")
        return hashlib.sha256(f"{origin}\0{self.tenant_scope}\0{self.credential_ref}".encode()).hexdigest()


def prepare_h3(project, node_id, command, scope, attempt_id, runtime):
    if runtime is None:
        raise ValueError("atelier_provider_recovery_runtime_missing")
    if command.params.duration not in runtime.durations:
        raise ValueError("H3 duration unavailable")
    node = require_generation_source(project, node_id, command)
    version = media.freeze_media(command.media[0].media_url, output_root=scope.data_dir,
                                 writer_lock=scope.writer_lock, role="reference_image", ordinal=0, max_bytes=MAX_IMAGE)
    request = H3CreateRequest(
        model=command.model_id, mode="reference-to-video", prompt=command.prompt,
        reference_image=H3InputMedia(media_id=version.sha256, mime_type=version.declared_media_type,
                                     size_bytes=version.size_bytes, sha256=version.sha256),
        duration_sec=command.params.duration, resolution=command.params.resolution,
        generate_audio=command.params.audio, lumenx_request_id=command.client_request_id,
        lumenx_attempt_id=attempt_id,
    )
    return node, H3Record(execution_contract="atelier-h3-gateway-v1", attempt_id=attempt_id,
                          binding=runtime.binding, request=request, fingerprint=H3Record.identity(request, runtime.binding))


def step(service, ack, runtime, *, cancel=False):
    """Caller holds the video service claim and checked the attempt revision."""
    attempt = ack.attempt
    record = attempt.provider_execution
    terminal = attempt.status in {"failed", "completed", "cancelled"}

    def save(status, error=None, **changes):
        nonlocal attempt, record
        updated = record.model_copy(update=changes)
        result = service._mark(attempt.project_id, attempt, status=status, error_code=error, record=updated,
                               output_ref=updated.prepared_ref if status == "completed" else None)
        attempt = result.attempt
        record = attempt.provider_execution
        return result

    if terminal and (cancel or not record.gateway_task_id or record.release_status == "released"):
        return ack
    if cancel and record.phase == "accepted":
        return save("cancelled", phase="cancelled")
    if record.phase == "submitting":
        return save("needs_confirmation", "provider_submit_receipt_missing")
    if runtime is None or record.binding != runtime.binding:
        return ack if terminal else save("needs_confirmation", "provider_credentials_required")
    client, tenant = runtime.client, runtime.tenant_scope
    task = record.gateway_task_id
    if not terminal and record.output:
        if cancel:
            raise StorageConflictError("atelier_generation_cancel_not_allowed")
        return _publish(service.storage._media_write_scope(), attempt, runtime, save)
    if record.phase == "accepted":
        if record.request.duration_sec not in runtime.durations:
            return save("needs_confirmation", "h3_duration_unavailable")
        image = record.request.reference_image
        version = media.MediaVersion(image.sha256, image.size_bytes, "reference_image", 0, image.mime_type)
        try:
            payload = media.read_verified_media(version, output_root=service.storage.data_dir, max_bytes=MAX_IMAGE)
            probe_frozen_image(version, payload)
        except (media.MediaVersionError, MediaProbeError):
            return save("needs_confirmation", "h3_reference_invalid")
        with service._active_condition:
            if service._stopping:
                raise StorageConflictError("Atelier generation execution service is stopping")
        save("processing", phase="submitting", submitted_at=service._clock())
    try:
        if not task:
            response = client.create(record.request, tenant_scope=tenant, idempotency_key=record.fingerprint,
                                     reference_bytes=payload)
        else:
            if cancel and not record.cancel_requested:
                save("processing", cancel_requested=True)
                result = client.cancel(task, tenant_scope=tenant)
                if result.task_id != task:
                    raise ValueError("Invalid cancel response")
            response = client.get(task, tenant_scope=tenant)
        if ((task and task != response.task_id) or response.lumenx_attempt_id != attempt.attempt_id
                or response.lumenx_request_id != record.request.lumenx_request_id):
            raise ValueError("Invalid Gateway receipt")
    except (H3GatewayError, ValueError, TimeoutError, ConnectionError):
        if terminal:
            return ack
        return save("needs_confirmation", "provider_query_unavailable" if task else "provider_submit_receipt_missing")

    state = response.generation_status.value
    release = dict(release_status=response.release_status.value, gateway_phase=response.phase.value, cost=response.cost,
                   last_polled_at=service._clock() if task else None)
    if terminal:
        if state != record.generation_status or all(getattr(record, k) == v for k, v in release.items()):
            return ack
        return save(attempt.status, attempt.error_code, **release)
    status, error = {"failed": ("failed", "provider_remote_failed"), "cancelled": ("cancelled", None),
                     "uncertain": ("needs_confirmation", "provider_query_unknown")}.get(state, ("processing", None))
    output = response.output
    if output:
        # Store a non-reversible identifier, never remote links or expiry strings.
        output = output.model_copy(update={"output_id": hashlib.sha256(output.output_id.encode()).hexdigest(),
                                           "expires_at": None})
    return save(status, error, phase="observed", gateway_task_id=response.task_id,
                generation_status=state, output=output, progress=response.progress, **release)


def _publish(scope, attempt, runtime, save):
    record = attempt.provider_execution
    output = record.output
    ref = f"video/atelier-{attempt.candidate_id}-{attempt.attempt_id}.mp4"
    if (output.width, output.height, output.duration_sec) != (1344, 768, record.request.duration_sec):
        return save("needs_confirmation", "h3_output_invalid")
    options = dict(output_root=scope.data_dir, writer_lock=scope.writer_lock, storage_guard=scope.storage_guard)

    def prepared(path, digest, size):
        if (path, digest, size) != (ref, output.sha256, output.size_bytes):
            raise media.MediaVersionError("Invalid Gateway proof")
        if not record.prepared_ref:
            save("processing", prepared_ref=path)

    try:
        if media.managed_media_file_exists(ref, **options):
            if not record.prepared_ref:
                return save("needs_confirmation", "provider_fetch_artifact_unrecorded")
        else:
            payload = runtime.client.download_output(record.gateway_task_id, tenant_scope=runtime.tenant_scope)
            if (len(payload) != output.size_bytes or payload[4:8] != b"ftyp"
                    or hashlib.sha256(payload).hexdigest() != output.sha256):
                raise media.MediaVersionError("Invalid MP4 proof")
            with TemporaryDirectory(prefix="atelier-h3-") as directory:
                path = Path(directory) / "output.mp4"
                path.write_bytes(payload)
                info = probe_media_file(path, "video", expected_audio=output.has_audio)
                if ("mp4" not in info.format_names or (info.width, info.height) != (output.width, output.height)
                        or abs((info.stream_duration or info.duration) - output.duration_sec) > 0.25):
                    raise media.MediaVersionError("Invalid H3 video metadata")
            media.store_media_stream([payload], output_ref=ref, max_bytes=output.size_bytes,
                                     on_prepared=prepared, publish_policy="no_overwrite", **options)
        media.verify_managed_media_file(ref, expected_sha256=output.sha256, expected_size=output.size_bytes,
                                        max_bytes=output.size_bytes, **options)
    except (media.MediaVersionError, MediaProbeError):
        return save("needs_confirmation", "h3_output_invalid")
    except H3GatewayError as exc:
        code = "provider_fetch_unavailable" if exc.retryable else "h3_output_unavailable"
        return save("needs_confirmation", code)
    except (TimeoutError, ConnectionError):
        return save("needs_confirmation", "provider_fetch_unavailable")
    return save("completed", phase="completed")
