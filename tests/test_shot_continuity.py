"""Adjacent-shot continuity, review, and read-only media spec regression."""

import base64
import hashlib
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from src.apps.comic_gen import api, pipeline as module
from src.apps.comic_gen import continuity as continuity_module
from src.apps.comic_gen.continuity import (
    ContinuityValidationError,
    asset_version,
    build_continuity_evidence,
    build_continuity_review,
    build_continuity_view,
)
from src.apps.comic_gen.models import (
    AssetUnit,
    Character,
    ContinuityAssetBinding,
    GenerationStatus,
    ImageAsset,
    ImageVariant,
    Prop,
    Scene,
    Script,
    ShotContinuityLink,
    StoryboardFrame,
    VideoTask,
)
from src.apps.comic_gen.project_package import build_package, prepare_import
from src.utils.media_probe import FrozenMediaMetadata, get_ffmpeg_path
from tests.test_multiuser_workspace_isolation import _setup_app_and_users
from tests.test_project_package import _resolved_assets, _source_project


@pytest.fixture
def pipeline(tmp_path, monkeypatch):
    for name in ("AssetGenerator", "StoryboardGenerator", "VideoGenerator", "AudioGenerator", "ExportManager"):
        monkeypatch.setattr(module, name, Mock())
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    item = module.ComicGenPipeline(data_dir=data_dir, script_processor=Mock(), warmup_demucs=False)
    script = Script(
        id="p",
        title="Continuity project",
        original_text="text",
        created_at=1,
        updated_at=1,
        characters=[
            Character(
                id="c1", name="Hero", description="hero",
                reference_sheet=AssetUnit(
                    selected_image_id="ref-v1",
                    image_variants=[
                        ImageVariant(id="ref-v1", url="assets/c1-v1.png"),
                        ImageVariant(id="ref-v2", url="assets/c1-v2.png"),
                    ],
                ),
            ),
            Character(id="c2", name="Guide", description="guide"),
        ],
        scenes=[
            Scene(
                id="s1", name="Street", description="street",
                image_asset=ImageAsset(selected_id="sc-v1", variants=[ImageVariant(id="sc-v1", url="assets/s1.png")]),
            ),
            Scene(
                id="s2", name="Hall", description="hall",
                image_asset=ImageAsset(selected_id="sh-v1", variants=[ImageVariant(id="sh-v1", url="assets/s2.png")]),
            ),
        ],
        props=[
            Prop(
                id="p1", name="Lamp", description="lamp",
                image_asset=ImageAsset(selected_id="pr-v1", variants=[ImageVariant(id="pr-v1", url="assets/p1.png")]),
            ),
        ],
        frames=[
            StoryboardFrame(id="f1", scene_id="s1", character_ids=["c1"], prop_ids=["p1"], action_description="Hero raises the lamp"),
            StoryboardFrame(id="f2", scene_id="s1", character_ids=["c1"], action_description="Hero steps forward"),
            StoryboardFrame(id="f3", scene_id="s2", character_ids=["c1"], action_description="Hero enters the hall"),
            StoryboardFrame(id="f4", scene_id="s2", action_description="Hall wide shot"),
        ],
    )
    item.scripts["p"] = script
    item._commit_storage("projects.json", "series.json", "library_assets.json")
    try:
        yield item
    finally:
        item.close()


def _revision(pipeline):
    return pipeline.read_committed_script("p").revision


def _make_video(path, *, color="black", duration=5, size="1344x768"):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        get_ffmpeg_path() or "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
        f"color=c={color}:size={size}:rate=2", "-t", str(duration), "-c:v", "mpeg4", str(path),
    ], check=True)


def test_same_scene_link_defaults_inherits_and_binds_asset_versions(pipeline):
    base = _revision(pipeline)
    updated = pipeline.upsert_continuity_link(
        "p", "f1", "f2",
        expected_revision=base,
        shared_features=["warm lamp", " green cloak ", "warm lamp", ""],
        inherit_ending_action=True,
    )

    assert updated.revision == base + 1
    link = updated.continuity_links[0]
    assert link.from_frame_id == "f1" and link.to_frame_id == "f2"
    assert link.scene_id == "s1"
    assert link.ending_action == "Hero raises the lamp"
    assert link.opening_action == "Hero raises the lamp"
    assert link.inherit_ending_action is True
    assert link.shared_features == ["warm lamp", "green cloak"]
    bindings = {(binding.kind, binding.asset_id): binding.version for binding in link.asset_bindings}
    script = pipeline.read_committed_script("p")
    assets = {
        ("scene", "s1"): script.scenes[0],
        ("character", "c1"): script.characters[0],
        ("prop", "p1"): script.props[0],
    }
    assert bindings == {key: asset_version(asset) for key, asset in assets.items()}

    view = build_continuity_view(script)
    assert view["summary"]["links"] == 1
    assert view["summary"]["stale_links"] == 0
    pair = next(item for item in view["adjacent"] if item["from_frame_id"] == "f1")
    assert pair["link_id"] == link.id and pair["same_scene"] is True
    link_view = view["links"][0]
    assert link_view["status"] == "active"
    assert link_view["adjacent"] is True
    assert link_view["inheritance_active"] is True
    assert link_view["issues"] == []
    assert {item["asset_id"] for item in link_view["bindings"]} == {"s1", "c1", "p1"}


def test_cross_scene_link_cannot_inherit_and_can_be_released(pipeline):
    base = _revision(pipeline)
    with pytest.raises(ContinuityValidationError) as excinfo:
        pipeline.upsert_continuity_link(
            "p", "f2", "f3", expected_revision=base, inherit_ending_action=True,
        )
    assert excinfo.value.code == "continuity_scene_changed"
    assert _revision(pipeline) == base
    assert pipeline.read_committed_script("p").continuity_links == []

    updated = pipeline.upsert_continuity_link(
        "p", "f2", "f3", expected_revision=base,
        ending_action="Hero turns toward the street exit",
        opening_action="Hero crosses the hall threshold",
    )
    link = updated.continuity_links[0]
    assert link.scene_id == "" and link.inherit_ending_action is False
    view = build_continuity_view(updated)
    pair = next(item for item in view["adjacent"] if item["from_frame_id"] == "f2")
    assert pair["same_scene"] is False
    assert pair["link_id"] == link.id
    assert view["links"][0]["inheritance_active"] is False
    assert view["links"][0]["status"] == "active"

    removed = pipeline.remove_continuity_link(
        "p", "f2", "f3", expected_revision=updated.revision,
    )
    assert removed.continuity_links == []
    assert removed.revision == updated.revision + 1
    noop = pipeline.remove_continuity_link(
        "p", "f2", "f3", expected_revision=removed.revision,
    )
    assert noop.revision == removed.revision
    assert noop.video_tasks == removed.video_tasks


def test_scene_and_asset_changes_flag_link_for_review_without_unlink(pipeline):
    base = _revision(pipeline)
    updated = pipeline.upsert_continuity_link(
        "p", "f1", "f2", expected_revision=base, inherit_ending_action=True,
    )
    link_id = updated.continuity_links[0].id

    changed_scene = pipeline.update_frame(
        "p", "f2", expected_revision=updated.revision, scene_id="s2",
    )
    assert changed_scene.continuity_links[0].id == link_id
    view = build_continuity_view(changed_scene)
    link_view = view["links"][0]
    assert link_view["status"] == "needs_review"
    assert link_view["adjacent"] is True
    assert link_view["same_scene"] is False
    assert link_view["inheritance_active"] is False
    codes = {issue["code"] for issue in link_view["issues"]}
    assert {"scene_changed", "inheritance_inactive"} <= codes
    assert changed_scene.continuity_links  # not silently removed

    script = pipeline.scripts["p"]
    script.frames[0].prop_ids = []
    script.frames[1].scene_id = "s1"
    script.frames[1].character_ids = ["c1", "c2"]
    character = script.characters[0]
    character.reference_sheet.selected_image_id = "ref-v2"
    pipeline._save_data()

    refreshed = pipeline.read_committed_script("p")
    refreshed_view = build_continuity_view(refreshed)
    link_view = refreshed_view["links"][0]
    assert link_view["status"] == "needs_review"
    assert link_view["inheritance_active"] is True
    issue_codes = {issue["code"] for issue in link_view["issues"]}
    assert {"bound_asset_changed", "bound_asset_set_changed"} <= issue_codes
    changed = next(item for item in link_view["bindings"] if item["asset_id"] == "c1")
    assert changed["status"] == "changed"
    assert changed["version"] != changed["current_version"]
    removed = next(item for item in link_view["bindings"] if item["asset_id"] == "p1")
    assert removed["status"] == "removed"
    set_issue = next(issue for issue in link_view["issues"] if issue["code"] == "bound_asset_set_changed")
    assert [item["asset_id"] for item in set_issue["added_assets"]] == ["c2"]
    assert [item["asset_id"] for item in set_issue["removed_assets"]] == ["p1"]


def test_reorder_keeps_links_and_reports_stale_adjacency(pipeline):
    updated = pipeline.upsert_continuity_link(
        "p", "f1", "f2", expected_revision=_revision(pipeline), inherit_ending_action=True,
    )
    reordered = pipeline.reorder_frames("p", ["f2", "f1", "f3", "f4"])
    assert len(reordered.continuity_links) == 1

    view = build_continuity_view(reordered)
    assert view["summary"]["links"] == 1
    assert view["summary"]["stale_links"] == 1
    assert view["summary"]["links_needing_review"] == 1
    link_view = view["links"][0]
    assert link_view["adjacent"] is False
    assert link_view["inheritance_active"] is False
    codes = {issue["code"] for issue in link_view["issues"]}
    assert {"link_not_adjacent", "inheritance_inactive"} <= codes
    assert all(pair["link_id"] is None for pair in view["adjacent"])

    restored = pipeline.reorder_frames("p", ["f1", "f2", "f3", "f4"])
    restored_view = build_continuity_view(restored)
    assert restored_view["links"][0]["status"] == "active"
    assert restored_view["summary"]["stale_links"] == 0


def test_review_probes_synthetic_selected_video_and_never_creates_tasks(pipeline):
    _make_video(pipeline.data_dir / "video" / "f1.mp4")
    script = pipeline.scripts["p"]
    task = VideoTask(
        id="t1", project_id="p", frame_id="f1", image_url="storyboard/f1.png", prompt="go",
        status=GenerationStatus.COMPLETED, video_url="video/f1.mp4",
        duration=5, resolution="1344x768", created_at=1,
    )
    script.video_tasks = [task]
    script.frames[0].selected_video_id = "t1"
    pipeline._save_data()
    committed = pipeline.read_committed_script("p")
    before_tasks = committed.model_dump(mode="json")["video_tasks"]
    before_disk = (pipeline.data_dir / "projects.json").read_bytes()
    before_files = sorted(path.name for path in (pipeline.data_dir / "video").iterdir())

    review = build_continuity_review(committed, pipeline)

    assert review["auto_retake"] is False
    assert review["review_status"] == "ok"
    assert review["summary"]["media_checked"] == 1
    assert review["summary"]["media_ok"] == 1
    check = review["media_checks"][0]
    assert check["status"] == "ok"
    assert check["expected"] == {"duration": 5.0, "width": 1344, "height": 768}
    assert check["actual"]["width"] == 1344
    assert check["actual"]["height"] == 768
    assert check["actual"]["stream_duration"] == 5.0
    assert pipeline.read_committed_script("p").model_dump(mode="json")["video_tasks"] == before_tasks
    assert (pipeline.data_dir / "projects.json").read_bytes() == before_disk
    assert sorted(path.name for path in (pipeline.data_dir / "video").iterdir()) == before_files


def test_review_reports_media_mismatch_and_missing_file_without_retake(pipeline, monkeypatch):
    from src.utils import media_probe

    video_path = pipeline.data_dir / "video" / "f1.mp4"
    video_path.parent.mkdir(parents=True, exist_ok=True)
    video_path.write_bytes(b"placeholder")
    script = pipeline.scripts["p"]
    script.video_tasks = [
        VideoTask(
            id="t1", project_id="p", frame_id="f1", image_url="storyboard/f1.png", prompt="go",
            status=GenerationStatus.COMPLETED, video_url="video/f1.mp4",
            duration=5, resolution="1344x768", created_at=1,
        ),
        VideoTask(
            id="t2", project_id="p", frame_id="f2", image_url="storyboard/f2.png", prompt="go",
            status=GenerationStatus.COMPLETED, video_url="video/missing.mp4",
            duration=5, resolution="720p", created_at=2,
        ),
    ]
    script.frames[0].selected_video_id = "t1"
    script.frames[1].selected_video_id = "t2"
    pipeline._save_data()
    monkeypatch.setattr(
        media_probe, "probe_media_file",
        lambda *_a, **_kw: FrozenMediaMetadata(
            kind="video", duration=4.0, width=640, height=360, fps=24.0,
            format_names=("mp4",), stream_duration=4.0,
        ),
    )

    review = build_continuity_review(pipeline.read_committed_script("p"), pipeline)

    assert review["auto_retake"] is False
    assert review["review_status"] == "needs_review"
    assert review["summary"]["media_mismatch"] == 1
    assert review["summary"]["media_unavailable"] == 1
    by_frame = {item["frame_id"]: item for item in review["media_checks"]}
    mismatch = by_frame["f1"]
    assert mismatch["status"] == "mismatch"
    mismatch_codes = {issue["code"] for issue in mismatch["issues"]}
    assert {"media_duration_mismatch", "media_dimension_mismatch"} <= mismatch_codes
    missing = by_frame["f2"]
    assert missing["status"] == "unavailable"
    assert missing["issues"][0]["code"] == "media_file_missing"
    assert len(pipeline.read_committed_script("p").video_tasks) == 2


def test_api_continuity_crud_checks_revision_and_access(pipeline):
    app = api.create_app(data_dir=pipeline.data_dir, load_config=False, pipeline_instance=pipeline)
    with TestClient(app) as client:
        view = client.get("/projects/p/continuity")
        assert view.status_code == 200, view.text
        base = view.json()["revision"]
        assert view.json()["summary"]["frames"] == 4

        created = client.post("/projects/p/continuity/links", json={
            "expected_revision": base,
            "from_frame_id": "f1",
            "to_frame_id": "f2",
            "shared_features": ["warm lamp"],
            "inherit_ending_action": True,
        })
        assert created.status_code == 200, created.text
        body = created.json()
        assert body["revision"] == base + 1
        assert body["continuity_links"][0]["opening_action"] == "Hero raises the lamp"
        assert client.get("/projects/p/continuity/review").json()["auto_retake"] is False
        evidence = client.get("/projects/p/continuity/evidence")
        assert evidence.status_code == 200, evidence.text
        assert evidence.json()["auto_retake"] is False
        assert evidence.json()["visual_review"]["status"] == "not_configured"

        stale = client.post("/projects/p/continuity/links", json={
            "expected_revision": base,
            "from_frame_id": "f1",
            "to_frame_id": "f2",
        })
        assert stale.status_code == 409
        assert stale.json()["code"] == "storage_conflict"

        gap = client.post("/projects/p/continuity/links", json={
            "expected_revision": body["revision"],
            "from_frame_id": "f1",
            "to_frame_id": "f3",
        })
        assert gap.status_code == 422
        assert gap.json()["code"] == "continuity_not_adjacent"

        cross_scene = client.post("/projects/p/continuity/links", json={
            "expected_revision": body["revision"],
            "from_frame_id": "f2",
            "to_frame_id": "f3",
            "inherit_ending_action": True,
        })
        assert cross_scene.status_code == 422
        assert cross_scene.json()["code"] == "continuity_scene_changed"

        bad_revision = client.request("DELETE", "/projects/p/continuity/links/f1/f2", json={
            "expected_revision": True,
        })
        assert bad_revision.status_code == 422

        removed = client.request("DELETE", "/projects/p/continuity/links/f1/f2", json={
            "expected_revision": body["revision"],
        })
        assert removed.status_code == 200, removed.text
        assert removed.json()["continuity_links"] == []
        assert client.get("/projects/missing/continuity").status_code == 404
        assert client.get("/projects/missing/continuity/evidence").status_code == 404


def test_evidence_frames_extract_from_synthetic_video_read_only(pipeline):
    _make_video(pipeline.data_dir / "video" / "f1.mp4")
    script = pipeline.scripts["p"]
    script.video_tasks = [VideoTask(
        id="t1", project_id="p", frame_id="f1", image_url="storyboard/f1.png", prompt="go",
        status=GenerationStatus.COMPLETED, video_url="video/f1.mp4",
        duration=5, resolution="1344x768", created_at=1,
    )]
    script.frames[0].selected_video_id = "t1"
    pipeline._save_data()
    committed = pipeline.read_committed_script("p")
    before_tasks = committed.model_dump(mode="json")["video_tasks"]
    before_disk = (pipeline.data_dir / "projects.json").read_bytes()
    before_files = sorted(
        path.relative_to(pipeline.data_dir).as_posix()
        for path in pipeline.data_dir.rglob("*")
        if path.is_file()
    )

    evidence = build_continuity_evidence(committed, pipeline)

    assert evidence["auto_retake"] is False
    assert evidence["visual_review"]["status"] == "not_configured"
    assert evidence["visual_review"]["configured"] is False
    assert evidence["visual_review"]["paid_calls"] is False
    assert evidence["summary"]["shots_with_selected_video"] == 1
    assert evidence["summary"]["shots_with_evidence"] == 1
    assert evidence["summary"]["evidence_frames"] == 3
    check = evidence["evidence_checks"][0]
    assert check["frame_id"] == "f1"
    assert check["task_id"] == "t1"
    assert check["source_video_url"] == "video/f1.mp4"
    assert check["status"] == "ok"
    assert check["duration_seconds"] == 5.0
    assert [frame["label"] for frame in check["frames"]] == ["start", "middle", "end"]
    assert [frame["timestamp_seconds"] for frame in check["frames"]] == [0.0, 2.5, 4.5]
    for frame in check["frames"]:
        prefix, encoded = frame["data_url"].split(",", 1)
        assert prefix == "data:image/jpeg;base64"
        raw = base64.b64decode(encoded)
        assert raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9")
        assert frame["sha256"] == hashlib.sha256(raw).hexdigest()
    assert pipeline.read_committed_script("p").model_dump(mode="json")["video_tasks"] == before_tasks
    assert (pipeline.data_dir / "projects.json").read_bytes() == before_disk
    assert sorted(
        path.relative_to(pipeline.data_dir).as_posix()
        for path in pipeline.data_dir.rglob("*")
        if path.is_file()
    ) == before_files


def test_evidence_frames_degrade_without_network_or_retake(pipeline, monkeypatch):
    video_dir = pipeline.data_dir / "video"
    video_dir.mkdir(parents=True, exist_ok=True)
    (video_dir / "bad.mp4").write_bytes(b"not a video")
    _make_video(video_dir / "f4.mp4", duration=2)
    script = pipeline.scripts["p"]
    script.video_tasks = [
        VideoTask(
            id="t-remote", project_id="p", frame_id="f1", image_url="storyboard/f1.png", prompt="go",
            status=GenerationStatus.COMPLETED, video_url="https://example.com/remote.mp4",
            duration=5, resolution="1344x768", created_at=1,
        ),
        VideoTask(
            id="t-missing", project_id="p", frame_id="f2", image_url="storyboard/f2.png", prompt="go",
            status=GenerationStatus.COMPLETED, video_url="video/missing.mp4",
            duration=5, resolution="1344x768", created_at=2,
        ),
        VideoTask(
            id="t-bad", project_id="p", frame_id="f3", image_url="storyboard/f3.png", prompt="go",
            status=GenerationStatus.COMPLETED, video_url="video/bad.mp4",
            duration=5, resolution="1344x768", created_at=3,
        ),
        VideoTask(
            id="t-no-extractor", project_id="p", frame_id="f4", image_url="storyboard/f4.png", prompt="go",
            status=GenerationStatus.COMPLETED, video_url="video/f4.mp4",
            duration=2, resolution="1344x768", created_at=4,
        ),
    ]
    for index, task_id in enumerate(["t-remote", "t-missing", "t-bad", "t-no-extractor"]):
        script.frames[index].selected_video_id = task_id
    pipeline._save_data()
    committed = pipeline.read_committed_script("p")
    before_tasks = committed.model_dump(mode="json")["video_tasks"]
    before_files = sorted(path.name for path in video_dir.iterdir())
    monkeypatch.setattr(continuity_module, "_ffmpeg_executable", lambda: None)

    evidence = build_continuity_evidence(committed, pipeline)

    assert evidence["auto_retake"] is False
    assert evidence["visual_review"]["status"] == "not_configured"
    assert evidence["summary"]["unavailable"] == 3
    assert evidence["summary"]["remote"] == 1
    assert evidence["summary"]["evidence_frames"] == 0
    by_frame = {item["frame_id"]: item for item in evidence["evidence_checks"]}
    assert by_frame["f1"]["status"] == "remote"
    assert by_frame["f1"]["issues"][0]["code"] == "media_remote_unchecked"
    assert by_frame["f2"]["status"] == "unavailable"
    assert by_frame["f2"]["issues"][0]["code"] == "media_file_missing"
    assert by_frame["f3"]["status"] == "unavailable"
    assert by_frame["f3"]["issues"][0]["code"] == "media_probe_failed"
    assert by_frame["f4"]["status"] == "unavailable"
    assert by_frame["f4"]["issues"][0]["code"] == "evidence_extractor_unavailable"
    assert all(item["frames"] == [] for item in evidence["evidence_checks"])
    assert pipeline.read_committed_script("p").model_dump(mode="json")["video_tasks"] == before_tasks
    assert sorted(path.name for path in video_dir.iterdir()) == before_files


def test_evidence_api_checks_cross_account_access(tmp_path, monkeypatch):
    ctx = _setup_app_and_users(tmp_path, monkeypatch)
    with TestClient(ctx["app"]) as client:
        created = client.post(
            "/projects?skip_analysis=true",
            headers={"Authorization": f"Bearer {ctx['token_a']}"},
            json={"title": "Continuity isolation", "text": "text", "workflow_mode": "r2v"},
        )
        assert created.status_code == 200, created.text
        project_id = created.json()["id"]
        owner = client.get(
            f"/projects/{project_id}/continuity/evidence",
            headers={"Authorization": f"Bearer {ctx['token_a']}"},
        )
        assert owner.status_code == 200, owner.text
        assert owner.json()["visual_review"]["status"] == "not_configured"
        other = client.get(
            f"/projects/{project_id}/continuity/evidence",
            headers={"Authorization": f"Bearer {ctx['token_b']}"},
        )
        assert other.status_code == 404
        anonymous = client.get(f"/projects/{project_id}/continuity/evidence")
        assert anonymous.status_code == 404


def test_deleting_shot_prunes_its_links_and_preserves_tasks(pipeline):
    updated = pipeline.upsert_continuity_link(
        "p", "f1", "f2", expected_revision=_revision(pipeline), inherit_ending_action=True,
    )
    before_tasks = [task.model_dump(mode="json") for task in updated.video_tasks]
    deleted = pipeline.delete_frame("p", "f2")
    assert deleted.continuity_links == []
    assert [frame.id for frame in deleted.frames] == ["f1", "f3", "f4"]
    assert [task.model_dump(mode="json") for task in deleted.video_tasks] == before_tasks


def test_project_package_remaps_continuity_links_and_asset_bindings(tmp_path):
    source_root = tmp_path / "source"
    target_root = tmp_path / "target"
    source = _source_project(source_root)
    source.frames.append(StoryboardFrame(
        id="frame-two", scene_id="series-scene", character_ids=["series-hero"],
        action_description="Hero continues from the lamp",
    ))
    source.continuity_links = [ShotContinuityLink(
        id="link-old",
        from_frame_id="frame-old",
        to_frame_id="frame-two",
        scene_id="series-scene",
        ending_action="act",
        opening_action="act",
        inherit_ending_action=True,
        asset_bindings=[
            ContinuityAssetBinding(kind="scene", asset_id="series-scene", version="scene-v1"),
            ContinuityAssetBinding(kind="character", asset_id="series-hero", version="hero-v1"),
            ContinuityAssetBinding(kind="prop", asset_id="missing-prop", version="prop-v1"),
        ],
    )]
    artifact = build_package(
        source,
        resolved_assets=_resolved_assets(),
        data_dir=source_root,
        source_storage_id="source-storage",
    )
    imported = prepare_import(artifact.data, data_dir=target_root, now=lambda: 1.0).script

    assert len(imported.continuity_links) == 1
    link = imported.continuity_links[0]
    assert link.id != "link-old"
    assert link.from_frame_id == imported.frames[0].id
    assert link.to_frame_id == imported.frames[1].id
    assert link.scene_id == imported.scenes[0].id
    assert link.inherit_ending_action is True
    bindings = {(binding.kind, binding.asset_id) for binding in link.asset_bindings}
    assert bindings == {
        ("scene", imported.scenes[0].id),
        ("character", imported.characters[0].id),
    }
