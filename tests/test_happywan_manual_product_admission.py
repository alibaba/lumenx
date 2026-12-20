"""HappyWan manual product admission uses frozen media, exact intent, and replayable receipts."""
import json
import subprocess

import pytest
from pydantic import ValidationError

from src.apps.atelier.generation_commands import ManualOrderedVideoCandidateBatchCommand
from src.apps.atelier.generation_draft import OrderedGenerationDraftCommand
from src.apps.atelier.models import AtelierProject
from src.apps.comic_gen.models import Script
from src.models.provider_tasks import ProviderTaskStatus
from tests.test_atelier_ordered_generation_admission import command, image, owner
from tests.test_provider_upload import install_success_transport
from tests.test_provider_video_entry import URL
from tests.test_studio_legacy_wan3_video_guard import _legacy_payload
from tests.test_studio_ordered_provider_entry import entry, payload
from tests.test_studio_provider_recovery_dispatcher import _dispatcher


@pytest.mark.parametrize("model", ["happywan", "happywan-prime"])
def test_studio_tail_only_receipt_replay_and_omitted_extension(entry, model):
    runtime, client, scheduled, provider, _ = entry
    body = payload(model=f"happywan/{model}#video", generation_mode="i2v", last_frame_url="uploads/last.png")
    for key in ("prompt", "seed", "prompt_extend"):
        body.pop(key)
    response = client.post(URL, json=body)
    assert response.status_code == 200, response.text
    saved = Script.model_validate(runtime.read_committed_script("p").model_dump())
    task, = saved.video_tasks
    assert task.model == model and task.prompt == ""
    assert task.prompt_extend is None and task.seed is None
    assert [m["role"] for m in task.provider_execution.media] == ["last_frame"]
    assert "prompt_extend" not in task.provider_execution.intent["params"]
    (runtime.data_dir / "uploads/last.png").unlink()
    replay = client.post(URL, json=body)
    assert replay.status_code == 200 and replay.json()["replayed"] is True
    assert len(scheduled) == 1
    # Explicit continuation uses the committed workspace binding and frozen bytes.
    record = task.provider_execution
    identity = {"expected_attempt_id": record.attempt_id, "expected_fingerprint": record.fingerprint}
    url = f"{URL}/{task.id}/continue"
    continued = client.post(url, json=identity)
    assert continued.status_code == 200, continued.text
    assert provider.submits[0][0].media[0].version.role == "last_frame"
    assert client.post(url, json=identity).status_code == 409 and len(provider.submits) == 1


def _video_operation(runtime, task_type, duration):
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=240x240:d=2:r=24",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(runtime.data_dir / "uploads/base.mp4")], check=True)
    return payload(model="happywan", generation_mode="v2v", reference_video_urls=["uploads/base.mp4"],
                   reference_task_type=task_type, ratio="adaptive", duration=duration)


@pytest.mark.parametrize("task_type,duration", [("edit", -1), ("extend", 4)])
def test_studio_video_operation_receipt_and_same_id_conflict(entry, task_type, duration):
    runtime, client, scheduled, _, _ = entry
    body = _video_operation(runtime, task_type, duration)
    response = client.post(URL, json=body)
    assert response.status_code == 200, response.text
    task, = runtime.read_committed_script("p").video_tasks
    assert task.reference_task_type == task_type and task.prompt_extend is False and task.seed == 0
    assert task.provider_execution.intent["params"]["reference_task_type"] == task_type
    assert task.provider_execution.media[0]["role"] == "reference_video"
    assert client.post(URL, json={**body, "seed": 1}).status_code == 409
    assert len(scheduled) == 1


def test_recovered_studio_extension_only_becomes_a_take_after_manual_selection(entry, monkeypatch):
    install_success_transport(monkeypatch)
    runtime, client, scheduled, provider, _ = entry
    response = client.post(URL, json=_video_operation(runtime, "extend", 2))
    assert response.status_code == 200, response.text
    task_id, = response.json()["task_ids"]
    (submit, args), = scheduled
    submit(*args)
    provider.query_status = ProviderTaskStatus.SUCCEEDED
    provider.query_raw_status = "SUCCEEDED"
    provider.query_video_url = "https://media.example.invalid/extension.mp4"
    provider.fetch_bytes = (runtime.data_dir / "uploads/base.mp4").read_bytes()
    dispatcher = _dispatcher(runtime)
    assert dispatcher.run_once() == ("queried", "p", task_id)
    assert dispatcher.run_once() == ("fetched", "p", task_id)

    auto = client.post("/projects/p/frames/frame/auto_select_latest_video")
    assert auto.status_code == 200, auto.text
    assert auto.json()["video_tasks"][0]["reference_task_type"] == "extend"
    assert auto.json()["frames"][0]["selected_video_id"] is None
    saved = Script.model_validate(json.loads((runtime.data_dir / "projects.json").read_text())["p"])
    with pytest.raises(ValueError, match="no completed video selected"):
        runtime._merge_input_paths(saved)
    manual = client.post("/projects/p/frames/frame/select_video", json={"video_id": task_id})
    assert manual.status_code == 200, manual.text
    assert runtime._merge_input_paths(runtime.read_committed_script("p")) == [
        str(runtime.data_dir / saved.video_tasks[0].video_url),
    ]
    assert len(provider.submits) == 1


@pytest.mark.parametrize("model", ["happywan", "happywan/happywan-prime#video"])
def test_studio_legacy_route_does_not_fall_back_to_other_model(entry, model):
    runtime, client, scheduled, _, _ = entry
    response = client.post("/projects/p/video_tasks", json=_legacy_payload(model=model, generation_mode="r2v"))
    assert response.status_code == 400 and "ordered-media" in response.text
    assert not runtime.read_committed_script("p").video_tasks and not scheduled


def test_atelier_tail_only_preserves_source_and_receipt(owner):
    service, store, bindings, root = owner
    wire = command(model_id="happywan/happywan-prime#video", mode="i2v",
                   media=[image("last_frame", "last")], params={"seed": 0, "prompt_extend": False}).model_dump()
    wire.pop("prompt")
    request = ManualOrderedVideoCandidateBatchCommand.model_validate(wire)
    ack = service.admit("p", "video", request)
    attempt, = AtelierProject.model_validate(store.get_project("p").model_dump()).generation_attempts
    assert attempt.input_media[0].role == "last_frame"
    assert attempt.provider_execution.intent["params"]["prompt_extend"] is False
    (root / "uploads/last.png").unlink()
    replay = service.admit("p", "video", request.model_copy(update={"expected_revision": 100}))
    assert replay.replayed and replay.receipt == ack.receipt and len(bindings) == 1


def test_atelier_video_operation_draft_preserves_explicit_choices():
    draft = OrderedGenerationDraftCommand(
        expected_revision=0, contract_version="ordered-media-v1", mode="v2v",
        model_id="happywan/happywan#video", prompt="", media=[], batch_size=1,
        params={"reference_task_type": "extend", "duration": 45},
    )
    assert draft.draft_payload()["params"] == {"reference_task_type": "extend", "duration": 45}
    with pytest.raises(ValidationError):
        OrderedGenerationDraftCommand.model_validate({**draft.model_dump(), "model_id": "wan/wan3.0-video#video"})
    with pytest.raises(ValidationError):
        command(model_id=draft.model_id, mode="v2v", media=[image("reference_image")], params=draft.params)


@pytest.mark.parametrize("task_type", ["edit", "extend"])
def test_atelier_v2v_reopens_with_exact_operation_and_frozen_source(owner, task_type):
    from src.apps.atelier.models import AtelierNode
    from src.apps.atelier.storage import AtelierStorage
    from src.models.provider_recovery import reconstruct_submission_from_record

    service, store, _, root = owner
    source = root / "uploads/source.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=240x240:d=2:r=24",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(source)], check=True)

    def attach(project):
        project.nodes.append(AtelierNode(id="base", project_id="p", type="video", media_urls=["uploads/source.mp4"]))
        next(node for node in project.nodes if node.id == "video").data["reference_node_ids"].append("base")

    store.apply_project_command("p", expected_revision=0, command=attach)
    request = command(model_id="happywan/happywan#video", mode="v2v", expected_revision=1,
                      media=[{"role": "reference_video", "ordinal": 0, "node_id": "base", "media_url": "uploads/source.mp4"}],
                      params={"reference_task_type": task_type})
    ack = service.admit("p", "video", request)
    record = ack.attempt.provider_execution
    assert record.intent["params"]["reference_task_type"] == task_type
    assert "prompt_extend" not in record.intent["params"] and "seed" not in record.intent["params"]
    source.unlink()
    store.close()
    reopened = AtelierStorage(root)
    try:
        saved, = reopened.get_project("p").generation_attempts
        assert saved.provider_execution == record
        restored = reconstruct_submission_from_record(saved.provider_execution, output_root=root)
        assert restored.media[0].version.role == "reference_video"
    finally:
        reopened.close()


def test_studio_prime_4k_frozen_and_replay_conflicts(entry):
    runtime, client, scheduled, _, _ = entry
    body = payload(model="happywan-prime", resolution="4K", dynamic_range="hdr", ratio="DCI")
    response = client.post(URL, json=body)
    assert response.status_code == 200, response.text
    task, = Script.model_validate(runtime.read_committed_script("p").model_dump()).video_tasks
    assert task.dynamic_range == "hdr" and task.resolution == "4K"
    assert task.provider_execution.intent["params"]["dynamic_range"] == "hdr"
    assert client.post(URL, json=body).status_code == 200
    assert client.post(URL, json={**body, "dynamic_range": "sdr"}).status_code == 409
    assert len(scheduled) == 1


@pytest.mark.parametrize("params", [
    {"model": "happywan", "resolution": "4K"},
    {"model": "happywan-prime", "dynamic_range": "hdr"},
    {"model": "wan3.0-video", "dynamic_range": "sdr"},
    {"model": "happywan-prime", "resolution": "4K", "generation_mode": "i2v", "image_url": "uploads/source.png"},
])
def test_studio_invalid_prime_choices_not_scheduled(entry, params):
    runtime, client, scheduled, _, _ = entry
    response = client.post(URL, json=payload(**params))
    assert response.status_code in (400, 422), response.text
    assert not runtime.read_committed_script("p").video_tasks and not scheduled


def test_atelier_prime_4k_draft_to_frozen_intent(owner):
    service, store, _, root = owner
    params = {"resolution": "4K", "ratio": "UHD", "dynamic_range": "hdr"}
    request = command(model_id="happywan/happywan-prime#video", params=params)
    draft = OrderedGenerationDraftCommand(
        expected_revision=0, contract_version="ordered-media-v1", mode="t2v", model_id=request.model_id,
        prompt=request.prompt, media=[], batch_size=1, params=params,
    )
    assert draft.draft_payload()["params"] == params
    ack = service.admit("p", "video", request)
    assert ack.attempt.provider_execution.intent["params"] == {**params, "duration": -1, "audio": True, "watermark": False}
    with pytest.raises(ValidationError):
        command(params={"dynamic_range": "sdr"})
