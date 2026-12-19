"""Studio phase-one integration: synthetic media from preview/confirm through retake and reconciliation.

Provider billing HTTP, Xiangongyun lifecycle and ComfyUI are replaced by disconnected
fakes. FFmpeg-generated MP4 bytes are probed by the real Studio pipeline; no real
charge, GPU boot or deployment is performed.
"""
from collections import deque
import json
from pathlib import Path
import socket
import subprocess
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.apps.comic_gen.xiangongyun_scheduler import H3Queue
from src.apps.comic_gen.models import StoryboardFrame, VideoTask
from src.models import xiangongyun_manager as manager
from src.apps.comic_gen import xiangongyun_scheduler as scheduler
from src.models.xiangongyun_comfyui import PREFIX, batch_contract
from src.models.xiangongyun_manager import XiangongyunClient
from src.utils.media_probe import get_ffmpeg_path, probe_media_file
from tests import test_studio_core_image_api as image_api
from tests import test_studio_gpt_reference_sheet_core as gpt

runtime = gpt.runtime
transport = gpt.transport

PROFILE = Path(__file__).resolve().parents[1] / "config/xiangongyun/h3_comfyui_pinngoo.json"


def synthetic_video(path: Path, color: str) -> bytes:
    subprocess.run([
        get_ffmpeg_path() or "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
        f"color=c={color}:size=1344x768:rate=2", "-t", "5", "-c:v", "mpeg4", str(path),
    ], check=True)
    data = path.read_bytes()
    metadata = probe_media_file(path, "video")
    assert (metadata.width, metadata.height, metadata.stream_duration) == (1344, 768, 5.0)
    return data


def test_synthetic_media_preview_confirm_generate_refresh_retake_switchback_reconcile(
    runtime, transport, monkeypatch, tmp_path,
):
    monkeypatch.setenv("LUMENX_PLATFORM_ENABLED", "true")
    monkeypatch.setenv("LUMENX_PLATFORM_DB_URL", f"sqlite:///{tmp_path / 'phase1-integration.db'}")
    monkeypatch.setenv("LUMENX_PLATFORM_CREDENTIALS_KEY", "eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHg=")
    monkeypatch.setenv("LUMENX_PLATFORM_REGISTRATION_INVITE_REQUIRED", "false")
    monkeypatch.setattr(socket.socket, "connect", lambda *_a, **_kw: pytest.fail("unexpected external connection"))

    gpt.setup(runtime)
    runtime.scripts["p"].model_settings.t2i_model = "gpt-image-2"
    runtime._commit_storage("projects.json")

    app = image_api.real_app(runtime)
    platform = app.state.platform_service
    alice = platform.register("alice", "a" * 12)
    admin = platform.register("admin", "b" * 12, role="admin")
    runtime.scripts["p"].owner_user_id = alice["id"]
    runtime._commit_storage("projects.json")
    platform.resolve_xiangongyun_token = lambda actor: "xiangongyun-fixture-token"

    first_mp4 = synthetic_video(tmp_path / "first.mp4", "black")
    retake_mp4 = synthetic_video(tmp_path / "retake.mp4", "red")
    assert first_mp4 != retake_mp4

    env = {PREFIX + "PROFILE": str(PROFILE), PREFIX + "WARM_IDLE_SEC": "0"}
    _, contract = batch_contract(env, selected="comfyui")
    instance = {
        "id": "gpu-1", "image_id": contract.image_id, "status": "shutdown",
        "gpu_model": "RTX 4090 D 48G", "gpu_used": 1, "data_center_id": 1,
    }
    data_center = {"data_center_id": 1, "name": "浙江一区", "available": 1}
    calls = []

    def forbidden(*_args, **_kwargs):
        pytest.fail("unexpected external provider call")

    provider = SimpleNamespace()
    provider.get_instance = lambda iid: instance if iid == "gpu-1" else None
    provider.get_balance = forbidden
    provider.list_gpus = lambda: [dict(gpu_model="RTX 4090 D 48G", gpu_memory=48, data_centers=[data_center])]
    provider.formal_48g_preflight = lambda item, **kwargs: XiangongyunClient.formal_48g_preflight(provider, item, **kwargs)
    provider.is_formal_48g_instance = XiangongyunClient.is_formal_48g_instance
    provider.is_formal_48g_stopped_instance = XiangongyunClient.is_formal_48g_stopped_instance
    provider.formal_48g_stocked_datacenters = lambda: XiangongyunClient.formal_48g_stocked_datacenters(provider)
    provider.formal_48g_stock_blocker = lambda **kwargs: XiangongyunClient.formal_48g_stock_blocker(provider, **kwargs)

    def boot(iid, *, formal_48g):
        assert (iid, formal_48g) == ("gpu-1", True)
        calls.append("boot")
        instance.update(status="running", gpu_model="RTX 4090 D 48G")

    def wait_ready(iid, *, timeout_sec, contract, probe_fn):
        assert iid == "gpu-1" and timeout_sec == scheduler.COMFY_READY_TIMEOUT_SEC
        assert probe_fn(contract.endpoint(iid))
        return contract.endpoint(iid)

    def release(iid, *, formal_48g):
        assert (iid, formal_48g) == ("gpu-1", True)
        calls.append("release")
        instance["status"] = "shutdown_backing_up"
        return {"success": True}

    provider.boot_instance = boot
    provider.wait_until_ready = wait_ready
    provider.shutdown_release_gpu = release

    media_queue = deque([first_mp4, first_mp4, first_mp4, retake_mp4])

    class ComfyFixture:
        def ready(self):
            return True

        def prepare(self, task, images):
            assert task.resolution == "768p" and task.duration == 5
            assert len(images) == 1 and images[0][0] == task.reference_image_urls[0]
            assert images[0][1].startswith(b"\x89PNG\r\n\x1a\n")
            return f"graph-{task.id}"

        def submit(self, graph):
            assert graph.startswith("graph-")
            calls.append("prompt")
            return f"prompt-{calls.count('prompt')}"

        def result(self, receipt):
            assert receipt.startswith("prompt-")
            return receipt

        def download(self, descriptor, output):
            assert descriptor.startswith("prompt-")
            Path(output).write_bytes(media_queue.popleft())

    comfy = ComfyFixture()
    monkeypatch.setattr(manager, "XiangongyunClient", lambda *_a, **_kw: provider)
    monkeypatch.setattr(scheduler, "XiangongyunClient", lambda *_a, **_kw: provider)
    monkeypatch.setattr(scheduler, "ComfyH3Client", lambda *_a, **_kw: comfy)

    captured_resolve = []
    monkeypatch.setattr(H3Queue, "start", lambda _queue, _pipeline, resolve: captured_resolve.append(resolve))

    with TestClient(app) as client:
        gpt.configure(app, "http")
        runtime_environment = app.state.runtime_environment
        prefix = PREFIX + "FORMAL_48G_"
        runtime_environment.update({
            prefix + "ENABLED": "1", prefix + "ACTOR": alice["id"], prefix + "PROJECT": "p",
            prefix + "INSTANCE": "gpu-1", PREFIX + "WARM_IDLE_SEC": "0", PREFIX + "PROFILE": str(PROFILE),
        }, remove_keys=(), persist=lambda *_: None)
        headers = {"Authorization": "Bearer " + platform.login("alice", "a" * 12)["access_token"]}
        resolve, = captured_resolve

        # --- Image preview and explicit confirmation with platform credits ---
        platform.set_media_pricing(admin, "mulerouter", "gpt-image-2", "image", 30, "phase1-2026.12")
        platform.grant_credits(admin, alice["id"], 100, "phase1-trial", "phase1-grant")
        image_body = gpt.raw(client_request_id="phase1-image-1", batch_size=2)
        preview = client.post("/projects/p/asset_image_requests/preview", headers=headers, json=image_body)
        assert preview.status_code == 200, preview.text
        quote = preview.json()
        assert quote["can_confirm"] is True and quote["billing_source"] == "platform_credits"
        assert quote["platform_credits"]["estimated_credits"] == 60
        assert quote["platform_credits"]["pricing_version"] == "phase1-2026.12"
        assert platform.credit_balance(alice)["available_credits"] == 100
        assert not transport["calls"] and not runtime.read_committed_script("p").asset_image_requests

        gpt.queue_images(transport, "http", count=2)
        confirmed = gpt.raw(
            client_request_id="phase1-image-1", batch_size=2,
            preview_guard=quote["preview_guard"], expected_pricing_version=quote["pricing_version"],
        )
        accepted = client.post("/projects/p/asset_image_requests", headers=headers, json=confirmed)
        assert accepted.status_code == 200, accepted.text
        saved = runtime.read_committed_script("p").asset_image_requests[0]
        assert (saved.platform_billing.reserved_units, saved.platform_billing.settled_units,
                saved.platform_billing.status) == (2, 2, "settled")
        assert platform.credit_balance(alice)["available_credits"] == 40
        assert len(transport["calls"]) == 6
        assert sum(request.method == "POST" for request, _ in transport["calls"]) == 2
        calls_after_image = len(transport["calls"])
        ledger_after_image = platform.credit_ledger(alice)

        # A refresh reads the same persisted receipt and billing reconciliation is idempotent.
        center = client.get("/projects/p/task_center", headers=headers)
        assert center.status_code == 200, center.text
        task_data = center.json()
        assert task_data["schema_version"] == 1
        image_task = task_data["image_requests"][0]
        assert image_task["status"] == "completed"
        assert image_task["billing"]["reserved_units"] == 2
        assert image_task["billing"]["settled_units"] == 2
        assert image_task["billing"]["settlement_delta_units"] == 0
        output_ref = image_task["members"][0]["output_ref"]
        assert (runtime.data_dir / output_ref).is_file()

        retained = runtime.get_script("p").asset_image_requests[0]
        retained.platform_billing = retained.platform_billing.model_copy(
            update={"status": "reserved", "settled_units": None})
        runtime._commit_storage("projects.json")
        reconciled = client.post("/projects/p/asset_image_requests", headers=headers, json=confirmed)
        assert reconciled.status_code == 200, reconciled.text
        assert len(transport["calls"]) == calls_after_image
        assert platform.credit_balance(alice)["available_credits"] == 40
        assert platform.credit_ledger(alice) == ledger_after_image
        reconciled_task = client.get("/projects/p/task_center", headers=headers).json()["image_requests"][0]
        assert reconciled_task["billing"]["status"] == "settled"
        assert reconciled_task["billing"]["settled_units"] == 2
        assert reconciled_task["billing"]["settlement_delta_units"] == 0

        # --- Saved generated image becomes the H3 reference for three shots plus legacy evidence ---
        project = runtime.get_script("p")
        project.frames = [
            StoryboardFrame(id="f1", scene_id="", video_prompt="Shot one", rendered_image_url=output_ref, duration=5),
            StoryboardFrame(id="f2", scene_id="", video_prompt="Shot two", rendered_image_url=output_ref, duration=5),
            StoryboardFrame(id="f3", scene_id="", video_prompt="Shot three", rendered_image_url=output_ref, duration=5),
            StoryboardFrame(id="f4", scene_id="", video_prompt="Legacy shot", rendered_image_url=output_ref,
                            duration=5, selected_video_id="legacy-f4", video_url="video/legacy-f4.mp4"),
        ]
        project.video_tasks = [VideoTask(
            id="legacy-f4", project_id="p", frame_id="f4", image_url="", prompt="Legacy shot",
            status="completed", video_url="video/legacy-f4.mp4", duration=5, resolution="768p",
            model="xiangongyun-h3-r2v", generation_mode="r2v", reference_image_urls=[output_ref],
        )]
        runtime._commit_storage("projects.json")

        h3_items = [
            dict(frame_id=fid, duration=5, resolution="768p", generation_mode="r2v")
            for fid in ("f1", "f2", "f3")
        ]
        h3_preview = client.post("/projects/p/xiangongyun/batch_preview", headers=headers, json={
            "model": "xiangongyun-h3-r2v", "auto_shutdown": True, "items": h3_items,
        })
        assert h3_preview.status_code == 200, h3_preview.text
        h3_preview_data = h3_preview.json()
        assert h3_preview_data["can_submit"] is True, h3_preview_data
        assert (h3_preview_data["selected_generate_count"], h3_preview_data["selected_reuse_count"]) == (3, 0)

        legacy_preview = client.post("/projects/p/xiangongyun/batch_preview", headers=headers, json={
            "model": "xiangongyun-h3-r2v", "auto_shutdown": True, "items": [h3_items[0] | {"frame_id": "f4"}],
        })
        assert legacy_preview.status_code == 200, legacy_preview.text
        legacy_row = legacy_preview.json()["items"][0]
        assert legacy_row["reusable"] is False and legacy_row["reuse_evidence"] == "missing"
        assert legacy_row["will_generate"] is True and legacy_row["reuse_candidate_task_id"] == "legacy-f4"
        assert legacy_row["reuse_candidate_video_url"] == "video/legacy-f4.mp4"
        assert any(item["code"] == "reuse_evidence_missing" for item in legacy_row["warnings"])
        first_submit = client.post("/projects/p/xiangongyun/batch_generate", headers=headers, json={
            "client_request_id": "phase1-batch-1", "auto_shutdown": True, "items": h3_items,
        })
        assert first_submit.status_code == 200, first_submit.text

        queue = app.state.h3_queue
        batch1 = queue.active("p", alice["id"])["batch_id"]
        queued = client.get("/projects/p/task_center", headers=headers).json()
        queued_batch = next(item for item in queued["h3_batches"] if item["batch_id"] == batch1)
        assert queued_batch["generation_state"] == "queued"
        assert queued_batch["stage_timings"]["queued_at"] is not None
        assert queued_batch["stage_timings"]["released_at"] is None

        for _ in range(3):
            queue.tick(runtime, resolve)
            if queue.get(batch1)["phase"] in {"observing_release", "done"}:
                break
        row1 = queue.get(batch1)
        assert calls == ["boot", "prompt", "prompt", "prompt", "release"], row1
        assert row1["completed_count"] == 3 and row1["status"] == "completed"
        assert row1["release_status"] == "release_requested"
        assert instance["status"] == "shutdown_backing_up"

        center = client.get("/projects/p/task_center", headers=headers).json()
        generated_batch = next(item for item in center["h3_batches"] if item["batch_id"] == batch1)
        assert generated_batch["generation_completed"] is True
        assert generated_batch["generation_state"] == "completed"
        assert generated_batch["release_settled"] is False and generated_batch["in_flight"] is True
        assert generated_batch["stage_timings"]["released_at"] is None
        assert all(generated_batch["stage_timings"][key] is not None for key in
                   ("queued_at", "started_at", "inference_at", "validated_at", "release_started_at"))

        first_tasks = {task.id: task for task in runtime.read_committed_script("p").video_tasks}
        old_selected = {}
        for fid, tid in zip(("f1", "f2", "f3"), row1["task_ids"]):
            task = first_tasks[tid]
            assert task.frame_id == fid and task.status == "completed"
            assert (runtime.data_dir / task.video_url).read_bytes() == first_mp4
            metadata = probe_media_file(runtime.data_dir / task.video_url, "video")
            assert (metadata.width, metadata.height, metadata.stream_duration) == (1344, 768, 5.0)
            selected = client.post(f"/projects/p/frames/{fid}/select_video", headers=headers,
                                   json={"video_id": tid})
            assert selected.status_code == 200, selected.text
            old_selected[fid] = tid
        old_selected["f4"] = "legacy-f4"

        # --- Stop admission while release is pending, reopen durable queue, reconcile release ---
        runtime_environment.update({prefix + "ENABLED": "0"}, remove_keys=(), persist=lambda *_: None)
        stopped = client.post("/projects/p/xiangongyun/batch_generate", headers=headers, json={
            "client_request_id": "phase1-stopped", "auto_shutdown": True, "items": [h3_items[0]],
        })
        assert stopped.status_code == 409 and "停接" in stopped.json()["detail"]
        queue = app.state.h3_queue = H3Queue(queue.path)
        queue.tick(runtime, resolve)
        assert queue.get(batch1)["release_status"] == "release_requested"
        assert calls == ["boot", "prompt", "prompt", "prompt", "release"]
        instance["status"] = "shutdown"
        queue.tick(runtime, resolve)
        released1 = queue.get(batch1)
        assert (released1["phase"], released1["release_status"]) == ("done", "released")
        assert released1["timings"]["released"] >= released1["timings"]["release_started"]
        assert provider.get_instance("gpu-1")["status"] == "shutdown"
        batch_readback = client.get(f"/projects/p/xiangongyun/batch/{batch1}", headers=headers)
        assert batch_readback.status_code == 200 and batch_readback.json()["release_status"] == "released"
        settled_batch = next(
            item for item in client.get("/projects/p/task_center", headers=headers).json()["h3_batches"]
            if item["batch_id"] == batch1)
        assert settled_batch["release_settled"] is True and settled_batch["in_flight"] is False
        assert isinstance(settled_batch["stage_timings"]["released_at"], float)

        # Re-enabling admission permits a one-shot retake with a new request key.
        runtime_environment.update({prefix + "ENABLED": "1"}, remove_keys=(), persist=lambda *_: None)
        retake_preview = client.post("/projects/p/xiangongyun/batch_preview", headers=headers, json={
            "model": "xiangongyun-h3-r2v", "auto_shutdown": True, "items": h3_items,
            "regenerate_frame_ids": ["f2"],
        })
        assert retake_preview.status_code == 200, retake_preview.text
        retake_data = retake_preview.json()
        assert retake_data["can_submit"] is True
        assert (retake_data["selected_generate_count"], retake_data["selected_reuse_count"]) == (1, 2)
        retake_rows = {row["frame_id"]: row for row in retake_data["items"]}
        assert retake_rows["f1"]["will_generate"] is False and retake_rows["f1"]["reuse_task_id"] == old_selected["f1"]
        assert retake_rows["f3"]["will_generate"] is False and retake_rows["f3"]["reuse_task_id"] == old_selected["f3"]
        assert retake_rows["f2"]["will_generate"] is True and retake_rows["f2"]["regenerate"] is True

        retake = client.post("/projects/p/xiangongyun/batch_generate", headers=headers, json={
            "client_request_id": "phase1-batch-2", "auto_shutdown": True, "items": [h3_items[1]],
        })
        assert retake.status_code == 200, retake.text
        batch2 = retake.json()["batch_id"]
        row2 = queue.get(batch2)
        assert len(row2["task_ids"]) == 1 and len(runtime.read_committed_script("p").video_tasks) == 5
        after_admission = runtime.read_committed_script("p")
        assert {frame.id: frame.selected_video_id for frame in after_admission.frames} == old_selected

        queue.tick(runtime, resolve)
        assert calls == ["boot", "prompt", "prompt", "prompt", "release", "boot", "prompt", "release"]
        assert queue.get(batch2)["release_status"] == "release_requested"
        instance["status"] = "shutdown"
        queue.tick(runtime, resolve)
        released2 = queue.get(batch2)
        assert (released2["phase"], released2["release_status"]) == ("done", "released")
        retake_task_id = row2["task_ids"][0]
        project = runtime.read_committed_script("p")
        retake_task = next(task for task in project.video_tasks if task.id == retake_task_id)
        assert retake_task.status == "completed" and retake_task.frame_id == "f2"
        assert (runtime.data_dir / retake_task.video_url).read_bytes() == retake_mp4
        retake_meta = probe_media_file(runtime.data_dir / retake_task.video_url, "video")
        assert (retake_meta.width, retake_meta.height, retake_meta.stream_duration) == (1344, 768, 5.0)
        assert {frame.id: frame.selected_video_id for frame in project.frames} == old_selected

        # --- Compare the new take, then switch back without any generation request ---
        switched = client.post("/projects/p/frames/f2/select_video", headers=headers,
                               json={"video_id": retake_task_id})
        assert switched.status_code == 200, switched.text
        snapshot = runtime.read_committed_script("p")
        f2 = next(frame for frame in snapshot.frames if frame.id == "f2")
        assert f2.selected_video_id == retake_task_id and f2.video_url == retake_task.video_url
        prompt_count = calls.count("prompt")
        tasks_count = len(snapshot.video_tasks)
        back = client.post("/projects/p/frames/f2/select_video", headers=headers,
                           json={"video_id": old_selected["f2"]})
        assert back.status_code == 200, back.text
        restored = runtime.read_committed_script("p")
        f2_old = next(task for task in restored.video_tasks if task.id == old_selected["f2"])
        f2_restored = next(frame for frame in restored.frames if frame.id == "f2")
        assert f2_restored.selected_video_id == old_selected["f2"]
        assert f2_restored.video_url == f2_old.video_url
        assert {frame.id: frame.selected_video_id for frame in restored.frames} == old_selected
        assert calls.count("prompt") == prompt_count == 4
        assert len(restored.video_tasks) == tasks_count == 5

        # --- Final readback and reconciliation ---
        final_center = client.get("/projects/p/task_center", headers=headers)
        assert final_center.status_code == 200, final_center.text
        final_data = final_center.json()
        assert [item["batch_id"] for item in final_data["h3_batches"]] == [batch2, batch1]
        for batch in final_data["h3_batches"]:
            assert batch["generation_state"] == "completed" and batch["generation_completed"] is True
            assert batch["release_status"] == "released" and batch["release_settled"] is True
            assert batch["in_flight"] is False
            assert all(isinstance(batch["stage_timings"][key], float) for key in
                       ("queued_at", "started_at", "inference_at", "validated_at",
                        "release_started_at", "released_at"))
        final_image = final_data["image_requests"][0]
        assert final_image["billing"]["reserved_units"] == 2
        assert final_image["billing"]["settled_units"] == 2
        assert final_image["billing"]["settlement_delta_units"] == 0
        assert platform.credit_balance(alice)["available_credits"] == 40
        assert platform.credit_ledger(alice) == ledger_after_image
        assert len(transport["calls"]) == 6
        assert calls == ["boot", "prompt", "prompt", "prompt", "release", "boot", "prompt", "release"]
        assert (first_mp4, retake_mp4) != (b"", b"")
        assert (old_selected["f1"], old_selected["f2"], old_selected["f3"]) == tuple(row1["task_ids"])
        assert f2_restored.selected_video_id == old_selected["f2"]
        assert [task.id for task in restored.video_tasks if task.id == "legacy-f4"] == ["legacy-f4"]
