"""Frozen HappyWan video request contract for the DashScope workspace gateway."""
from __future__ import annotations

import base64
import binascii
from collections import Counter
from typing import Mapping, Sequence

from .provider_tasks import PreparedMedia, ProviderBindingError, ProviderSubmission
from ..utils.media_probe import MediaProbeError, probe_frozen_image


HAPPYWAN_PROVIDER_MODELS = frozenset({"happywan", "happywan-prime"})
_FRAME_ROLES = {"first_frame", "last_frame"}
_REFERENCE_LIMITS = {"reference_image": 50, "reference_video": 10, "reference_audio": 10}
_TASKS = {"t2v": ("auto",), "i2v": ("auto",), "r2v": ("auto", "reference"), "v2v": ("edit", "extend")}
_RATIOS = ("adaptive", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16")
_IMAGE_MIMES = {"image/png", "image/jpeg", "image/webp", "image/bmp"}
_IMAGE_MAX_BYTES = 20 * 1024 * 1024


def validate_happywan_roles(mode: str, roles: Sequence[str], task: str = "auto") -> None:
    if task not in _TASKS.get(mode, ()):
        raise ProviderBindingError("HappyWan task type is incompatible with the generation mode")
    if mode == "t2v":
        if roles:
            raise ProviderBindingError("HappyWan text-to-video takes no media")
        return
    if mode == "i2v":
        if tuple(roles) not in (("first_frame",), ("last_frame",), ("first_frame", "last_frame")):
            raise ProviderBindingError("HappyWan image-to-video requires a first frame, last frame or both")
        return
    counts = Counter(roles)
    if not counts or any(count > _REFERENCE_LIMITS.get(role, 0) for role, count in counts.items()):
        raise ProviderBindingError("HappyWan reference media roles or counts are invalid")
    if mode == "v2v" and not counts["reference_video"]:
        raise ProviderBindingError("HappyWan editing and extension require a source video")
    if task == "extend" and set(counts) != {"reference_video"}:
        raise ProviderBindingError("HappyWan extension accepts only video references")


def validate_happywan_parameters(params: Mapping[str, object], *, mode: str, provider_model_id: str) -> None:
    if set(params) - {"resolution", "dynamic_range", "duration", "ratio", "audio", "watermark", "reference_task_type", "seed", "prompt_extend"}:
        raise ProviderBindingError("Unsupported HappyWan parameter")
    task = params.get("reference_task_type", "auto")
    if task not in _TASKS.get(mode, ()):
        raise ProviderBindingError("HappyWan task type is incompatible with the generation mode")
    duration = params.get("duration")
    if type(duration) is not int or not (duration == -1 or 2 <= duration <= 45):
        raise ProviderBindingError("Invalid HappyWan duration")
    ratio = params.get("ratio", "adaptive")
    resolution = params.get("resolution")
    dynamic_range = params.get("dynamic_range", "sdr")
    if dynamic_range not in ("sdr", "hdr"):
        raise ProviderBindingError("Invalid HappyWan dynamic range")
    if resolution == "4K":
        if provider_model_id != "happywan-prime":
            raise ProviderBindingError("Only HappyWan Prime supports 4K")
        if ratio not in (*_RATIOS, "UHD", "DCI"):
            raise ProviderBindingError("Invalid HappyWan 4K ratio")
        # The API maps 16:9 to the same UHD canvas as the explicit UHD alias.
        if mode == "i2v" and ratio in ("16:9", "UHD", "DCI"):
            raise ProviderBindingError("HappyWan image-to-video does not support UHD or DCI 4K")
    elif resolution not in ("480P", "720P", "1080P") or ratio not in _RATIOS or dynamic_range != "sdr":
        raise ProviderBindingError("Invalid HappyWan resolution, ratio or dynamic range")
    if mode == "v2v" and (ratio != "adaptive" or (task == "edit" and duration != -1)):
        raise ProviderBindingError("HappyWan editing requires auto duration and both video tasks require adaptive ratio")
    for key in ("watermark", "audio", "prompt_extend"):
        if key in params and type(params[key]) is not bool:
            raise ProviderBindingError("Invalid HappyWan boolean parameter")
    if "seed" in params and type(params["seed"]) is not int:
        raise ProviderBindingError("Invalid HappyWan seed")


def _validate_image(item: PreparedMedia) -> None:
    version = item.version
    prefix = f"data:{version.declared_media_type};base64,"
    if (version.declared_media_type not in _IMAGE_MIMES or version.size_bytes > _IMAGE_MAX_BYTES
            or item.transport_binding != "data_uri_sha256_v1" or not item.url.startswith(prefix)):
        raise ProviderBindingError("Unsupported HappyWan frozen image")
    encoded = item.url[len(prefix):]
    if len(encoded) != 4 * ((version.size_bytes + 2) // 3):
        raise ProviderBindingError("HappyWan image bytes do not match their version")
    try:
        metadata = probe_frozen_image(version, base64.b64decode(encoded, validate=True))
    except (MediaProbeError, binascii.Error, ValueError) as exc:
        raise ProviderBindingError("Invalid HappyWan frozen image") from exc
    _validate_dimensions(metadata.width, metadata.height, 8000)


def _validate_dimensions(width: int | None, height: int | None, max_side: int) -> None:
    if (not width or not height or not 240 <= width <= max_side or not 240 <= height <= max_side
            or max(width, height) > 8 * min(width, height)):
        raise ProviderBindingError("HappyWan media dimensions are outside supported limits")


def _av_duration(item: PreparedMedia, *, require_transport_ready: bool) -> float:
    version = item.version
    metadata = item.frozen_metadata
    if item.transport_binding == "dashscope_oss_sha256_v1":
        if not item.url.startswith("oss://"):
            raise ProviderBindingError("Invalid HappyWan temporary AV URL")
    elif require_transport_ready or item.transport_binding != "frozen_av_sha256_v1":
        raise ProviderBindingError("HappyWan AV requires verified bytes and a temporary upload before submit")
    if metadata is None or not 2 <= metadata.duration <= 45:
        raise ProviderBindingError("Invalid HappyWan AV duration")
    if version.role == "reference_video":
        if (version.declared_media_type not in ("video/mp4", "video/quicktime")
                or version.size_bytes > 100 * 1024 * 1024 or metadata.kind != "video"
                or metadata.fps is None or not 24 <= metadata.fps <= 60
                or metadata.video_codec not in ("h264", "hevc")):
            raise ProviderBindingError("Unsupported HappyWan reference video")
        for codec in metadata.audio_codecs:
            if codec not in ("aac", "mp3") and not (version.declared_media_type == "video/quicktime" and codec.startswith("pcm_")):
                raise ProviderBindingError("Unsupported HappyWan video audio codec")
        _validate_dimensions(metadata.width, metadata.height, 4096)
    elif (metadata.kind != "audio" or version.declared_media_type not in ("audio/wav", "audio/mpeg")
            or version.size_bytes > 15 * 1024 * 1024):
        raise ProviderBindingError("Unsupported HappyWan reference audio")
    return metadata.duration


def happywan_submission_payload(request: ProviderSubmission, *, require_transport_ready: bool) -> dict:
    intent = request.intent
    if (request.provider_model_id not in HAPPYWAN_PROVIDER_MODELS
            or intent.model_id != f"happywan/{request.provider_model_id}#video"
            or intent.catalog_mode != "video" or request.scope.gateway != "dashscope_workspace"):
        raise ProviderBindingError("Invalid HappyWan model or workspace binding")
    if not isinstance(intent.prompt, str) or len(intent.prompt) > 25000 or (not request.media and not intent.prompt.strip()):
        raise ProviderBindingError("Invalid HappyWan prompt")
    params = dict(intent.params)
    validate_happywan_parameters(params, mode=intent.mode, provider_model_id=request.provider_model_id)
    if params["resolution"] == "4K":
        params["output_format"] = "mp4"
    roles = [item.version.role for item in request.media]
    validate_happywan_roles(intent.mode, roles, params.get("reference_task_type", "auto"))

    next_ordinal = Counter()
    durations = Counter()
    media = []
    for item in request.media:
        role = item.version.role
        if item.version.ordinal != next_ordinal[role]:
            raise ProviderBindingError("HappyWan reference ordinals must be continuous within each role")
        next_ordinal[role] += 1
        if role in _FRAME_ROLES or role == "reference_image":
            _validate_image(item)
        else:
            durations[role] += _av_duration(item, require_transport_ready=require_transport_ready)
            if durations[role] > 45:
                raise ProviderBindingError("HappyWan reference video or audio duration exceeds 45 seconds")
        media.append({"type": role, "url": item.url})
    inputs = {"prompt": intent.prompt} if intent.prompt else {}
    if media:
        inputs["media"] = media
    return {"model": request.provider_model_id, "input": inputs, "parameters": params}
