import json
import sqlite3
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.apps.comic_gen import xiangongyun_staging_entry as entry
from src.apps.platform.config import PlatformConfig
from src.apps.platform.service import PlatformService


@pytest.fixture
def prepared(tmp_path):
    from pathlib import Path
    root = tmp_path.resolve()
    (root / ".lumenx-h3-staging").touch()
    data = root / "data"
    data.mkdir()
    profile = Path(__file__).resolve().parents[1] / "config/xiangongyun/h3_comfyui_pinngoo.json"
    (root / "workflow.json").write_bytes(profile.read_bytes())
    platform = PlatformService(PlatformConfig(database_url=f"sqlite:///{root / 'platform.db'}"))
    platform.register("fixture", "fixture-password")
    session = platform.login("fixture", "fixture-password")
    actor = session["user"]["id"]
    (data / "projects.json").write_text(json.dumps({"p": dict(id="p", owner_user_id=actor,
        title="Fixture", original_text="", created_at=1.0, updated_at=1.0)}))
    args = SimpleNamespace(root=root, actor=actor, project="p", instance="fixture-gpu",
        allow_execution=False, open_admission=False, estimate_cny="0.15",
        batch_budget_cny="0.50", daily_budget_cny="1")
    return args, data, {"Authorization": f"Bearer {session['access_token']}"}


def test_default_disabled_never_builds(monkeypatch, tmp_path):
    monkeypatch.setattr(entry, "_build_app", lambda *_: pytest.fail("started by default"))
    assert entry.main(["--root", str(tmp_path / "missing")]) == 0
    assert not list(tmp_path.iterdir())


def test_rejects_aliases_and_legacy_database(prepared):
    args, data, _ = prepared
    link = data / "linked"
    link.symlink_to(args.root / "workflow.json")
    with pytest.raises(ValueError, match="unsafe"):
        entry._storage(args.root)
    link.unlink()
    (data / ".h3-scheduler.sqlite3").touch()
    with pytest.raises(ValueError, match="legacy"):
        entry._storage(args.root)


def test_unresolved_queue_is_unchanged(prepared):
    args, data, _ = prepared
    queue = data / ".h3-staging.sqlite3"
    db = sqlite3.connect(queue)
    try:
        db.execute("CREATE TABLE batches(id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        db.execute("INSERT INTO batches VALUES (?, ?)", ("test", json.dumps(dict(
            admission_only=True, phase="admission_held", actor=args.actor,
            project_id=args.project, requested_instance=args.instance))))
        db.commit()
    finally:
        db.close()
    original = queue.read_bytes()
    with pytest.raises(ValueError, match="unresolved"):
        entry._build_app(args, "fixture")
    assert queue.read_bytes() == original


def test_restricted_http_is_read_only_by_default(prepared):
    args, data, headers = prepared
    app = entry._build_app(args, "fixture")
    path = "/projects/p/xiangongyun"
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get(path + "/status").status_code == 404
        response = client.get(path + "/status", headers=headers)
        assert response.status_code == 200, response.text
        assert response.json()["capability"]["admission_open"] is False
        assert client.get(path.replace("/p/", "/other/") + "/status", headers=headers).status_code == 404
        body = {"client_request_id": "fixture", "items": [{"frame_id": "f"}]}
        for route in (path + "/staging_admission", path + "/batch_generate", path + "/server/shutdown"):
            assert client.post(route, headers=headers, json=body).status_code == 404
        for route in ("/docs", "/config/env", "/projects", "/static/index.html"):
            assert client.get(route, headers=headers).status_code == 404
    assert (data / ".h3-staging.sqlite3").is_file()
    assert not (data / ".h3-scheduler.sqlite3").exists()
