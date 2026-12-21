"""Real ephemeral PostgreSQL, in-process ASGI, simulated external side effects."""

import base64
import hashlib
import json
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests
from fastapi.testclient import TestClient

if os.environ.get("LUMENX_TEST_POSTGRES") == "1":
    import psycopg
else:
    pytest.skip("requires isolated runner --postgres", allow_module_level=True)
from services.h3_gateway.api import BASE, create_app
from services.h3_gateway.mocks import MockComfyUI
from services.h3_gateway.runtime import ORIGIN, Management, Profile, Runtime
from services.h3_gateway.store import Store
from services.h3_gateway.worker import Worker
from src.core.h3_execution_backend import H3GatewayHttpClient
from src.core.h3_gateway_contract import H3CreateRequest, H3GatewayError, H3InputMedia

IMAGE = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII="
)
REQUEST = H3CreateRequest(
    model="xiangongyun-h3-r2v",
    mode="reference-to-video",
    prompt="private-scene",
    reference_image=H3InputMedia(
        media_id="frame.png",
        mime_type="image/png",
        size_bytes=len(IMAGE),
        sha256=hashlib.sha256(IMAGE).hexdigest(),
    ),
    duration_sec=5,
    resolution="768p",
    lumenx_request_id="request1",
    lumenx_attempt_id="attempt1",
)
AUTH = {"Authorization": "Bearer test-a"}


@pytest.fixture(scope="module")
def cluster():
    root = Path(os.environ["LUMENX_TEST_ISOLATION_ROOT"])
    return psycopg.conninfo.make_conninfo(
        host=str(root / "pgdata"), user="offline", dbname="offline"
    )


@pytest.fixture
def store(cluster):
    store = Store(cluster)
    store.initialize()
    with store.connect() as db:
        db.execute("TRUNCATE generation_tasks,mock_prompts CASCADE")
        db.execute("UPDATE mock_instances SET status='shutdown', release_calls=0")
    return store


def api(store):
    return TestClient(create_app(store, {"test-a": "a", "test-b": "b"}))


def create(store, key="key"):
    return store.create("a", key, REQUEST, IMAGE).task_id


def reach(store, worker, task, phase):
    for _ in range(12):
        if store.get("a", task).phase == phase:
            return
        assert worker.run_once() == task
    pytest.fail("phase not reached")


def test_http_restart_and_output(store, cluster):
    with api(store) as http:
        assert http.get("/v1/health").status_code == 200
        assert http.get("/v1/models", headers=AUTH).json()["models"][0][
            "durations"
        ] == [5, 15]
        fields = REQUEST.model_dump(mode="json", exclude={"reference_image"})
        fields["generate_audio"] = "true"
        result = http.post(
            BASE,
            headers={**AUTH, "Idempotency-Key": "key"},
            data=fields,
            files={"reference_image": ("frame.png", IMAGE, "image/png")},
        )
        assert result.status_code == 200, result.text
        task = result.json()["task_id"]
        assert create(store) == task
        assert http.get(f"{BASE}/{task}/output", headers=AUTH).status_code == 502
    reach(store, Worker(store), task, "inference")
    restarted = Store(cluster)
    worker = Worker(restarted)
    reach(restarted, worker, task, "output_persisted")
    assert worker.run_once() == task
    assert Worker(store).run_once() == task
    assert worker.run_once() is None
    with api(restarted) as http:
        response = http.get(f"{BASE}/{task}", headers=AUTH).json()
        assert (response["generation_status"], response["release_status"]) == (
            "succeeded",
            "released",
        )
        assert response["cost"]["amount"] is None
        mp4 = http.get(f"{BASE}/{task}/output", headers=AUTH)
        assert mp4.headers["content-type"] == "video/mp4"
        assert hashlib.sha256(mp4.content).hexdigest() == response["output"]["sha256"]
        assert "private-scene" not in str(response)
        with store.connect() as db:
            assert (
                db.execute("SELECT count(*) AS n FROM mock_prompts").fetchone()["n"]
                == 1
            )
            db.execute("UPDATE task_outputs SET expires_at=now()-interval '1 hour'")
        assert http.get(f"{BASE}/{task}/output", headers=AUTH).status_code == 410
        assert store.get("a", task).generation_status == "succeeded"


def test_auth_and_invalid_input(store):
    task = create(store)
    with api(store) as http:
        assert http.get(BASE + "/" + task).status_code == 401
        assert (
            http.get(
                BASE + "/" + task, headers={**AUTH, "X-Tenant-Scope": "b"}
            ).status_code
            == 403
        )
        assert (
            http.post(
                f"{BASE}/{task}/cancel", headers={"Authorization": "Bearer test-b"}
            ).status_code
            == 404
        )
        result = http.post(
            BASE,
            headers={**AUTH, "Idempotency-Key": "key"},
            data={"prompt": "private-scene"},
            files={"reference_image": ("bad", b"bad", "image/png")},
        )
        assert result.status_code == 426 and "private-scene" not in result.text
        assert (
            http.post(f"{BASE}/{task}/cancel", headers=AUTH).json()["generation_status"]
            == "cancelled"
        )
        assert Worker(store).run_once() is None


def test_concurrent_admission(store):
    with ThreadPoolExecutor(4) as pool:
        assert len(set(pool.map(lambda _: create(store), range(8)))) == 1
    with pytest.raises(H3GatewayError) as error:
        store.create(
            "a", "key", REQUEST.model_copy(update={"prompt": "another"}), IMAGE
        )
    assert error.value.status == 409
    assert store.create("b", "key", REQUEST, IMAGE).task_id != create(store)


def test_two_workers_and_missing_submit_receipt(store):
    task, worker = create(store), Worker(store)
    reach(store, worker, task, "input_upload")
    entered, resume = Event(), Event()
    submit = worker.comfy.submit

    def lost(task):
        submit(task)
        entered.set()
        resume.wait(5)
        raise TimeoutError("private-scene")

    worker.comfy.submit = lost
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(worker.run_once)
        assert entered.wait(5)
        assert Worker(store).run_once() is None
        resume.set()
        future.result()
    assert store.get("a", task).generation_status == "uncertain"
    assert Worker(store).run_once() is None
    with store.connect() as db:
        assert db.execute("SELECT count(*) AS n FROM mock_prompts").fetchone()["n"] == 1
        assert "private-scene" not in str(
            db.execute("SELECT * FROM task_events").fetchall()
        )


def test_lost_release_blocks_reuse(store):
    task, worker = create(store), Worker(store)
    reach(store, worker, task, "output_persisted")
    release = worker.management.release

    def lost(name):
        release(name)
        raise TimeoutError()

    worker.management.release = lost
    worker.run_once()
    result = store.get("a", task)
    assert (
        result.generation_status == "succeeded"
        and result.release_status == "unconfirmed"
    )
    assert result.error.code == "release_unconfirmed"
    other = create(store, "other")
    assert Worker(store).run_once() is None
    assert store.get("a", other).generation_status == "queued"
    with store.connect() as db:
        assert (
            db.execute("SELECT release_calls FROM mock_instances").fetchone()[
                "release_calls"
            ]
            == 1
        )


def test_object_write_failure(store):
    task, worker = create(store), Worker(store)
    reach(store, worker, task, "output_fetch")
    store.objects.put = Mock(side_effect=OSError("disk full"))
    worker.run_once()
    assert store.get("a", task).generation_status == "failed"
    assert store.get("a", task).output is None
    worker.run_once()
    assert store.get("a", task).release_status == "released"


def test_post_submit_cancel_still_queries_original(store):
    task, worker = create(store), Worker(store)
    reach(store, worker, task, "inference")
    assert store.cancel("a", task).generation_status == "running"
    Worker(store).run_once()
    assert store.get("a", task).generation_status == "cancelled"
    Worker(store).run_once()
    assert store.get("a", task).release_status == "released"
    with store.connect() as db:
        assert db.execute("SELECT polls FROM mock_prompts").fetchall() == [{"polls": 1}]


class SimulatedCrash(BaseException):
    pass


@pytest.mark.parametrize("operation", ["submit", "release"])
def test_crash_after_external_action_before_receipt(store, cluster, operation):
    task, worker = create(store), Worker(store)
    reach(
        store,
        worker,
        task,
        "input_upload" if operation == "submit" else "output_persisted",
    )
    adapter = worker.comfy if operation == "submit" else worker.management
    original = getattr(adapter, operation)

    def crash(*args):
        original(*args)
        raise SimulatedCrash()

    setattr(adapter, operation, crash)
    with pytest.raises(SimulatedCrash):
        worker.run_once()
    restarted = Worker(Store(cluster))
    assert restarted.run_once() == task
    assert restarted.run_once() is None
    result = store.get("a", task)
    assert result.release_status == "unconfirmed"
    assert result.generation_status == (
        "uncertain" if operation == "submit" else "succeeded"
    )
    with store.connect() as db:
        assert db.execute("SELECT count(*) AS n FROM mock_prompts").fetchone()["n"] == 1
        assert db.execute("SELECT release_calls FROM mock_instances").fetchone()[
            "release_calls"
        ] == int(operation == "release")


def test_original_prompt_after_query_failure(store):
    task, worker = create(store), Worker(store)
    reach(store, worker, task, "inference")
    worker.comfy.history = Mock(side_effect=TimeoutError("private-scene"))
    worker.run_once()
    assert store.get("a", task).error.code == "provider_query_unavailable"
    again = Worker(store)
    again.comfy.history = Mock(wraps=again.comfy.history)
    again.run_once()
    assert again.comfy.history.call_args == worker.comfy.history.call_args
    assert store.get("a", task).phase == "output_fetch"


def test_no_second_lease_until_confirmed(store):
    first, second = create(store), create(store, "second")
    worker = Worker(store)
    reach(store, worker, first, "instance_ready")
    store.cancel("a", first)
    worker.run_once()
    assert store.get("a", first).release_status == "releasing"
    assert worker.run_once() == first
    assert store.get("a", first).release_status == "released"
    assert worker.run_once() == second


def test_safe_api_failure(store):
    with api(store) as http:
        store.get = Mock(side_effect=RuntimeError("private-scene"))
        response = http.get(BASE + "/xgy_task_123456", headers=AUTH)
        assert response.status_code == 503 and response.json()["error"]["retryable"]
        assert "private-scene" not in response.text


class InProcessGateway(requests.adapters.BaseAdapter):
    """Pass the actual G1 prepared multipart request to ASGI without opening a port."""

    def __init__(self, http):
        self.http = http

    def send(self, request, **kwargs):
        raw = self.http.request(
            request.method,
            request.path_url,
            content=request.body,
            headers=dict(request.headers),
        )
        response = requests.Response()
        response.status_code = raw.status_code
        response.headers.update(raw.headers)
        response._content = raw.content
        response._content_consumed = True
        response.url = request.url
        return response

    def close(self):
        pass


def test_atelier_to_postgres_and_back(store, tmp_path):
    from tests.test_atelier_h3_gateway import admit, advance, opened

    with api(store) as gateway, requests.Session() as session:
        session.trust_env = False
        session.mount("https://gateway.invalid/", InProcessGateway(gateway))
        client = H3GatewayHttpClient(
            "https://gateway.invalid", "test-a", session=session
        )
        assert client.models().models[0].max_input_images == 1
        with opened(tmp_path, client, tenant="a") as (http, dispatcher, _):
            url = admit(http)
            task = advance(http, url)["provider_execution"]["gateway_task_id"]
            assert task
            reach(store, Worker(store), task, "output_persisted")
            assert dispatcher.run_once()[0] == "query"
            assert dispatcher.run_once()[0] == "fetch"
            ack = http.get(url).json()
            assert ack["attempt"]["status"] == "completed"
            assert (
                tmp_path / ack["candidate"]["video_url"]
            ).read_bytes() == store.download("a", task)


def test_ambiguous_boot_does_not_reallocate(store):
    worker = Worker(store)
    task = create(store)
    worker.run_once()
    worker.management.status = Mock(side_effect=TimeoutError())
    worker.run_once()
    assert store.get("a", task).release_status == "unconfirmed"
    create(store, "second")
    assert Worker(store).run_once() is None


def test_partial_object_write_rolls_back(store):
    task, worker = create(store), Worker(store)
    reach(store, worker, task, "output_fetch")
    original = store.objects.put

    def incomplete(db, task_id, kind, content):
        original(db, task_id, kind, content[:-1])

    store.objects.put = incomplete
    worker.run_once()
    assert store.get("a", task).generation_status == "failed"
    with store.connect() as db:
        assert (
            db.execute("SELECT * FROM gateway_objects WHERE kind='output'").fetchone()
            is None
        )
        assert db.execute("SELECT * FROM task_outputs").fetchone() is None


def test_reject_management_fields_and_invalid_image(store):
    with api(store) as http:
        fields = REQUEST.model_dump(
            mode="json", exclude={"reference_image", "generate_audio"}
        )
        for extra, payload in [({"instance_id": "unsafe"}, IMAGE), ({}, b"bad image")]:
            result = http.post(
                BASE,
                headers={**AUTH, "Idempotency-Key": "key"},
                data={**fields, **extra},
                files={"reference_image": ("frame.png", payload, "image/png")},
            )
            assert result.status_code == 422 and "private-scene" not in result.text
    assert Worker(store).run_once() is None


@pytest.fixture
def cloud(store, cluster, monkeypatch, tmp_path):
    profile = Profile.load(
        {
            "H3_XGY_INSTANCE": "gpu-1",
            "H3_XGY_MAX_CNY_HOUR": "4",
            "H3_XGY_COMFY_TOKEN": "private-inference",
        }
    )
    live = Store(cluster, profile=profile)
    state = SimpleNamespace(
        status="shutdown", calls=Counter(), failure="", store=live, profile=profile
    )

    def worker():
        return Worker(
            live,
            management=Management(profile, "private-management"),
            comfy=Runtime(profile),
        )

    state.worker = worker

    def request(session, method, url, **kw):
        assert not session.trust_env and not kw["allow_redirects"]
        cloud_api = "https://api.xiangongyun.com/open/"
        control = url.startswith(cloud_api)
        assert control or url.startswith(ORIGIN + "/")
        assert kw["headers"]["Authorization"] == (
            "Bearer private-management" if control else "Bearer private-inference"
        )
        path = url.removeprefix(cloud_api if control else ORIGIN)
        state.calls[path] += 1
        response = requests.Response()
        response.status_code = 200
        response._content_consumed = True
        if path == "instances":
            item = {
                "id": "gpu-1",
                "image_id": profile.contract.image_id,
                "data_center_id": 1,
                "gpu_used": 1,
                "gpu_model": "RTX 4090 D 48G",
                "status": state.status,
            }
            if state.failure == "image":
                item["image_id"] = "wrong"
            data = {"data": {"list": [item]}}
        elif path == "gpus":
            data = {
                "data": [
                    {
                        "gpu_model": "RTX 4090 D 48G",
                        "gpu_memory": 48,
                        "price_per_hour": 2,
                        "data_centers": [{"data_center_id": 1, "available": 1}],
                    }
                ]
            }
        elif path == "balance":
            data = {"data": {"balance": 5 if state.failure == "budget" else 10}}
        elif path == "image/" + profile.contract.image_id:
            data = {"data": {"price": 1}}
        elif path in ("instance/boot", "instance/shutdown_release_gpu"):
            assert method.upper() == "POST" and kw["json"]["id"] == "gpu-1"
            if path == "instance/boot" and state.failure == "boot_reject":
                data = {"success": False, "msg": "private-stock"}
            else:
                state.status = "booting" if path == "instance/boot" else "stopping"
                if state.failure == path:
                    raise requests.Timeout("private-management")
                data = {"success": True}
        elif path == "/object_info":
            data = {
                n["class_type"]: {"input": {"required": dict.fromkeys(n["inputs"])}}
                for n in profile.contract.profile["workflow"].values()
            }
            data.update(
                json.loads(
                    (
                        Path(__file__).with_name("fixtures")
                        / "xiangongyun_h3_object_info.json"
                    ).read_text()
                )
            )
            if state.failure == "ready":
                data = {}
        elif path == "/upload/image":
            name, image = kw["files"]["image"]
            assert image == IMAGE and name.endswith("_1.png")
            data = {"type": "input", "name": name}
        elif path == "/prompt":
            graph = kw["json"]["prompt"]
            assert graph["268"]["inputs"]["value"] == REQUEST.prompt
            assert graph["294"]["inputs"]["value"] == 5
            assert "_1.png" in json.dumps(graph)
            if state.failure == path:
                raise requests.Timeout("private-scene")
            if state.failure == "reject":
                response.status_code = 400
            data = (
                {"error": "private-scene"}
                if response.status_code == 400
                else {"prompt_id": "original"}
            )
        elif path == "/history/original":
            data = {
                "original": {
                    "status": {
                        "completed": True,
                        "status_str": "error"
                        if state.failure == "terminal"
                        else "success",
                    },
                    "outputs": {
                        "270": {"gifs": [{"filename": "result.mp4", "type": "output"}]}
                    },
                }
            }
            if state.failure == "pending":
                data = {}
        elif path == "/view":
            assert kw["params"]["filename"] == "result.mp4"
            target = tmp_path / "video.mp4"
            MockComfyUI(store).fetch("original", REQUEST, target)
            response._content = target.read_bytes()
            return response
        else:
            pytest.fail(path)
        response._content = json.dumps(data).encode()
        return response

    monkeypatch.setattr(requests.Session, "request", request)
    return state


def test_g3_roundtrip(cloud, store, cluster, caplog):
    live = cloud.store
    with api(live) as http:
        assert http.get("/v1/health").status_code == 200
        assert http.get("/v1/models", headers=AUTH).json()["models"] == []
    assert not cloud.calls
    task = create(live)
    assert Worker(store).run_once() is None
    with pytest.raises(H3GatewayError):
        store.get("a", task)
    other = Profile.load({"H3_XGY_INSTANCE": "gpu-1", "H3_XGY_MAX_CNY_HOUR": "3"})
    assert (
        Worker(
            Store(cluster, profile=other),
            management=Management(other, "private-management"),
            comfy=Runtime(other),
        ).run_once()
        is None
    )
    cloud.failure = "instance/boot"
    cloud.worker().run_once()
    cloud.worker().run_once()
    assert not cloud.calls["/object_info"]
    cloud.status = "running"
    cloud.failure = "ready"
    cloud.worker().run_once()
    assert not cloud.calls["/upload/image"]
    cloud.failure = ""
    reach(live, cloud.worker(), task, "inference")
    cloud.failure = "pending"
    cloud.worker().run_once()
    cloud.failure = ""
    reach(live, cloud.worker(), task, "release_confirming")
    cloud.worker().run_once()
    result = live.get("a", task)
    assert (
        result.release_status == "releasing" and result.generation_status == "succeeded"
    )
    assert hashlib.sha256(live.download("a", task)).hexdigest() == result.output.sha256
    cloud.status = "shutdown"
    cloud.worker().run_once()
    assert live.get("a", task).release_status == "released"
    assert hashlib.sha256(live.download("a", task)).hexdigest() == result.output.sha256
    query = (
        Path(__file__).resolve().parents[1] / "services/h3_gateway/g4-evidence.sql"
    ).read_text()
    query = (
        query[query.index("SELECT t.") : query.index(";\nCOMMIT")]
        .replace(":'tenant'", "%s")
        .replace(":'task'", "%s")
    )
    with live.connect() as db:
        proof = db.execute(query, ("a", task)).fetchone()
        assert (
            proof["stored_hash_matches"]
            and proof["persisted_before_release"]
            and proof["shutdown_confirmed"]
        )
        assert proof["cost_amount"] is None and "private-" not in str(proof)
        assert db.execute(query, ("b", task)).fetchone() is None
    assert (
        cloud.calls["instance/boot"]
        == cloud.calls["/prompt"]
        == cloud.calls["instance/shutdown_release_gpu"]
        == 1
    )
    with live.connect() as db:
        assert (
            db.execute("SELECT runtime_binding FROM generation_tasks").fetchone()[
                "runtime_binding"
            ]
            == cloud.profile.binding
        )
        events = str(db.execute("SELECT * FROM task_events").fetchall())
    assert "private-" not in events + caplog.text


def test_g3_explicit_boot_rejection_releases_slot(cloud):
    live = cloud.store
    task = create(live)
    cloud.failure = "boot_reject"
    cloud.worker().run_once()
    result = live.get("a", task)
    assert (result.generation_status, result.release_status) == ("failed", "released")
    assert result.error.code == "instance_unavailable"
    with live.connect() as db:
        lease = db.execute(
            "SELECT released_at,last_observed_status FROM instance_leases WHERE task_id=%s",
            (task,),
        ).fetchone()
        assert lease["released_at"] is not None
        assert lease["last_observed_status"] == "shutdown"
    assert cloud.calls["instance/boot"] == 1
    assert "instance/shutdown_release_gpu" not in cloud.calls
    assert "/prompt" not in cloud.calls
    cloud.failure = ""
    assert create(live, "next-key") != task


@pytest.mark.parametrize(
    "failure",
    [
        "image",
        "budget",
        "/prompt",
        "terminal",
        "reject",
        "instance/shutdown_release_gpu",
        "ready",
        "pending",
    ],
)
def test_g3_failures(cloud, failure):
    live = cloud.store
    task = create(live)
    cloud.failure = failure
    worker = cloud.worker()
    worker.run_once()
    if failure in ("image", "budget"):
        assert (
            not cloud.calls["instance/boot"]
            and live.get("a", task).generation_status == "failed"
        )
        return
    cloud.status = "running"
    if failure in ("ready", "pending"):
        if failure == "pending":
            reach(live, worker, task, "inference")
        with live.connect() as db:
            db.execute(
                "UPDATE generation_tasks SET started_at=now()-interval '2 hours',inference_started_at=now()-interval '2 hours'"
            )
    for _ in range(9):
        cloud.worker().run_once()
    result = live.get("a", task)
    if failure in ("/prompt", "instance/shutdown_release_gpu"):
        assert result.release_status == "unconfirmed"
        assert result.generation_status == (
            "uncertain" if failure == "/prompt" else "succeeded"
        )
        with pytest.raises(H3GatewayError, match="task_state_conflict"):
            create(live, "blocked")
        assert worker.run_once() is None
    else:
        assert result.generation_status == (
            "uncertain" if failure == "pending" else "failed"
        )
        assert result.release_status == "releasing"
    assert cloud.calls["/prompt"] == int(failure != "ready")
    assert cloud.calls["instance/shutdown_release_gpu"] == int(failure != "/prompt")


def test_g3_release_timeout_keeps_lease(cloud):
    task = create(cloud.store)
    worker = cloud.worker()
    worker.run_once()
    cloud.store.cancel("a", task)
    cloud.status = "running"
    worker.run_once()
    with cloud.store.connect() as db:
        db.execute(
            "UPDATE generation_tasks SET release_started_at=now()-interval '4 minutes'"
        )
    worker.run_once()
    assert cloud.store.get("a", task).release_status == "unconfirmed"
    assert not cloud.calls["/prompt"]
    assert cloud.calls["instance/shutdown_release_gpu"] == 1
    assert worker.run_once() is None


def test_g3_guardrails(cloud, monkeypatch):
    from services.h3_gateway import __main__, runtime

    for change in ({"duration_sec": 15}, {"generate_audio": False}):
        with pytest.raises(H3GatewayError):
            cloud.store.create("a", "key", REQUEST.model_copy(update=change), IMAGE)
    manager = cloud.worker().management
    with pytest.raises(ValueError):
        manager.release("gpu-2")
    with pytest.raises(ValueError):
        manager._get("https://example.invalid/open/instances")
    with pytest.raises(ValueError):
        Worker(cloud.store)
    env = {
        "H3_XGY_INSTANCE": "gpu-1",
        "H3_XGY_MAX_CNY_HOUR": "3",
        "H3_XGY_DSN": "dbname=invalid",
    }
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("H3_XGY_ALLOW_PAID", raising=False)
    monkeypatch.setattr(
        __main__.sys, "argv", ["gateway", "step", "--backend", "xiangongyun"]
    )
    with pytest.raises(SystemExit) as exc:
        __main__.main()
    assert exc.value.code == 2
    monkeypatch.setattr(runtime, "DIGEST", "0" * 64)
    with pytest.raises(ValueError):
        Profile.load(env)
    assert not cloud.calls


def test_g4_one_in_flight_and_replay(cloud):
    live = cloud.store

    def submit(key):
        try:
            return create(live, key)
        except H3GatewayError as error:
            assert error.status == 409
            return None

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(submit, ["one", "two"]))
    assert results.count(None) == 1
    index = 0 if results[0] else 1
    assert create(live, ["one", "two"][index]) == results[index]
    live.cancel("a", results[index])
    assert create(live, "next")
    assert not cloud.calls


def test_g4_no_boot_preflight(cloud, cluster, monkeypatch):
    from services.h3_gateway.preflight import check

    env = {
        "H3_XGY_DSN": cluster,
        "H3_XGY_INSTANCE": "gpu-1",
        "H3_XGY_MAX_CNY_HOUR": "4",
        "H3_XGY_ACCESS_TOKEN": "private-management",
    }
    monkeypatch.setattr(
        "services.h3_gateway.preflight.shutil.which", lambda name: "/bin/" + name
    )
    result = check(env, "worker", remote=False)
    assert result["status"] == "local_pass" and not cloud.calls
    result = check(env, "worker", remote=True)
    assert result["status"] == "readonly_pass"
    assert set(cloud.calls) == {
        "instances",
        "gpus",
        "balance",
        "image/" + cloud.profile.contract.image_id,
    }
    assert "private-management" not in json.dumps(result)
    with cloud.store.connect() as db:
        assert (
            db.execute("SELECT count(*) AS n FROM generation_tasks").fetchone()["n"]
            == 0
        )
    cloud.calls.clear()
    create(cloud.store)
    assert check(env, "worker", remote=True)["status"] == "blocked"
    assert not cloud.calls


def test_g4_preflight_api_role_does_not_require_lease_privileges(cluster):
    from services.h3_gateway.preflight import database_ready

    root = Path(os.environ["LUMENX_TEST_ISOLATION_ROOT"])
    admin_dsn = psycopg.conninfo.make_conninfo(
        host=str(root / "pgdata"), user="fixture_admin", dbname="offline"
    )
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute("CREATE ROLE g4_preflight_api_test LOGIN")
    store = Store(cluster)
    store.initialize()
    with store.connect() as db:
        db.execute("TRUNCATE generation_tasks, mock_prompts CASCADE")
        db.execute("GRANT CONNECT ON DATABASE offline TO g4_preflight_api_test")
        db.execute("GRANT USAGE ON SCHEMA public TO g4_preflight_api_test")
        db.execute("GRANT SELECT ON generation_tasks TO g4_preflight_api_test")
    dsn = psycopg.conninfo.make_conninfo(
        host=str(root / "pgdata"), user="g4_preflight_api_test", dbname="offline"
    )
    api_store = Store(dsn)
    assert database_ready(api_store, include_leases=False) is True
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        database_ready(api_store, include_leases=True)


def test_g4_roles_and_no_remote_on_invalid_config(cloud, cluster, monkeypatch):
    from services.h3_gateway.preflight import check

    monkeypatch.setattr(
        "services.h3_gateway.preflight.shutil.which", lambda name: "/bin/" + name
    )
    env = {
        "H3_XGY_DSN": cluster,
        "H3_XGY_INSTANCE": "gpu-1",
        "H3_XGY_MAX_CNY_HOUR": "4",
        "H3_XGY_TOKEN": "private-api",
        "H3_XGY_TENANT": "a",
    }
    assert check(env, "api", remote=True)["status"] == "readonly_pass"

    def forbidden(*args):
        pytest.fail("unexpected connection")

    monkeypatch.setattr(Store, "connect", forbidden)
    for update in (
        {"H3_XGY_ALLOW_PAID": "1"},
        {"H3_XGY_ACCESS_TOKEN": "private-management"},
        {"H3_XGY_INSTANCE": "https://private-host"},
        {"H3_XGY_DSN": "private-dsn"},
        {"H3_XGY_MAX_CNY_HOUR": "nan"},
        {"H3_XGY_TENANT": "invalid tenant"},
    ):
        result = check({**env, **update}, "api", remote=True)
        assert result["status"] == "blocked" and "private-" not in json.dumps(result)
    assert not cloud.calls


def test_g4_migration_required(cloud):
    with cloud.store.connect() as db:
        db.execute("DROP INDEX g4_one_live_task")
    with pytest.raises(H3GatewayError):
        create(cloud.store)
    with pytest.raises(RuntimeError):
        cloud.worker().run_once()
    assert not cloud.calls


def test_g4_probe_api_has_no_generation_routes(store):
    app = create_app(store, {"test-a": "a"}, probe_only=True)
    assert {route.path for route in app.routes} == {"/v1/health", "/v1/models"}
    with TestClient(app) as http:
        assert http.get("/v1/health").status_code == 200
        assert http.get("/v1/models").status_code == 401
        assert (
            http.get("/v1/models", headers={**AUTH, "X-Tenant-Scope": "b"}).status_code
            == 403
        )
        assert http.get("/v1/models", headers=AUTH).json()["models"] == []
        assert http.post(BASE, headers=AUTH).status_code == 404
    with store.connect() as db:
        assert (
            db.execute("SELECT count(*) AS n FROM generation_tasks").fetchone()["n"]
            == 0
        )


def test_g4_probe_cli(cluster, monkeypatch):
    import uvicorn

    from services.h3_gateway import __main__

    args = ["gateway", "api", "--backend", "xiangongyun", "--probe-only"]
    monkeypatch.setattr(__main__.sys, "argv", args)
    for key in ("INSTANCE", "MAX_CNY_HOUR", "COMFY_TOKEN", "ACCESS_TOKEN"):
        monkeypatch.delenv("H3_XGY_" + key, raising=False)
    for key, value in {
        "DSN": cluster,
        "TOKEN": "test-a",
        "TENANT": "a",
        "ALLOW_PAID": "0",
    }.items():
        monkeypatch.setenv("H3_XGY_" + key, value)
    run = Mock()
    monkeypatch.setattr(uvicorn, "run", run)
    __main__.main()
    assert run.call_args.kwargs["host"] == "127.0.0.1"
    assert len(run.call_args.args[0].routes) == 2
    for key in ("ACCESS_TOKEN", "COMFY_TOKEN", "ALLOW_PAID"):
        monkeypatch.setenv("H3_XGY_" + key, "1")
        with pytest.raises(SystemExit):
            __main__.main()
        monkeypatch.delenv("H3_XGY_" + key)
    args[1] = "worker"
    with pytest.raises(SystemExit):
        __main__.main()
    assert run.call_count == 1
