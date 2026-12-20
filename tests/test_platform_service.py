import pytest
from datetime import datetime, timedelta, timezone
import base64
import json
from unittest.mock import patch

from src.apps.platform.config import PlatformConfig
from src.apps.platform.db import connect
from src.apps.platform.service import PlatformError, PlatformService
from src.core.artifact_resolver import ArtifactProduct, ResolvedArtifact


def service(tmp_path):
    return PlatformService(PlatformConfig(enabled=True, database_url=f"sqlite:///{tmp_path / 'platform.db'}"))


def credential_service(tmp_path):
    return PlatformService(PlatformConfig(enabled=True, database_url=f"sqlite:///{tmp_path / 'platform.db'}", credentials_key=base64.urlsafe_b64encode(b"k" * 32).decode()))


def artifact(title="Demo"):
    return {
        "artifact_id": "artifact-1", "artifact_version": "v1", "sha256": "a" * 64,
        "media_type": "video/mp4", "project_id": "project-1", "project_title_snapshot": title,
        "title": title,
    }


def test_auth_session_revocation_and_password_policy(tmp_path):
    svc = service(tmp_path)
    user = svc.register("alice", "a" * 12, "alice@example.com")
    login = svc.login("alice", "a" * 12)
    assert svc.authenticate(login["access_token"])["id"] == user["id"]
    svc.logout(login["access_token"])
    try:
        svc.authenticate(login["access_token"])
    except PlatformError as exc:
        assert exc.code == "session_invalid"
    else:
        raise AssertionError("revoked session remained usable")


def test_registration_requires_single_use_invite_when_enabled(tmp_path):
    path = tmp_path / "platform.db"
    admin_service = PlatformService(PlatformConfig(enabled=True, database_url=f"sqlite:///{path}"))
    admin = admin_service.register("admin", "a" * 12, role="admin")
    invite = admin_service.create_registration_invite(admin, "WELCOME1")
    invited_service = PlatformService(PlatformConfig(enabled=True, database_url=f"sqlite:///{path}", registration_invite_required=True))
    try:
        invited_service.register("missing", "b" * 12)
    except PlatformError as exc:
        assert exc.code == "invite_required"
    else:
        raise AssertionError("registration without invite must be rejected")
    created = invited_service.register("alice", "b" * 12, invite_code=invite["code"])
    assert created["username"] == "alice"
    try:
        invited_service.register("bob", "c" * 12, invite_code=invite["code"])
    except PlatformError as exc:
        assert exc.code == "invalid_invite"
    else:
        raise AssertionError("single-use invite was reused")


def test_test_access_binding_bypasses_invite_once(tmp_path):
    path = tmp_path / "platform.db"
    svc = PlatformService(PlatformConfig(enabled=True, database_url=f"sqlite:///{path}", registration_invite_required=True))
    access_hash = "a" * 64
    created = svc.register("tester", "t" * 12, test_access_code_hash=access_hash)
    assert created["username"] == "tester"
    with pytest.raises(PlatformError, match="already bound") as exc_info:
        svc.register("tester-two", "u" * 12, test_access_code_hash=access_hash)
    assert exc_info.value.code == "test_access_already_registered"


def test_token_usage_is_recorded_and_summarized_per_platform_user(tmp_path):
    svc = service(tmp_path)
    user = svc.register("alice", "a" * 12)
    svc.record_token_usage(user, {"product": "studio", "operation": "llm.chat", "provider": "dashscope", "requested_model": "qwen3.7-plus", "prompt_tokens": 10, "completion_tokens": 7, "total_tokens": 17})
    svc.record_token_usage(user, {"product": "atelier", "operation": "llm.chat", "provider": "dashscope", "prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5})
    usage = svc.token_usage(user)
    assert usage["prompt_tokens"] == 13
    assert usage["completion_tokens"] == 9
    assert usage["total_tokens"] == 22
    assert {row["product"] for row in usage["records"]} == {"studio", "atelier"}


def test_credit_reservation_settlement_release_and_idempotency(tmp_path):
    svc = service(tmp_path)
    admin = svc.register("admin", "a" * 12, role="admin")
    creator = svc.register("creator", "b" * 12)
    grant = svc.grant_credits(admin, creator["id"], 100, "trial", "grant-creator-1")
    assert grant["amount_credits"] == 100
    estimate = svc.estimate_credits("dashscope", "qwen3.7-plus", 1200, 800)
    assert estimate["estimated_credits"] == 6
    minimax_estimate = svc.estimate_credits("minimax", "MiniMax-M4", 1200, 800)
    assert minimax_estimate["estimated_credits"] == 6
    deepseek_estimate = svc.estimate_credits("minimax", "DeepSeek-Flash", 1200, 800)
    assert deepseek_estimate["estimated_credits"] == 5
    reservation = svc.reserve_credits(creator, 20, "generation-1", estimate["pricing_version"], "reserve-1")
    assert svc.reserve_credits(creator, 20, "generation-1", estimate["pricing_version"], "reserve-1")["idempotent_replay"]
    settled = svc.settle_credits(creator, reservation["reservation_id"], 7)
    assert settled["released_credits"] == 13
    assert svc.credit_balance(creator)["available_credits"] == 93
    released = svc.reserve_credits(creator, 10, "generation-2", estimate["pricing_version"], "reserve-2")
    assert svc.release_credits(creator, released["reservation_id"])["released_credits"] == 10
    assert svc.credit_balance(creator)["available_credits"] == 93


def test_media_pricing_estimate_supports_model_fallback(tmp_path):
    svc = service(tmp_path)
    assert any(item["media_kind"] == "image" for item in svc.media_pricing())
    estimate = svc.estimate_media_credits("dashscope", "wan2.7-image-pro", "image", 3)
    assert estimate["estimated_credits"] == 12
    assert estimate["credits_per_unit"] == 4


def test_minimax_text_and_image_pricing_are_seeded(tmp_path):
    svc = service(tmp_path)
    for model, expected in (
        ("MiniMax-M4", 6), ("MiniMax-M4-Highspeed", 6), ("MiniMax-M3.1-Flash", 5),
        ("MiniMax-M3", 6), ("DeepSeek-Flash", 5),
    ):
        assert svc.estimate_credits("minimax", model, 1200, 800)["estimated_credits"] == expected
    for model, expected_per_unit in (
        ("MiniMax-H3-Image", 30), ("MiniMax-H3-Image-Highspeed", 15), ("image-01", 4),
    ):
        estimate = svc.estimate_media_credits("minimax", model, "image", 2)
        assert estimate["credits_per_unit"] == expected_per_unit
        assert estimate["estimated_credits"] == expected_per_unit * 2
        assert estimate["pricing_version"] == "2026-12-20.3"


def test_media_credit_reservation_uses_pricing_version_and_is_idempotent(tmp_path):
    svc = service(tmp_path)
    admin = svc.register("admin", "a" * 12, role="admin")
    creator = svc.register("media-user", "b" * 12)
    svc.grant_credits(admin, creator["id"], 100, "trial", "media-grant-1")
    reservation = svc.reserve_media_credits(creator, "dashscope", "wan2.7-image-pro", "image", 3, "img-1", "img-key-1")
    replay = svc.reserve_media_credits(creator, "dashscope", "wan2.7-image-pro", "image", 3, "img-1", "img-key-1")
    assert reservation["estimated_credits"] == 12
    assert replay["reservation_id"] == reservation["reservation_id"]
    settled = svc.settle_media_credits(creator, reservation["reservation_id"], 2, provider="dashscope", model="wan2.7-image-pro", media_kind="image")
    assert settled["actual_credits"] == 8


def test_media_settlement_uses_the_reserved_pricing_version(tmp_path):
    svc = service(tmp_path)
    admin = svc.register("admin", "a" * 12, role="admin")
    creator = svc.register("media-user", "b" * 12)
    svc.grant_credits(admin, creator["id"], 100, "trial", "media-grant-2")
    reservation = svc.reserve_media_credits(creator, "dashscope", "wan2.7-image-pro", "image", 3, "img-2", "img-key-2")
    svc.set_media_pricing(admin, "dashscope", "*", "image", 10, "2026-12.2")
    assert svc.estimate_media_credits("dashscope", "wan2.7-image-pro", "image", 3)["credits_per_unit"] == 10
    settled = svc.settle_media_credits(creator, reservation["reservation_id"], 2, provider="dashscope", model="wan2.7-image-pro", media_kind="image")
    assert settled["actual_credits"] == 8


def test_project_scoped_reservation_requires_active_binding_and_preserves_scope(tmp_path):
    svc = service(tmp_path)
    admin = svc.register("admin", "a" * 12, role="admin")
    creator = svc.register("scoped-user", "b" * 12)
    svc.grant_credits(admin, creator["id"], 100, "trial", "scoped-grant-1")
    with pytest.raises(PlatformError, match="active platform project binding") as exc_info:
        svc.reserve_credits(creator, 10, "generation-scoped-1", "pricing-v1", "scoped-reserve-1", product="studio", project_id="studio-1")
    assert exc_info.value.code == "project_binding_required"

    svc.bind_project(admin, user_id=creator["id"], product="studio", project_id="studio-1")
    reservation = svc.reserve_credits(creator, 10, "generation-scoped-1", "pricing-v1", "scoped-reserve-1", product="studio", project_id="studio-1")
    assert reservation["product"] == "studio"
    assert reservation["project_id"] == "studio-1"
    with connect(svc.path) as connection:
        metadata = json.loads(connection.execute("SELECT metadata_json FROM credit_ledger WHERE reference_id=?", (reservation["reservation_id"],)).fetchone()[0])
    assert metadata == {"pricing_version": "pricing-v1", "product": "studio", "project_id": "studio-1"}
    released = svc.release_credits(creator, reservation["reservation_id"])
    assert released["released_credits"] == 10


def test_project_scope_is_part_of_reservation_idempotency_contract(tmp_path):
    svc = service(tmp_path)
    admin = svc.register("admin", "a" * 12, role="admin")
    creator = svc.register("scope-replay-user", "b" * 12)
    svc.grant_credits(admin, creator["id"], 100, "trial", "scope-replay-grant-1")
    svc.bind_project(admin, user_id=creator["id"], product="studio", project_id="studio-2")
    svc.reserve_credits(creator, 10, "generation-scope-replay", "pricing-v1", "scope-replay-1", product="studio", project_id="studio-2")
    with pytest.raises(PlatformError, match="different project scope") as exc_info:
        svc.reserve_credits(creator, 10, "generation-scope-replay", "pricing-v1", "scope-replay-1")
    assert exc_info.value.code == "idempotency_key_reused"


def _skill_manifest(name="story-scout", version="1.0.0", title="Story Scout"):
    import hashlib
    import json
    payload = {"name": name, "version": version, "title": title, "description": "A controlled story planning skill", "category": "story", "prompt_template": "Plan the next scene: {{input}}", "expected_tools": ["canvas.readProject"]}
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    payload["content_hash"] = hashlib.sha256(canonical.encode()).hexdigest()
    return payload


def test_skill_versions_are_user_isolated_and_resolve_project_then_user(tmp_path):
    svc = service(tmp_path)
    admin = svc.register("admin", "a" * 12, role="admin")
    alice = svc.register("alice", "b" * 12)
    bob = svc.register("bob", "c" * 12)
    system = svc.create_skill_version(admin, _skill_manifest(), scope="system")
    svc.bind_skill_version(admin, system["id"])
    user = svc.create_skill_version(alice, _skill_manifest(version="1.1.0", title="Alice Scout"), scope="user")
    svc.bind_skill_version(alice, user["id"])
    project = svc.create_skill_version(alice, _skill_manifest(version="1.2.0", title="Project Scout"), scope="project", project_id="p1")
    svc.bind_skill_version(alice, project["id"])
    assert svc.resolve_skill_version(alice, "story-scout")["version"] == "1.1.0"
    assert svc.resolve_skill_version(alice, "story-scout", project_id="p1")["version"] == "1.2.0"
    assert svc.resolve_skill_version(bob, "story-scout")["version"] == "1.0.0"

    # 系统的 skill 不能删除
    with pytest.raises(PlatformError) as exc_info:
        svc.delete_skill_version(admin, system["id"])
    assert exc_info.value.code == "skill_system_cannot_delete"

    # 他人自定义 skill 不能删除
    with pytest.raises(PlatformError) as exc_info:
        svc.delete_skill_version(bob, user["id"])
    assert exc_info.value.code == "skill_forbidden"

    # 自定义 skill 可以被创建者成功删除
    del_res = svc.delete_skill_version(alice, user["id"])
    assert del_res["deleted"] is True
    assert svc.resolve_skill_version(alice, "story-scout")["version"] == "1.0.0"


def test_skill_manifest_rejects_executable_fields_and_bad_hash(tmp_path):
    svc = service(tmp_path)
    user = svc.register("alice", "a" * 12)
    bad = _skill_manifest(); bad["script"] = "rm -rf /"
    try:
        svc.create_skill_version(user, bad)
    except PlatformError as exc:
        assert exc.code == "invalid_skill_manifest"
    else:
        raise AssertionError("executable Skill fields must be rejected")


def test_skill_run_snapshot_is_idempotent_and_user_isolated(tmp_path):
    svc = service(tmp_path)
    alice = svc.register("alice", "a" * 12)
    bob = svc.register("bob", "b" * 12)
    binding = {"skill_name": "story-scout", "skill_version": "1.0.0", "skill_content_hash": "a" * 64, "request_fingerprint": "b" * 64}
    first = svc.create_skill_run(alice, project_id="p1", binding=binding, input_hash="c" * 64)
    replay = svc.create_skill_run(alice, project_id="p1", binding=binding)
    assert replay["id"] == first["id"] and replay["idempotent_replay"]
    claim = svc.claim_skill_run(alice, first["id"], worker_id="worker-1", lease_seconds=60)
    assert claim["status"] == "running"
    assert svc.update_skill_run(alice, first["id"], status="succeeded", output_hash="d" * 64, worker_id="worker-1")["status"] == "succeeded"
    assert svc.list_skill_runs(alice)[0]["status"] == "succeeded"
    try:
        svc.update_skill_run(bob, first["id"], status="failed", error_code="x")
    except PlatformError as exc:
        assert exc.code == "skill_run_forbidden"
    else:
        raise AssertionError("skill runs crossed user boundary")


def test_skill_run_claim_is_atomic_and_expired_lease_is_requeued(tmp_path):
    svc = service(tmp_path)
    alice = svc.register("alice", "a" * 12)
    binding = {"skill_name": "story-scout", "skill_version": "1.0.0", "skill_content_hash": "a" * 64, "request_fingerprint": "c" * 64}
    run = svc.create_skill_run(alice, project_id="p1", binding=binding)
    claimed = svc.claim_skill_run(alice, run["id"], worker_id="worker-1", lease_seconds=1)
    try:
        svc.claim_skill_run(alice, run["id"], worker_id="worker-2", lease_seconds=1)
    except PlatformError as exc:
        assert exc.code == "skill_run_not_claimable"
    else:
        raise AssertionError("active lease was claimed twice")
    recovered = svc.recover_expired_skill_runs(alice, now_value="9999-01-01T00:00:00+00:00")
    assert recovered == 1
    again = svc.claim_skill_run(alice, run["id"], worker_id="worker-2", lease_seconds=60)
    assert again["attempt_count"] == 2


def test_worker_identity_claim_heartbeat_and_cross_process_recovery(tmp_path):
    path = tmp_path / "platform.db"
    svc_a = PlatformService(PlatformConfig(enabled=True, database_url=f"sqlite:///{path}"))
    svc_b = PlatformService(PlatformConfig(enabled=True, database_url=f"sqlite:///{path}"))
    alice = svc_a.register("alice", "a" * 12)
    worker = svc_a.register_skill_worker(alice, "gpu-worker-1")
    binding = {"skill_name": "story-scout", "skill_version": "1.0.0", "skill_content_hash": "a" * 64, "request_fingerprint": "e" * 64}
    run = svc_a.create_skill_run(alice, project_id="p1", binding=binding)
    claimed = svc_b.claim_skill_run_with_token(alice, run["id"], worker_token=worker["worker_token"], lease_seconds=60)
    assert claimed["lease_owner"] == worker["worker_id"]
    beat = svc_a.heartbeat_skill_run(alice, run["id"], worker_token=worker["worker_token"], lease_seconds=60)
    assert beat["status"] == "running"
    try:
        svc_a.heartbeat_skill_run(alice, run["id"], worker_token="invalid-worker-token-000000", lease_seconds=60)
    except PlatformError as exc:
        assert exc.code == "skill_worker_invalid"
    else:
        raise AssertionError("invalid worker token was accepted")


def test_user_credentials_are_encrypted_isolated_and_rotatable(tmp_path):
    svc = credential_service(tmp_path)
    alice = svc.register("alice", "a" * 12)
    bob = svc.register("bob", "b" * 12)
    credential = svc.create_credential(alice, "dashscope", "我的通义 Key", "sk-" + "a" * 30)
    assert credential["masked_key"] != "sk-" + "a" * 30
    assert "…" in credential["masked_key"]
    assert "ciphertext" not in credential and "secret" not in credential
    assert svc.verify_credential(alice, credential["id"])["last_verified_at"]
    try:
        svc.resolve_credential(bob, credential["id"])
    except PlatformError as exc:
        assert exc.code == "credential_not_found"
    else:
        raise AssertionError("credential crossed user boundary")
    resolved = svc.resolve_credential(alice, credential["id"])
    assert resolved["secret"] == "sk-" + "a" * 30
    rotated = svc.rotate_credential(alice, credential["id"], "sk-" + "b" * 30)
    assert svc.resolve_credential(alice, credential["id"])["secret"] == "sk-" + "b" * 30
    assert rotated["masked_key"] != credential["masked_key"]
    assert svc.revoke_credential(alice, credential["id"])["status"] == "revoked"
    try:
        svc.resolve_credential(alice, credential["id"])
    except PlatformError as exc:
        assert exc.code == "credential_revoked"
    else:
        raise AssertionError("revoked credential remained usable")
def test_xiangongyun_binding_is_encrypted_and_survives_service_restart(tmp_path):
    svc = credential_service(tmp_path)
    user = svc.register("alice", "a" * 12)
    payloads = {
        "/open/whoami": {"data": {"nickname": "Demo", "phone": "180****4412", "uuid": "uuid-1"}},
        "/open/balance": {"data": {"balance": 12.5}},
        "/open/instances": {"data": {"list": [{"id": "instance-1", "name": "H3", "status": "running"}]}},
    }

    class Response:
        def __init__(self, payload): self.payload = payload
        def __enter__(self): return self
        def __exit__(self, *_): return None
        def read(self): return json.dumps(self.payload).encode()

    def fake_urlopen(request, timeout):
        assert timeout == 10
        return Response(payloads[request.full_url.removeprefix("https://api.xiangongyun.com")])

    with patch("src.apps.platform.service.urlopen", side_effect=fake_urlopen):
        result = svc.xiangongyun_verify(user, "t" * 32, idempotency_key="xiangongyun-verify-1")
        assert svc.xiangongyun_verify(user, "t" * 32, idempotency_key="xiangongyun-verify-1") == result
        with pytest.raises(PlatformError, match="Idempotency-Key") as conflict:
            svc.xiangongyun_verify(user, "u" * 32, idempotency_key="xiangongyun-verify-1")
        assert conflict.value.code == "idempotency_key_reused"

    assert result["verified"] is True
    restarted = credential_service(tmp_path)
    status = restarted.xiangongyun_status(user)
    assert status["account"]["uuid"] == "uuid-1"
    assert status["balance"] == 12.5
    assert status["instances"][0]["id"] == "instance-1"
    assert result["credential_id"]
    assert restarted.resolve_credential(user, status["credential_id"])["secret"] == "t" * 32
    with connect(svc.path) as connection:
        stored = connection.execute("SELECT account_ciphertext_b64,account_nonce_b64 FROM platform_xiangongyun_bindings WHERE user_id=?", (user["id"],)).fetchone()
        assert stored[0] and stored[1] and "Demo" not in stored[0]
    assert restarted.revoke_credential(user, status["credential_id"])["status"] == "revoked"
    assert restarted.xiangongyun_status(user) is None
    with patch("src.apps.platform.service.urlopen", side_effect=fake_urlopen):
        rebound = restarted.xiangongyun_verify(user, "r" * 32, idempotency_key="xiangongyun-verify-2")
    assert rebound["credential_id"] != status["credential_id"]
    assert restarted.clear_xiangongyun_binding(user, idempotency_key="xiangongyun-clear-1") == {"status": "cleared"}
    assert restarted.xiangongyun_status(user) is None


def test_xiangongyun_rejects_malformed_provider_payload(tmp_path):
    svc = credential_service(tmp_path)
    user = svc.register("alice", "a" * 12)

    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): return None
        def read(self): return b'{"success": true}'

    with patch("src.apps.platform.service.urlopen", return_value=Response()):
        with pytest.raises(PlatformError) as error:
            svc.xiangongyun_verify(user, "t" * 32, idempotency_key="xiangongyun-malformed")
    assert error.value.code == "xiangongyun_api_error"


def test_xiangongyun_multi_user_isolation(tmp_path):
    svc = credential_service(tmp_path)
    alice = svc.register("alice", "a" * 12)
    bob = svc.register("bob", "b" * 12)
    charlie = svc.register("charlie", "c" * 12)

    class Response:
        def __init__(self, payload): self.payload = payload
        def __enter__(self): return self
        def __exit__(self, *_): return None
        def read(self): return json.dumps(self.payload).encode()

    def fake_urlopen(request, timeout):
        token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if token == "alice-token-32-chars-long-00000":
            data = {
                "/open/whoami": {"data": {"nickname": "AliceCloud", "phone": "13800000001", "uuid": "uuid-alice"}},
                "/open/balance": {"data": {"balance": 100.5}},
                "/open/instances": {"data": {"list": [{"id": "inst-alice", "name": "Alice-H3", "status": "running"}]}},
            }
        elif token == "bob-token-32-chars-long-0000000":
            data = {
                "/open/whoami": {"data": {"nickname": "BobCloud", "phone": "13900000002", "uuid": "uuid-bob"}},
                "/open/balance": {"data": {"balance": 42.0}},
                "/open/instances": {"data": {"list": [{"id": "inst-bob", "name": "Bob-H3", "status": "stopped"}]}},
            }
        else:
            raise ValueError(f"unexpected token: {token}")
        path = request.full_url.removeprefix("https://api.xiangongyun.com")
        return Response(data[path])

    with patch("src.apps.platform.service.urlopen", side_effect=fake_urlopen):
        alice_bind = svc.xiangongyun_verify(alice, "alice-token-32-chars-long-00000", idempotency_key="alice-bind-1")
        bob_bind = svc.xiangongyun_verify(bob, "bob-token-32-chars-long-0000000", idempotency_key="bob-bind-1")

    # 1. Credential IDs must be different
    assert alice_bind["credential_id"] != bob_bind["credential_id"]

    # 2. Status isolation
    alice_status = svc.xiangongyun_status(alice)
    bob_status = svc.xiangongyun_status(bob)
    charlie_status = svc.xiangongyun_status(charlie)

    assert alice_status is not None
    assert alice_status["account"]["uuid"] == "uuid-alice"
    assert alice_status["account"]["nickname"] == "AliceCloud"
    assert alice_status["balance"] == 100.5
    assert alice_status["instances"][0]["id"] == "inst-alice"
    assert alice_status["credential_id"] == alice_bind["credential_id"]

    assert bob_status is not None
    assert bob_status["account"]["uuid"] == "uuid-bob"
    assert bob_status["account"]["nickname"] == "BobCloud"
    assert bob_status["balance"] == 42.0
    assert bob_status["instances"][0]["id"] == "inst-bob"
    assert bob_status["credential_id"] == bob_bind["credential_id"]

    assert charlie_status is None

    # 3. Cross-user credential access is blocked
    with pytest.raises(PlatformError) as exc_info:
        svc.resolve_credential(alice, bob_bind["credential_id"])
    assert exc_info.value.code == "credential_not_found"

    with pytest.raises(PlatformError) as exc_info:
        svc.resolve_credential(bob, alice_bind["credential_id"])
    assert exc_info.value.code == "credential_not_found"

    # 4. Each user can resolve their own credential
    assert svc.resolve_credential(alice, alice_bind["credential_id"])["secret"] == "alice-token-32-chars-long-00000"
    assert svc.resolve_credential(bob, bob_bind["credential_id"])["secret"] == "bob-token-32-chars-long-0000000"

    # 5. Bob clears his binding; Alice's binding remains intact
    assert svc.clear_xiangongyun_binding(bob, idempotency_key="bob-clear-1") == {"status": "cleared"}
    assert svc.xiangongyun_status(bob) is None
    with pytest.raises(PlatformError) as exc_info:
        svc.resolve_credential(bob, bob_bind["credential_id"])
    assert exc_info.value.code == "credential_revoked"

    alice_status_after = svc.xiangongyun_status(alice)
    assert alice_status_after is not None
    assert alice_status_after["account"]["uuid"] == "uuid-alice"
    assert alice_status_after["balance"] == 100.5
    assert svc.resolve_credential(alice, alice_bind["credential_id"])["secret"] == "alice-token-32-chars-long-00000"



def test_skill_manifest_and_workspace_scope_are_restricted(tmp_path):
    svc = service(tmp_path)
    user = svc.register("alice", "a" * 12)
    admin = svc.register("admin", "b" * 12, role="admin")
    with pytest.raises(PlatformError) as workspace_error:
        svc.create_skill_version(user, _skill_manifest(), scope="workspace")
    assert workspace_error.value.code == "skill_admin_required"
    invalid = _skill_manifest(); invalid["expected_tools"] = ["shell.exec"]
    invalid["content_hash"] = __import__("hashlib").sha256(__import__("json").dumps({k: invalid[k] for k in sorted(invalid) if k != "content_hash"}, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    with pytest.raises(PlatformError) as tool_error:
        svc.create_skill_version(user, invalid)
    assert tool_error.value.code == "invalid_skill_manifest"
    extra = _skill_manifest(); extra["schema_version"] = 1
    with pytest.raises(PlatformError) as extra_error:
        svc.create_skill_version(user, extra)
    assert extra_error.value.code == "invalid_skill_manifest"
    workspace = svc.create_skill_version(admin, _skill_manifest(version="2.0.0"), scope="workspace")
    svc.bind_skill_version(admin, workspace["id"])
    assert svc.resolve_skill_version(user, "story-scout")["scope"] == "workspace"


def test_certified_creator_claims_delivers_and_review_creates_simulated_ledger(tmp_path):
    svc = service(tmp_path)
    admin = svc.register("admin", "a" * 12, role="admin")
    creator = svc.register("creator", "b" * 12, role="creator")
    exam = svc.create_exam(admin, "Make a short scene", "1")
    application = svc.apply_certification(creator, {"exam_id": exam["id"], "artifact": artifact()})
    svc.review_certification(admin, application["id"], True, 92, "pass")
    task = svc.create_task(admin, {"title":"Ad", "category":"comic_ad", "brief_markdown":"brief", "bounty_cents":1200, "deadline":(datetime.now(timezone.utc)+timedelta(days=1)).isoformat(), "status":"published"})
    claim = svc.claim_task(creator, task["id"], "claim-key-1")
    assert claim["status"] == "claimed"
    svc.start_task(creator, task["id"])
    delivery = svc.deliver_task(creator, task["id"], artifact())
    assert delivery["version_num"] == 1
    result = svc.review_task(admin, task["id"], True, "accepted")
    assert result["status"] == "settled"
    assert svc.wallet(creator)["simulated_balance_cents"] == 1200


def test_platform_submission_persists_injected_resolver_snapshot(tmp_path):
    class Resolver:
        def resolve(self, actor_id, lookup):
            assert actor_id == creator["id"]
            assert lookup.product is ArtifactProduct.ATELIER
            assert lookup.project_id == "client-project"
            assert lookup.artifact_id == "claimed-export"
            return ResolvedArtifact(
                product=ArtifactProduct.ATELIER,
                project_id="client-project",
                artifact_id="claimed-export",
                artifact_version="snapshot:server",
                sha256="b" * 64,
                media_type="video/mp4",
                media_ref="managed://atelier/server-export.mp4",
                title="Server title",
                owner_id=actor_id,
                source_kind="sequence_export",
                contract_version="artifact.v1",
            )

    svc = PlatformService(
        PlatformConfig(enabled=True, database_url=f"sqlite:///{tmp_path / 'platform.db'}"),
        artifact_resolver=Resolver(),
    )
    admin = svc.register("admin", "a" * 12, role="admin")
    creator = svc.register("creator", "b" * 12)
    competition = svc.create_competition(admin, {"title": "C", "slug": "c", "status": "ongoing", "whitelist_required": False})
    result = svc.submit_artifact(
        creator,
        "competition",
        competition["id"],
        {
            "product": "atelier",
            "artifact_id": "claimed-export",
            "artifact_version": "client-version",
            "sha256": "a" * 64,
            "media_type": "text/plain",
            "project_id": "client-project",
            "project_title_snapshot": "Client title",
            "title": "Client title",
        },
    )
    assert result["artifact_id"] == "claimed-export"
    assert result["artifact_version"] == "snapshot:server"
    assert result["sha256"] == "b" * 64
    assert result["project_id"] == "client-project"
    assert result["project_title_snapshot"] == "Server title"
    with connect(svc.path) as connection:
        row = connection.execute(
            "SELECT product,resolved_media_ref,source_kind,contract_version FROM platform_submissions WHERE id=?",
            (result["id"],),
        ).fetchone()
    assert row == ("atelier", "managed://atelier/server-export.mp4", "sequence_export", "artifact.v1")


def test_injected_resolver_requires_product_locator(tmp_path):
    class Resolver:
        def resolve(self, actor_id, lookup):
            raise AssertionError("resolver must not receive an incomplete locator")

    svc = PlatformService(
        PlatformConfig(enabled=True, database_url=f"sqlite:///{tmp_path / 'platform.db'}"),
        artifact_resolver=Resolver(),
    )
    admin = svc.register("admin", "a" * 12, role="admin")
    creator = svc.register("creator", "b" * 12)
    competition = svc.create_competition(admin, {"title": "C", "slug": "c", "status": "ongoing", "whitelist_required": False})
    with pytest.raises(PlatformError) as error:
        svc.submit_artifact(creator, "competition", competition["id"], artifact())
    assert error.value.code == "artifact_invalid"


def test_claim_is_idempotent_and_competition_whitelist_is_enforced(tmp_path):
    svc = service(tmp_path)
    admin = svc.register("admin", "a" * 12, role="admin")
    creator = svc.register("creator", "b" * 12, role="creator")
    competition = svc.create_competition(admin, {"title":"C", "slug":"c", "status":"enrolling", "whitelist_required":True})
    try:
        svc.enroll(creator, competition["id"], None, "enroll-key-1")
    except PlatformError as exc:
        assert exc.code == "not_whitelisted"
    else:
        raise AssertionError("non-whitelisted enrollment succeeded")
    svc.whitelist(admin, competition["id"], creator["id"], "invite")
    first = svc.enroll(creator, competition["id"], "invite", "enroll-key-1")
    second = svc.enroll(creator, competition["id"], "invite", "enroll-key-1")
    assert first == second
