"""HappyWan provider contracts use only frozen inputs and the original workspace."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from src.models.happywan_core_contract import (
    HAPPYWAN_PROVIDER_MODELS, happywan_submission_payload, validate_happywan_roles,
)
from src.models.provider_recovery import (
    build_accepted_provider_submission_and_record, observation_from_record, prepare_submission_transport,
    reconstruct_submission_from_record,
)
from src.models.provider_runtime import build_provider_runtime_for_admission
from src.models.provider_tasks import PreparedMedia, ProviderBindingError, ProviderHandle, ProviderSubmission
from src.models.wanx import WanxModel
from src.utils.generation_intent import GenerationIntent
from src.utils.json_storage import DirectoryWriterLock
from src.utils.media_probe import FrozenMediaMetadata
from src.utils.media_versions import freeze_media
from tests.test_provider_submit import Response
from tests.test_provider_upload import install_success_transport
from tests.test_wan3_av_preparation import WAN3_CREDENTIAL, WAN3_SCOPE, _wav_bytes, _version
from tests.test_wan3_provider_task import prepared_image


def request(mode="t2v", *, model="happywan", media=(), prompt="live action", **params):
    intent = GenerationIntent(model_id=f"happywan/{model}#video", catalog_mode="video", mode=mode,
                              prompt=prompt, params={"resolution": "1080P", "duration": -1, **params},
                              sources={}, request_fields=())
    return ProviderSubmission(intent=intent, scope=WAN3_SCOPE, credential_ref=WAN3_CREDENTIAL.credential_ref,
                              provider_model_id=model, media=tuple(media))


@pytest.mark.parametrize("model", sorted(HAPPYWAN_PROVIDER_MODELS))
def test_tail_only_payload_preserves_frozen_model_and_no_optional_defaults(model):
    image = prepared_image("last_frame")
    submission = request("i2v", model=model, media=[image], prompt="", duration=45)
    assert happywan_submission_payload(submission, require_transport_ready=True) == {
        "model": model, "input": {"media": [{"type": "last_frame", "url": image.url}]},
        "parameters": {"duration": 45, "resolution": "1080P"},
    }


def test_max_prompt_and_explicit_opt_ins():
    submission = request(prompt="万" * 25000, prompt_extend=False, seed=0)
    body = happywan_submission_payload(submission, require_transport_ready=False)
    assert len(body["input"]["prompt"]) == 25000
    assert body["parameters"]["seed"] == 0 and body["parameters"]["prompt_extend"] is False
    with pytest.raises(ProviderBindingError):
        WanxModel.validate_submission(request(prompt="万" * 25001))


@pytest.mark.parametrize("params", [
    {"duration": 46}, {"duration": 1}, {"seed": True}, {"prompt_extend": 1},
    {"negative_prompt": "no"}, {"return_last_frame": True}, {"output_format": "mov"},
    {"reference_task_type": "extend"}, {"resolution": "4K"}, {"ratio": "2:1"},
])
def test_invalid_parameter_does_not_reach_submit(params):
    with pytest.raises(ProviderBindingError):
        WanxModel.validate_submission(request(**params))


def test_reference_limits_and_role_groups():
    roles = ["reference_image"] * 50 + ["reference_video"] * 10 + ["reference_audio"] * 10
    validate_happywan_roles("r2v", roles, "reference")
    for extra in ("reference_image", "reference_video", "reference_audio", "first_frame"):
        with pytest.raises(ProviderBindingError):
            validate_happywan_roles("r2v", roles + [extra], "reference")
    with pytest.raises(ProviderBindingError):
        validate_happywan_roles("i2v", ["first_frame", "reference_image"])


def ref_video(*, ordinal=0, **updates):
    data = b"video fixture"
    meta = FrozenMediaMetadata("video", duration=20, width=256, height=256, fps=30,
                               video_codec="h264", audio_codecs=("aac",))
    return PreparedMedia.from_pending_av_bytes(_version(data, "reference_video", ordinal, "video/mp4"), data,
                                              probe=lambda *_: replace(meta, **updates))


@pytest.mark.parametrize("task,duration", [("edit", -1), ("extend", 45)])
def test_video_tasks_require_adaptive_and_verified_upload(task, duration):
    submission = request("v2v", media=[ref_video()], reference_task_type=task, duration=duration)
    WanxModel.validate_submission(submission)
    with pytest.raises(ProviderBindingError, match="upload"):
        happywan_submission_payload(submission, require_transport_ready=True)
    with pytest.raises(ProviderBindingError):
        WanxModel.validate_submission(request("v2v", media=[ref_video()], reference_task_type=task, ratio="1:1"))
    with pytest.raises(ProviderBindingError):
        WanxModel.validate_submission(request("v2v", media=[ref_video()], reference_task_type="edit", duration=6))
    with pytest.raises(ProviderBindingError):
        WanxModel.validate_submission(request("v2v", media=[ref_video(), prepared_image("reference_image")],
                                              reference_task_type="extend"))


@pytest.mark.parametrize("updates", [
    {"fps": 23.97}, {"fps": 61}, {"duration": 1.5}, {"duration": 46}, {"width": 4200},
    {"video_codec": "av1"}, {"audio_codecs": ("pcm_s16le",)},
])
def test_video_probe_constraints(updates):
    with pytest.raises(ProviderBindingError):
        WanxModel.validate_submission(request("r2v", media=[ref_video(**updates)]))


def test_cumulative_duration_and_per_role_numbering():
    for second in (ref_video(ordinal=1, duration=26), ref_video(ordinal=2, duration=25)):
        with pytest.raises(ProviderBindingError):
            WanxModel.validate_submission(request("r2v", media=[ref_video(), second]))
    WanxModel.validate_submission(request("r2v", media=[ref_video(), ref_video(ordinal=1, duration=25)]))


@pytest.mark.parametrize("model", sorted(HAPPYWAN_PROVIDER_MODELS))
def test_frozen_request_recovery_upload_submit_and_query_old_task(tmp_path, monkeypatch, model):
    env = SimpleNamespace(snapshot=lambda: {
        "DASHSCOPE_BASE_URL": WAN3_SCOPE.base_url, "DASHSCOPE_WORKSPACE_ID": WAN3_SCOPE.workspace_id,
        "DASHSCOPE_REGION": WAN3_SCOPE.region, "DASHSCOPE_API_KEY": "test-only",
    })
    runtime = build_provider_runtime_for_admission(env, output_root=tmp_path, provider_model_id=model,
                                                  gateway="dashscope_workspace").runtime
    assert runtime.scope == WAN3_SCOPE
    assert build_provider_runtime_for_admission(env, output_root=tmp_path, provider_model_id=model,
                                               gateway="dashscope").runtime is None
    source = tmp_path / "uploads" / "voice.wav"
    source.parent.mkdir()
    audio = _wav_bytes(seconds=2)
    source.write_bytes(audio)
    with DirectoryWriterLock(tmp_path).acquire() as lease:
        version = freeze_media("uploads/voice.wav", role="reference_audio", ordinal=0,
                               max_bytes=len(audio), output_root=tmp_path, writer_lock=lease)
    submission = request("r2v", model=model, media=[PreparedMedia.from_pending_av_bytes(version, audio)],
                         reference_task_type="reference")
    _, record = build_accepted_provider_submission_and_record(
        submission.intent, media=submission.media, provider_model_id=model,
        scope=WAN3_SCOPE, credential_ref=WAN3_CREDENTIAL.credential_ref, attempt_id="original-attempt",
    )
    source.unlink()
    reconstructed = reconstruct_submission_from_record(record, output_root=tmp_path)
    http = install_success_transport(monkeypatch)
    ready = prepare_submission_transport(reconstructed, WAN3_CREDENTIAL)
    assert ready.media[0].version == version
    assert http["gets"][0][1]["params"]["model"] == model
    assert len(http["posts"]) == 1
    posts, gets, receipts = [], [], []

    def post(url, **options):
        posts.append((url, options))
        return Response({"request_id": "submit-1", "output": {"task_id": "task-1"}})

    def get(url, **options):
        gets.append(url)
        return Response({"request_id": "poll-1", "usage": {"input_video_duration": 0.0, "output_video_duration": 2.5,
                                                             "SR": 1080, "dynamic_range": "sdr", "ratio": "1259:540"},
                         "output": {"task_id": "task-1", "task_status": "SUCCEEDED",
                                                            "video_url": "https://example.org/video.mp4"}})

    monkeypatch.setattr("src.models.wanx.requests.post", post)
    monkeypatch.setattr("src.models.wanx.requests.get", get)
    runtime.provider.submit(ready, credential=WAN3_CREDENTIAL, on_submitted=receipts.append)
    monkeypatch.setenv("DASHSCOPE_BASE_URL", "https://different.invalid")
    receipt = ProviderHandle.from_dict(receipts[0].to_dict())
    observation = WanxModel({}).query(receipt, credential=WAN3_CREDENTIAL)
    assert observation.video_url == "https://example.org/video.mp4"
    assert receipt.request_id == "submit-1" and observation.request_id == "poll-1"
    stored = record.model_copy(update={"handle": receipt.to_dict(), "observation": observation.to_dict()})
    reread = observation_from_record(type(stored).model_validate_json(stored.model_dump_json()))
    assert reread.usage.to_dict() == {"input_video_duration": 0.0, "output_video_duration": 2.5,
                                      "SR": 1080, "dynamic_range": "sdr", "ratio": "1259:540"}
    legacy = {k: v for k, v in observation.to_dict().items() if k != "usage"}
    assert observation_from_record(stored.model_copy(update={"observation": legacy})).to_dict() == legacy
    assert gets == [WAN3_SCOPE.base_url + "/api/v1/tasks/task-1"]
    assert len(posts) == len(receipts) == 1
    assert posts[0][0] == WAN3_SCOPE.base_url + "/api/v1/services/aigc/video-generation/video-synthesis"
    assert posts[0][1]["headers"]["X-DashScope-OssResourceResolve"] == "enable"
    assert posts[0][1]["json"]["input"]["media"] == [{"type": "reference_audio", "url": ready.media[0].url}]


@pytest.mark.parametrize("model", sorted(HAPPYWAN_PROVIDER_MODELS))
def test_catalog_normalizer_keeps_opt_ins_absent_and_records_explicit_task(model):
    from src.utils.generation_intent import normalize_generation_intent

    fields = {"duration", "resolution", "ratio", "seed", "prompt_extend", "reference_task_type"}
    defaults = normalize_generation_intent(
        {"mode": "i2v", "model_id": model, "prompt": ""},
        allowed_modes={"i2v"}, allowed_parameters=fields,
    )
    assert defaults.params == {"resolution": "1080P", "ratio": "adaptive", "duration": -1}
    intent = normalize_generation_intent(
        {"mode": "v2v", "model_id": model, "prompt": "extend", "params": {
            "reference_task_type": "extend", "duration": 45, "seed": 0, "prompt_extend": False,
        }}, allowed_modes={"v2v"}, allowed_parameters=fields,
    )
    assert intent.model_id == f"happywan/{model}#video"
    assert intent.sources["params.reference_task_type"] == "request"
    assert intent.params["prompt_extend"] is False



@pytest.mark.parametrize("model,usage,expected", [
    ("happywan-prime", {"SR": 2160, "dynamic_range": "hdr", "ratio": "1259:540"},
     {"SR": 2160, "dynamic_range": "hdr", "ratio": "1259:540"}),
    ("happywan-prime", {"SR": "4K", "dynamic_range": "HDR", "ratio": "adaptive"}, None),
    ("happywan", {"duration": 2, "input_video_duration": -1, "output_video_duration": True}, None),
    ("happywan-prime", {"output_video_duration": 2.04167, "input_video_duration": "2.0"},
     {"output_video_duration": 2.04167}),
    ("wan3.0-video", {"output_video_duration": 2.0, "input_video_duration": 0.0}, None),
])
def test_usage_is_optional_measured_data_scoped_to_happywan(monkeypatch, model, usage, expected):
    from src.models.provider_tasks import QueryCapability

    handle = ProviderHandle(model, "receipt-1", WAN3_SCOPE, WAN3_CREDENTIAL.credential_ref,
                            query_capability=QueryCapability.BY_TASK_ID)
    payload = {"output": {"task_id": "receipt-1", "task_status": "SUCCEEDED",
                          "video_url": "https://example.org/video.mp4"}, "usage": usage}
    monkeypatch.setattr("src.models.wanx.requests.get", lambda *args, **kwargs: Response(payload))
    result = WanxModel({}).query(handle, credential=WAN3_CREDENTIAL).to_dict()
    if expected is None:
        assert "usage" not in result
    else:
        assert result["usage"] == expected


@pytest.mark.parametrize("ratio,dynamic_range", [("DCI", "hdr"), ("UHD", "sdr"), ("16:9", "hdr"), ("adaptive", "sdr")])
def test_prime_4k_real_submit_payload_and_frozen_intent(monkeypatch, ratio, dynamic_range):
    body = request(model="happywan-prime", resolution="4K", ratio=ratio, dynamic_range=dynamic_range)
    posts = []

    def post(url, **options):
        posts.append(options["json"])
        return Response({"request_id": "submit-4k", "output": {"task_id": "task-4k"}})

    monkeypatch.setattr("src.models.wanx.requests.post", post)
    WanxModel({}).submit(body, credential=WAN3_CREDENTIAL, on_submitted=lambda _: None)
    assert posts == [{"model": "happywan-prime", "input": {"prompt": "live action"},
                      "parameters": {"resolution": "4K", "duration": -1, "output_format": "mp4",
                                     "dynamic_range": dynamic_range, "ratio": ratio}}]
    assert "output_format" not in body.intent.params


@pytest.mark.parametrize("params", [
    {"dynamic_range": "hdr"}, {"dynamic_range": "HDR", "resolution": "4K"},
    {"ratio": "UHD"}, {"ratio": "DCI"}, {"resolution": "4K", "output_format": "mov"},
])
def test_prime_rejects_invalid_combinations(params):
    with pytest.raises(ProviderBindingError):
        WanxModel.validate_submission(request(model="happywan-prime", **params))


@pytest.mark.parametrize("ratio", ["16:9", "UHD", "DCI"])
def test_4k_frames_reject_cinema_ratios_but_allow_adaptive(ratio):
    def frames(output_ratio):
        return request("i2v", model="happywan-prime", media=[prepared_image("first_frame")],
                       resolution="4K", dynamic_range="hdr", ratio=output_ratio)

    with pytest.raises(ProviderBindingError):
        WanxModel.validate_submission(frames(ratio))
    WanxModel.validate_submission(frames("adaptive"))
    WanxModel.validate_submission(request("r2v", model="happywan-prime", media=[prepared_image("reference_image")],
                                          resolution="4K", dynamic_range="hdr", ratio=ratio))


@pytest.mark.parametrize("task", ["edit", "extend"])
def test_prime_4k_video_operation_keeps_source_and_auto_ratio(task):
    submission = request("v2v", model="happywan-prime", media=[ref_video()], reference_task_type=task,
                         resolution="4K", dynamic_range="hdr", ratio="adaptive")
    payload = happywan_submission_payload(submission, require_transport_ready=False)
    assert payload["input"]["media"][0]["type"] == "reference_video"
    assert payload["parameters"] == {"resolution": "4K", "output_format": "mp4", "dynamic_range": "hdr",
                                     "reference_task_type": task, "ratio": "adaptive", "duration": -1}
    with pytest.raises(ProviderBindingError):
        WanxModel.validate_submission(request("v2v", model="happywan-prime", media=[ref_video()],
                                              reference_task_type=task, resolution="4K", ratio="DCI"))
