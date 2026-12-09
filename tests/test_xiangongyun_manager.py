import pytest
from src.models.xiangongyun_manager import (
    XiangongyunClient,
    XiangongyunManagerError,
    XiangongyunBatchRegistry,
    MAX_BATCH_SIZE,
)


def test_batch_size_limit():
    assert MAX_BATCH_SIZE == 10


def test_client_init_requires_token():
    with pytest.raises(XiangongyunManagerError, match="未配置仙宫云 Access Token"):
        XiangongyunClient("")


def test_batch_registry_lifecycle():
    registry = XiangongyunBatchRegistry()
    batch = registry.register_batch(
        batch_id="b-1",
        project_id="p-1",
        frame_ids=["f-1", "f-2"],
        task_ids=["t-1", "t-2"],
        instance_id="inst-1",
        auto_shutdown=True,
    )
    assert batch["batch_id"] == "b-1"
    assert batch["total_count"] == 2
    assert batch["status"] == "queued"

    active = registry.find_active_batch_for_project("p-1")
    assert active is not None
    assert active["batch_id"] == "b-1"

    updated = registry.update_batch("b-1", status="running", completed_count=1)
    assert updated["status"] == "running"
    assert updated["completed_count"] == 1

    registry.update_batch("b-1", status="completed")
    assert registry.find_active_batch_for_project("p-1") is None


def test_client_mock_methods(monkeypatch):
    client = XiangongyunClient("test_token_12345678")

    class MockResponse:
        def __init__(self, status_code, json_data):
            self.status_code = status_code
            self._json = json_data
            self.text = "ok"

        def json(self):
            return self._json

    # Test get_balance
    monkeypatch.setattr(
        "requests.get",
        lambda url, **kw: MockResponse(200, {"success": True, "data": {"balance": 52.5}}),
    )
    assert client.get_balance() == 52.5

    # Test list_instances
    monkeypatch.setattr(
        "requests.get",
        lambda url, **kw: MockResponse(
            200,
            {
                "success": True,
                "data": {
                    "list": [
                        {"id": "inst-1", "name": "4090", "status": "stopped", "public_ip": "1.2.3.4", "port": 8000}
                    ]
                },
            },
        ),
    )
    instances = client.list_instances()
    assert len(instances) == 1
    assert instances[0]["id"] == "inst-1"

    # Test boot_instance
    monkeypatch.setattr(
        "requests.post",
        lambda url, **kw: MockResponse(200, {"success": True, "message": "booting"}),
    )
    boot_res = client.boot_instance("inst-1")
    assert boot_res.get("success") is True

    # Existing instances are already GPU-bound; boot must not re-submit a model.
    boot_calls = []
    monkeypatch.setattr(
        "requests.post",
        lambda url, **kw: (boot_calls.append((url, kw)) or MockResponse(200, {"success": True})),
    )
    client.boot_instance("inst-1")
    assert boot_calls[0][1]["json"] == {"id": "inst-1"}

    # Test shutdown_release_gpu
    monkeypatch.setattr(
        "requests.post",
        lambda url, **kw: MockResponse(200, {"success": True}),
    )
    shutdown_res = client.shutdown_release_gpu("inst-1")
    assert shutdown_res.get("success") is True


def test_existing_instance_boot_omits_gpu_model(monkeypatch):
    from src.models.xiangongyun_manager import ensure_h3_instance

    client = XiangongyunClient("tok_test")
    calls = []
    monkeypatch.setattr(client, "list_instances", lambda: [{"id": "inst-1", "status": "shutdown", "gpu_model": "RTX 4090 D 48G"}])
    monkeypatch.setattr(client, "boot_instance", lambda instance_id: calls.append(instance_id) or {"success": True})
    assert ensure_h3_instance(client) == ("inst-1", "RTX 4090 D 48G", False)
    assert calls == ["inst-1"]



def test_has_available_gpu_for_instance_matches_provider_name_and_data_center(monkeypatch):
    client = XiangongyunClient("tok_test")
    monkeypatch.setattr(client, "list_gpus", lambda: [{
        "gpu_model": "NVIDIA GeForce RTX 4090 D 48G",
        "data_centers": [{"name": "浙江一区", "available": 1}],
    }])
    assert client.has_available_gpu_for_instance({
        "gpu_model": "RTX 4090 D 48G", "data_center_name": "浙江一区",
    }) is True
    monkeypatch.setattr(client, "list_gpus", lambda: [{
        "gpu_model": "NVIDIA GeForce RTX 4090 D 48G",
        "data_centers": [{"name": "浙江一区", "available": 0}],
    }])
    assert client.has_available_gpu_for_instance({
        "gpu_model": "RTX 4090 D 48G", "data_center_name": "浙江一区",
    }) is False


def test_ensure_h3_instance_auto_deploys_when_empty(monkeypatch):
    from src.models.xiangongyun_manager import ensure_h3_instance

    client = XiangongyunClient("tok_test")
    monkeypatch.setattr(client, "list_instances", lambda: [])
    monkeypatch.setattr(
        client,
        "list_gpus",
        lambda: [
            {"gpu_model": "NVIDIA GeForce RTX 4090", "gpu_memory": 24, "price_per_hour": 1.89, "data_centers": [{"data_center_id": 1, "available": 2}]},
            {"gpu_model": "NVIDIA GeForce RTX 4090 D 48G", "gpu_memory": 48, "price_per_hour": 2.59, "data_centers": [{"data_center_id": 1, "available": 1}]},
        ],
    )
    deployed = {}

    def fake_deploy(*, gpu_model, data_center_id=1, image_id=None, name=None):
        deployed["gpu_model"] = gpu_model
        deployed["data_center_id"] = data_center_id
        return "inst_new_48g"

    monkeypatch.setattr(client, "deploy_instance", fake_deploy)
    inst_id, gpu_model, newly_deployed = ensure_h3_instance(client)
    assert inst_id == "inst_new_48g"
    assert gpu_model == "NVIDIA GeForce RTX 4090 D 48G"
    assert newly_deployed is True
    assert deployed["data_center_id"] == 1


@pytest.mark.parametrize("http", [302, 404, 405, 502])
def test_ready_does_not_accept_generic_http(monkeypatch, http):
    from types import SimpleNamespace
    from src.models import xiangongyun_manager as manager
    client = XiangongyunClient("management-only")
    contract = manager.H3NativeContract("image", 9123, "/ready", frozenset())
    monkeypatch.setattr(client, "get_instance", lambda _: {"id": "original", "image_id": "image", "status": "running", "web_url": "https://unrelated.invalid"})
    calls = []
    monkeypatch.setattr(client, "_get", lambda url, **kwargs: calls.append((url, kwargs)) or SimpleNamespace(status_code=http))
    clock = iter(range(10))
    monkeypatch.setattr(manager.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(manager.time, "sleep", lambda _: None)
    with pytest.raises(XiangongyunManagerError, match=f"推理服务未就绪.*HTTP {http}"):
        client.wait_until_ready("original", timeout_sec=3, contract=contract)
    assert calls == [("https://original-9123.container.x-gpu.com/ready", {"timeout": 2, "allow_redirects": False})]


@pytest.mark.parametrize("case", ["ok", "hourly_rate", "quote_wins", "no_price", "rate_over_cap", "over_cap",
                                  "low_balance", "wrong_dc", "48g", "two_cards", "global_stock"])
def test_pilot_preflight_requires_exact_provider_evidence(monkeypatch, case):
    client = XiangongyunClient("fixture")
    instance = {"status": "shutdown", "gpu_model": "RTX 4090 D", "gpu_used": 1,
                "data_center_id": 7, "price_per_hour": 2.39,
                "restore_quote": {"currency": "CNY", "includes_image_fee": True, "price_per_hour": "2.39"}}
    stock = {"gpu_model": "NVIDIA GeForce RTX 4090 D", "gpu_memory": 24,
             "data_centers": [{"data_center_id": 7, "available": 1}]}
    balance = 100.0
    if case in ("hourly_rate", "no_price", "rate_over_cap"):
        instance.pop("restore_quote")
    if case == "no_price":
        instance.pop("price_per_hour")
    elif case == "rate_over_cap":
        instance["price_per_hour"] = 2.40
    elif case == "quote_wins":
        instance["restore_quote"]["price_per_hour"] = "2.40"
    elif case == "over_cap":
        instance["restore_quote"]["price_per_hour"] = "2.40"
        instance["price_per_hour"] = 2.40
    elif case == "low_balance":
        balance = 4.0
    elif case == "wrong_dc":
        stock["data_centers"][0]["data_center_id"] = 8
    elif case == "48g":
        stock["gpu_memory"] = 48
    elif case == "two_cards":
        instance["gpu_used"] = 2
    elif case == "global_stock":
        stock.pop("data_centers")
        stock["available"] = 5
    monkeypatch.setattr(client, "list_gpus", lambda: [stock])
    monkeypatch.setattr(client, "get_balance", lambda: balance)
    assert (client.pilot_preflight(instance) is None) == (case in ("ok", "hourly_rate"))


def test_pilot_preflight_derives_missing_instance_datacenter_from_exact_stock(monkeypatch):
    client = XiangongyunClient("fixture")
    instance = {
        "status": "shutdown",
        "gpu_model": "RTX 4090 D",
        "gpu_used": 1,
        "data_center_name": "浙江一区",
        "price_per_hour": 2.39,
    }
    stock = [{
        "gpu_model": "NVIDIA GeForce RTX 4090 D",
        "gpu_memory": 24,
        "data_centers": [{"name": "浙江一区", "data_center_id": 1, "available": 7}],
    }]
    monkeypatch.setattr(client, "list_gpus", lambda: stock)
    monkeypatch.setattr(client, "get_balance", lambda: 100.0)
    assert client.pilot_preflight(instance) is None


def test_pilot_preflight_rejects_ambiguous_derived_datacenter(monkeypatch):
    client = XiangongyunClient("fixture")
    instance = {
        "status": "shutdown",
        "gpu_model": "RTX 4090 D",
        "gpu_used": 1,
        "data_center_name": "浙江一区",
        "price_per_hour": 2.39,
    }
    stock = [{
        "gpu_model": "NVIDIA GeForce RTX 4090 D",
        "gpu_memory": 24,
        "data_centers": [
            {"name": "浙江一区", "data_center_id": 1, "available": 1},
            {"name": "浙江一区", "data_center_id": 2, "available": 1},
        ],
    }]
    monkeypatch.setattr(client, "list_gpus", lambda: stock)
    monkeypatch.setattr(client, "get_balance", lambda: 100.0)
    assert client.pilot_preflight(instance) == "无法确认原机房的 24 GB GPU 库存"


def test_release_reports_pending_when_boot_never_finished(monkeypatch):
    from src.models import xiangongyun_manager as manager

    client = XiangongyunClient("fixture")
    monkeypatch.setattr(client, "get_instance", lambda _id: {"status": "booting"})
    sent = []
    monkeypatch.setattr(client, "shutdown_release_gpu", lambda iid: sent.append(iid) or {"success": True})
    monkeypatch.setattr(manager.time, "sleep", lambda _: None)
    assert client.release_and_verify("original", timeout_sec=0.2) == "release_pending"
    assert sent == []


def test_release_reports_unconfirmed_once_it_has_sent(monkeypatch):
    from src.models import xiangongyun_manager as manager

    client = XiangongyunClient("fixture")
    monkeypatch.setattr(client, "get_instance", lambda _id: {"status": "running"})
    sent = []
    monkeypatch.setattr(client, "shutdown_release_gpu", lambda iid: sent.append(iid) or {"success": True})
    monkeypatch.setattr(manager.time, "sleep", lambda _: None)
    assert client.release_and_verify("original", timeout_sec=0.2) == "release_unconfirmed"
    assert sent == ["original"]
