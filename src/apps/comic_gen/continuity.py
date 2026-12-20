"""Read-only shot continuity views and local media specification review.

Continuity links are author-owned records between adjacent storyboard shots.
Their asset bindings are snapshots; reordering, scene changes and asset version
changes are reported for manual review instead of silently deleting links or
starting paid generation.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit

from .models import (
    AssetUnit,
    Character,
    ContinuityAssetBinding,
    ImageAsset,
    Prop,
    Scene,
    Script,
    ShotContinuityLink,
    StoryboardFrame,
)

MEDIA_DURATION_TOLERANCE_SECONDS = 0.5
_RESOLUTION_RE = re.compile(r"^(\d+)\s*[xX×]\s*(\d+)$")


class ContinuityValidationError(ValueError):
    """A continuity command violates an authoring rule; storage stays usable."""

    def __init__(self, message: str, *, code: str = "continuity_invalid", status_code: int = 422):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def _unit_identity(unit: AssetUnit | None) -> dict[str, Any] | None:
    if unit is None:
        return None
    selected = unit.selected_image_id
    if not selected:
        return None
    url = next((variant.url for variant in unit.image_variants if variant.id == selected), None)
    return {"selected_image_id": selected, "url": url}


def _image_asset_identity(asset: ImageAsset | None) -> dict[str, Any] | None:
    if asset is None or not asset.selected_id:
        return None
    url = next((variant.url for variant in asset.variants if variant.id == asset.selected_id), None)
    return {"selected_id": asset.selected_id, "url": url}


def asset_version(asset: Character | Scene | Prop) -> str:
    """Fingerprint the currently selected references of one project asset."""
    if isinstance(asset, Character):
        payload: dict[str, Any] = {
            "kind": "character",
            "id": asset.id,
            "reference_sheet": _unit_identity(asset.reference_sheet),
            "full_body": _unit_identity(asset.full_body),
            "full_body_asset": _image_asset_identity(asset.full_body_asset),
            "three_views": _unit_identity(asset.three_views),
            "three_view_asset": _image_asset_identity(asset.three_view_asset),
            "head_shot": _unit_identity(asset.head_shot),
            "headshot_asset": _image_asset_identity(asset.headshot_asset),
            "legacy_urls": [
                asset.full_body_image_url or "",
                asset.three_view_image_url or "",
                asset.headshot_image_url or "",
                asset.image_url or "",
                asset.avatar_url or "",
            ],
        }
    elif isinstance(asset, Scene):
        payload = {
            "kind": "scene",
            "id": asset.id,
            "image_asset": _image_asset_identity(asset.image_asset),
            "image_url": asset.image_url or "",
        }
    elif isinstance(asset, Prop):
        payload = {
            "kind": "prop",
            "id": asset.id,
            "image_asset": _image_asset_identity(asset.image_asset),
            "image_url": asset.image_url or "",
        }
    else:  # pragma: no cover - callers only pass project asset models
        raise TypeError("Unsupported continuity asset type")
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:16]


def _asset_lookup(script: Script) -> dict[tuple[str, str], Character | Scene | Prop]:
    assets: dict[tuple[str, str], Character | Scene | Prop] = {}
    for scene in script.scenes:
        assets[("scene", scene.id)] = scene
    for character in script.characters:
        assets[("character", character.id)] = character
    for prop in script.props:
        assets[("prop", prop.id)] = prop
    return assets


def _frame_asset_keys(frame: StoryboardFrame) -> set[tuple[str, str]]:
    keys: set[tuple[str, str]] = set()
    if frame.scene_id:
        keys.add(("scene", frame.scene_id))
    keys.update(("character", value) for value in frame.character_ids)
    keys.update(("prop", value) for value in frame.prop_ids)
    return keys


def _bindings_for_frames(
    frames: Iterable[StoryboardFrame],
    assets: Mapping[tuple[str, str], Character | Scene | Prop],
) -> list[ContinuityAssetBinding]:
    keys: set[tuple[str, str]] = set()
    for frame in frames:
        keys.update(_frame_asset_keys(frame))
    bindings: list[ContinuityAssetBinding] = []
    for kind, asset_id in sorted(keys):
        asset = assets.get((kind, asset_id))
        if asset is None:
            continue
        bindings.append(ContinuityAssetBinding(kind=kind, asset_id=asset_id, version=asset_version(asset)))
    return bindings


def collect_frame_bindings(script: Script, frames: Iterable[StoryboardFrame]) -> list[ContinuityAssetBinding]:
    """Capture the union of asset versions used by the linked shots."""
    return _bindings_for_frames(frames, _asset_lookup(script))


def normalize_shared_features(values: Iterable[str] | None) -> list[str]:
    if values is None:
        return []
    normalized: list[str] = []
    seen: set[str] = set()
    for value in values:
        if not isinstance(value, str):
            raise ContinuityValidationError("Shared features must be text", code="continuity_invalid")
        text = value.strip()
        if not text or text in seen:
            continue
        if len(text) > 120:
            raise ContinuityValidationError(
                "Shared feature is too long", code="continuity_invalid",
            )
        seen.add(text)
        normalized.append(text)
    if len(normalized) > 12:
        raise ContinuityValidationError(
            "At most 12 shared features can be recorded", code="continuity_invalid",
        )
    return normalized


def _asset_name(asset: Character | Scene | Prop | None, asset_id: str) -> str:
    return asset.name if asset is not None else asset_id


def _frame_summary(script: Script, frame: StoryboardFrame, index: int, assets) -> dict[str, Any]:
    scene = assets.get(("scene", frame.scene_id)) if frame.scene_id else None
    frame_assets = []
    for kind, asset_id in sorted(_frame_asset_keys(frame)):
        asset = assets.get((kind, asset_id))
        frame_assets.append({
            "kind": kind,
            "asset_id": asset_id,
            "name": _asset_name(asset, asset_id),
            "available": asset is not None,
        })
    return {
        "frame_id": frame.id,
        "index": index,
        "scene_id": frame.scene_id,
        "scene_name": _asset_name(scene, frame.scene_id) if frame.scene_id else "",
        "action_description": frame.action_description,
        "shot_size": frame.shot_size,
        "character_ids": list(frame.character_ids),
        "prop_ids": list(frame.prop_ids),
        "selected_video_id": frame.selected_video_id,
        "assets": frame_assets,
    }


def _link_view(
    link: ShotContinuityLink,
    *,
    frame_index: Mapping[str, int],
    frames_by_id: Mapping[str, StoryboardFrame],
    assets: Mapping[tuple[str, str], Character | Scene | Prop],
) -> dict[str, Any]:
    from_frame = frames_by_id.get(link.from_frame_id)
    to_frame = frames_by_id.get(link.to_frame_id)
    from_index = frame_index.get(link.from_frame_id)
    to_index = frame_index.get(link.to_frame_id)
    adjacent = (
        from_frame is not None and to_frame is not None
        and from_index is not None and to_index is not None
        and to_index == from_index + 1
    )
    same_scene = bool(
        from_frame is not None and to_frame is not None
        and from_frame.scene_id and from_frame.scene_id == to_frame.scene_id
    )
    current_scene_id = from_frame.scene_id if same_scene and from_frame else ""
    from_scene_id = from_frame.scene_id if from_frame else ""
    to_scene_id = to_frame.scene_id if to_frame else ""
    scene_changed = bool(link.scene_id and current_scene_id != link.scene_id)

    issues: list[dict[str, Any]] = []
    if not adjacent:
        issues.append({
            "code": "link_not_adjacent",
            "severity": "warning",
            "message": "Linked shots are no longer adjacent; review this continuity link",
        })
    if scene_changed:
        issues.append({
            "code": "scene_changed",
            "severity": "warning",
            "message": "Scene changed after this link was saved; inheritance is disabled",
            "expected_scene_id": link.scene_id,
            "current_scene_id": current_scene_id,
        })

    snapshot_keys = {(binding.kind, binding.asset_id) for binding in link.asset_bindings}
    current_keys: set[tuple[str, str]] = set()
    for frame in (from_frame, to_frame):
        if frame is not None:
            current_keys.update(_frame_asset_keys(frame))
    current_existing_keys = {key for key in current_keys if key in assets}
    absent_from_frames = snapshot_keys - current_keys

    binding_checks: list[dict[str, Any]] = []
    for binding in link.asset_bindings:
        key = (binding.kind, binding.asset_id)
        asset = assets.get(key)
        if asset is None:
            status = "missing"
            current_version = None
            issues.append({
                "code": "bound_asset_missing",
                "severity": "warning",
                "message": f"Bound {binding.kind} asset is no longer in the project",
                "asset_kind": binding.kind,
                "asset_id": binding.asset_id,
            })
        elif key in absent_from_frames:
            status = "removed"
            current_version = asset_version(asset)
        else:
            current_version = asset_version(asset)
            status = "ok" if current_version == binding.version else "changed"
            if status == "changed":
                issues.append({
                    "code": "bound_asset_changed",
                    "severity": "warning",
                    "message": f"Bound {binding.kind} asset version changed; review continuity",
                    "asset_kind": binding.kind,
                    "asset_id": binding.asset_id,
                    "bound_version": binding.version,
                    "current_version": current_version,
                })
        binding_checks.append({
            "kind": binding.kind,
            "asset_id": binding.asset_id,
            "name": _asset_name(asset, binding.asset_id),
            "version": binding.version,
            "current_version": current_version,
            "status": status,
        })

    added_keys = sorted(current_existing_keys - snapshot_keys)
    removed_keys = sorted(key for key in absent_from_frames if key in assets)
    if added_keys or removed_keys:
        issues.append({
            "code": "bound_asset_set_changed",
            "severity": "warning",
            "message": "Shot asset membership changed after this link was saved",
            "added_assets": [
                {"kind": kind, "asset_id": asset_id, "name": _asset_name(assets.get((kind, asset_id)), asset_id)}
                for kind, asset_id in added_keys
            ],
            "removed_assets": [
                {"kind": kind, "asset_id": asset_id, "name": _asset_name(assets.get((kind, asset_id)), asset_id)}
                for kind, asset_id in removed_keys
            ],
        })

    inheritance_active = bool(
        link.inherit_ending_action and adjacent and same_scene and not scene_changed and link.scene_id
    )
    if link.inherit_ending_action and not inheritance_active:
        issues.append({
            "code": "inheritance_inactive",
            "severity": "warning",
            "message": "Ending-action inheritance is inactive until the link is reviewed and saved again",
        })

    return {
        "id": link.id,
        "from_frame_id": link.from_frame_id,
        "to_frame_id": link.to_frame_id,
        "from_frame_index": from_index,
        "to_frame_index": to_index,
        "scene_id": link.scene_id,
        "current_scene_id": current_scene_id,
        "from_scene_id": from_scene_id,
        "to_scene_id": to_scene_id,
        "same_scene": same_scene,
        "scene_changed": scene_changed,
        "adjacent": adjacent,
        "ending_action": link.ending_action,
        "opening_action": link.opening_action,
        "shared_features": list(link.shared_features),
        "inherit_ending_action": link.inherit_ending_action,
        "inheritance_active": inheritance_active,
        "bindings": binding_checks,
        "issues": issues,
        "status": "needs_review" if issues else "active",
        "created_at": link.created_at,
        "updated_at": link.updated_at,
    }


def build_continuity_view(script: Script) -> dict[str, Any]:
    """Return current shot order, adjacent actions, links and stale warnings."""
    assets = _asset_lookup(script)
    frames = list(script.frames)
    frame_index = {frame.id: index for index, frame in enumerate(frames)}
    frames_by_id = {frame.id: frame for frame in frames}
    link_by_pair = {(link.from_frame_id, link.to_frame_id): link for link in script.continuity_links}

    link_views = [
        _link_view(link, frame_index=frame_index, frames_by_id=frames_by_id, assets=assets)
        for link in script.continuity_links
    ]
    link_views.sort(key=lambda item: (
        item["from_frame_index"] if item["from_frame_index"] is not None else len(frames) + 1,
        item["to_frame_index"] if item["to_frame_index"] is not None else len(frames) + 1,
        item["id"],
    ))
    link_by_id = {item["id"]: item for item in link_views}

    adjacent: list[dict[str, Any]] = []
    for index in range(len(frames) - 1):
        from_frame = frames[index]
        to_frame = frames[index + 1]
        same_scene = bool(from_frame.scene_id and from_frame.scene_id == to_frame.scene_id)
        link = link_by_pair.get((from_frame.id, to_frame.id))
        from_keys = _frame_asset_keys(from_frame)
        to_keys = _frame_asset_keys(to_frame)
        shared_keys = sorted(from_keys & to_keys)
        adjacent.append({
            "from_frame_id": from_frame.id,
            "to_frame_id": to_frame.id,
            "from_index": index,
            "to_index": index + 1,
            "same_scene": same_scene,
            "scene_id": from_frame.scene_id if same_scene else "",
            "from_scene_id": from_frame.scene_id,
            "to_scene_id": to_frame.scene_id,
            "link_id": link.id if link is not None else None,
            "link_status": link_by_id[link.id]["status"] if link is not None else None,
            "ending_action_default": from_frame.action_description,
            "opening_action_default": to_frame.action_description,
            "shared_assets": [
                {
                    "kind": kind,
                    "asset_id": asset_id,
                    "name": _asset_name(assets.get((kind, asset_id)), asset_id),
                }
                for kind, asset_id in shared_keys
            ],
        })

    stale_links = sum(1 for item in link_views if not item["adjacent"])
    needs_review = sum(1 for item in link_views if item["status"] == "needs_review")
    linked_adjacent = sum(1 for pair in adjacent if pair["link_id"] is not None)
    return {
        "schema_version": 1,
        "project_id": script.id,
        "revision": script.revision,
        "generated_at": time.time(),
        "frames": [
            _frame_summary(script, frame, index, assets)
            for index, frame in enumerate(frames)
        ],
        "adjacent": adjacent,
        "links": link_views,
        "summary": {
            "frames": len(frames),
            "adjacent_pairs": len(adjacent),
            "links": len(link_views),
            "linked_adjacent_pairs": linked_adjacent,
            "stale_links": stale_links,
            "links_needing_review": needs_review,
        },
    }


def _expected_media(task, frame: StoryboardFrame) -> dict[str, Any]:
    expected: dict[str, Any] = {"duration": None, "width": None, "height": None}
    imported = getattr(task, "imported_video", None)
    if imported is not None:
        expected["width"] = imported.width
        expected["height"] = imported.height
        expected["duration"] = imported.stream_duration or (float(task.duration) if task.duration else None)
        return expected
    if isinstance(task.duration, (int, float)) and task.duration > 0:
        expected["duration"] = float(task.duration)
    match = _RESOLUTION_RE.match(task.resolution or "")
    if match:
        expected["width"] = int(match.group(1))
        expected["height"] = int(match.group(2))
    return expected


def _probe_selected_video(task, pipeline) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    url = (task.video_url or "").strip()
    if not url:
        return None, [{
            "code": "selected_video_unavailable",
            "severity": "error",
            "message": "Selected video has no playable URL",
        }]
    if urlsplit(url).scheme in {"http", "https"}:
        return None, [{
            "code": "media_remote_unchecked",
            "severity": "warning",
            "message": "Selected video is remote; local media specifications were not checked",
        }]
    resolve = getattr(pipeline, "_output_ref_path", None)
    try:
        path = Path(resolve(url)) if callable(resolve) else Path(url)
    except ValueError:
        return None, [{
            "code": "media_file_unavailable",
            "severity": "error",
            "message": "Selected video path is outside project storage",
        }]
    if not path.is_file():
        return None, [{
            "code": "media_file_missing",
            "severity": "error",
            "message": "Selected video file is missing from project storage",
        }]
    from ...utils.media_probe import MediaProbeError, probe_media_file

    try:
        metadata = probe_media_file(path, "video")
    except (MediaProbeError, OSError, ValueError) as exc:
        return None, [{
            "code": "media_probe_failed",
            "severity": "error",
            "message": "Selected video could not be probed as valid video media",
            "detail": str(exc),
        }]
    actual = {
        "width": metadata.width,
        "height": metadata.height,
        "duration": metadata.duration,
        "stream_duration": metadata.stream_duration,
        "fps": metadata.fps,
    }
    return actual, []


def build_continuity_review(script: Script, pipeline: Any) -> dict[str, Any]:
    """Combine continuity warnings with read-only local video spec checks."""
    view = build_continuity_view(script)
    issues: list[dict[str, Any]] = []
    for link in view["links"]:
        for issue in link["issues"]:
            issues.append({
                **issue,
                "link_id": link["id"],
                "from_frame_id": link["from_frame_id"],
                "to_frame_id": link["to_frame_id"],
            })

    tasks_by_id = {task.id: task for task in script.video_tasks}
    media_checks: list[dict[str, Any]] = []
    for frame in script.frames:
        selected = frame.selected_video_id
        if not selected:
            media_checks.append({
                "frame_id": frame.id,
                "selected_video_id": None,
                "task_id": None,
                "status": "no_selected_video",
                "expected": None,
                "actual": None,
                "issues": [],
            })
            continue
        task = tasks_by_id.get(selected)
        if task is None or task.frame_id != frame.id or task.status != "completed":
            frame_issues = [{
                "code": "selected_video_unavailable",
                "severity": "error",
                "message": "Selected video task is missing or not completed for this shot",
            }]
            media_checks.append({
                "frame_id": frame.id,
                "selected_video_id": selected,
                "task_id": selected,
                "status": "unavailable",
                "expected": None,
                "actual": None,
                "issues": frame_issues,
            })
            issues.extend({"frame_id": frame.id, "task_id": selected, **item} for item in frame_issues)
            continue

        expected = _expected_media(task, frame)
        actual, frame_issues = _probe_selected_video(task, pipeline)
        if actual is not None:
            actual_duration = actual["stream_duration"] if actual["stream_duration"] is not None else actual["duration"]
            if expected["duration"] is not None and abs(actual_duration - expected["duration"]) > MEDIA_DURATION_TOLERANCE_SECONDS:
                frame_issues.append({
                    "code": "media_duration_mismatch",
                    "severity": "error",
                    "message": "Selected video duration differs from the saved shot duration",
                    "expected_duration": expected["duration"],
                    "actual_duration": actual_duration,
                })
            if expected["width"] is not None and expected["height"] is not None and (
                actual["width"] != expected["width"] or actual["height"] != expected["height"]
            ):
                frame_issues.append({
                    "code": "media_dimension_mismatch",
                    "severity": "error",
                    "message": "Selected video dimensions differ from the saved shot specification",
                    "expected_width": expected["width"],
                    "expected_height": expected["height"],
                    "actual_width": actual["width"],
                    "actual_height": actual["height"],
                })
        if frame_issues and actual is not None:
            status = "mismatch"
        elif frame_issues:
            status = "remote" if frame_issues[0]["code"] == "media_remote_unchecked" else "unavailable"
        else:
            status = "ok"
        media_checks.append({
            "frame_id": frame.id,
            "selected_video_id": selected,
            "task_id": task.id,
            "status": status,
            "expected": expected,
            "actual": actual,
            "issues": frame_issues,
        })
        issues.extend({"frame_id": frame.id, "task_id": task.id, **item} for item in frame_issues)

    checked = [item for item in media_checks if item["status"] != "no_selected_video"]
    summary = {
        **view["summary"],
        "media_checked": len(checked),
        "media_ok": sum(1 for item in checked if item["status"] == "ok"),
        "media_mismatch": sum(1 for item in checked if item["status"] == "mismatch"),
        "media_unavailable": sum(
            1 for item in checked if item["status"] in {"unavailable", "remote"}
        ),
        "issue_count": len(issues),
    }
    return {
        **view,
        "review_status": "needs_review" if issues else "ok",
        "auto_retake": False,
        "media_checks": media_checks,
        "issues": issues,
        "summary": summary,
    }
