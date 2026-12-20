import json

import pytest
import requests

from src.models.xiangongyun_manager import (
    H3BootStockRejected,
    H3ProvisionUncertain,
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


def test_managed_instance_compat_helpers(monkeypatch):
    client = XiangongyunClient("fixture", "https://provider.invalid")
    boot_calls = []
    monkeypatch.setattr(
        client, "boot_instance",
        lambda instance_id: boot_calls.append(instance_id) or {"success": True},
    )
    assert client.boot_managed_instance("inst-1") == {"success": True}
    assert boot_calls == ["inst-1"]

    monkeypatch.setattr(client, "list_instances", lambda: [
        {"id": "a", "status": "running", "public_ip": "1.2.3.4", "port": 9000},
        {"id": "b", "status": "running", "ip": "5.6.7.8"},
        {"id": "c", "status": "shutdown", "public_ip": "9.9.9.9"},
        {"id": "d", "status": "running"},
    ])
    assert client.list_running_endpoints() == [
        "http://1.2.3.4:9000",
        "http://5.6.7.8:8000",
    ]

    wait_calls = []
    contract = object()

    def probe(url):
        return True

    def fake_wait(instance_id, **kwargs):
        wait_calls.append((instance_id, kwargs))
        return "https://ready.invalid"

    monkeypatch.setattr(client, "wait_until_ready", fake_wait)
    assert client.wait_until_managed_ready(
        "inst-1", timeout_sec=42, poll_interval=0.5, probe_fn=probe,
        contract=contract, newly_deployed=True,
    ) == "https://ready.invalid"
    assert wait_calls == [("inst-1", {
        "timeout_sec": 42, "poll_interval": 0.5, "probe_fn": probe,
        "contract": contract, "newly_deployed": True,
    })]


@pytest.mark.parametrize(("http", "body", "expected_error"), [
    (200, {"success": True}, None),
    (200, {"success": False, "message": "GPU型号暂时不可用"}, H3BootStockRejected),
    (200, {"success": False, "msg": "可用GPU不足"}, H3BootStockRejected),
    (200, {"success": False, "message": "实例正在开机"}, XiangongyunManagerError),
    (200, {"message": "GPU型号暂时不可用"}, XiangongyunManagerError),
    (200, {"success": 1}, XiangongyunManagerError),
    (200, "malformed JSON", XiangongyunManagerError),
    (307, {"success": True}, XiangongyunManagerError),
    (503, {"success": False, "message": "GPU型号暂时不可用"}, XiangongyunManagerError),
    (None, None, XiangongyunManagerError),
])
def test_formal_48g_boot_sends_exact_request_once(monkeypatch, http, body, expected_error):
    client = XiangongyunClient("fixture", "https://provider.invalid")
    calls = []

    def post(url, **kwargs):
        calls.append((url, kwargs))
        if http is None:
            raise requests.Timeout()
        response = requests.Response()
        response.status_code = http
        response.headers["Location"] = "https://redirect.invalid"
        response._content = (body if isinstance(body, str) else json.dumps(body)).encode()
        return response

    monkeypatch.setattr(requests, "post", post)
    if expected_error is None:
        assert client.boot_instance("inst-1", formal_48g=True) == body
    else:
        with pytest.raises(expected_error) as exc:
            client.boot_instance("inst-1", formal_48g=True)
        assert type(exc.value) is expected_error

    assert calls == [("https://provider.invalid/open/instance/boot", {
        "json": {"id": "inst-1", "gpu_model": "NVIDIA GeForce RTX 4090 D 48G", "gpu_count": 1},
        "headers": client._headers(),
        "timeout": 15,
        "allow_redirects": False,
    })]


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


def test_ensure_h3_instance_refuses_auto_deploy_when_empty(monkeypatch):
    from src.models.xiangongyun_manager import ensure_h3_instance

    client = XiangongyunClient("tok_test")
    monkeypatch.setattr(client, "list_instances", lambda: [])
    deploy_calls = []
    monkeypatch.setattr(client, "deploy_instance", lambda **kwargs: deploy_calls.append(kwargs) or "inst_new")

    with pytest.raises(XiangongyunManagerError, match="自动部署已关闭"):
        ensure_h3_instance(client)
    assert deploy_calls == []


def test_deploy_instance_posts_confirmed_image_and_gpu(monkeypatch):
    client = XiangongyunClient("fixture", "https://provider.invalid")
    calls = []

    def post(*args, **kwargs):
        calls.append((args, kwargs))
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps({"success": True, "data": {"id": "new-gpu"}}).encode()
        response._content_consumed = True
        return response

    monkeypatch.setattr(requests, "post", post)
    assert client.deploy_instance(
        gpu_model="NVIDIA GeForce RTX 4090 D 48G", data_center_id=1,
        image_id="4750495f-12bf-4bd7-93f4-f05b20dcbb77", name="LumenX-H3-P-test") == "new-gpu"
    assert calls == [(("https://provider.invalid/open/instance/deploy",), {
        "json": {
            "gpu_model": "NVIDIA GeForce RTX 4090 D 48G", "gpu_count": 1,
            "data_center_id": 1, "image": "4750495f-12bf-4bd7-93f4-f05b20dcbb77",
            "image_type": "community", "storage": False,
            "storage_mount_path": "/root/cloud", "system_disk_expand": False,
            "system_disk_expand_size": 0, "name": "LumenX-H3-P-test",
        },
        "headers": client._headers(), "timeout": 20,
    })]


def test_get_image_price_per_hour_reads_provider_community_fee(monkeypatch):
    client = XiangongyunClient("fixture", "https://provider.invalid")

    def get(url, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps({
            "success": True,
            "data": {"id": "img", "name": "Pinngoo H3", "price": "0.4", "image_type": "community"},
        }).encode()
        response._content_consumed = True
        return response

    monkeypatch.setattr(requests, "get", get)
    assert client.get_image_price_per_hour("img") == 0.4


@pytest.mark.parametrize("status_code,payload,error_type", [
    (200, {"success": False, "message": "库存不足"}, XiangongyunManagerError),
    (400, {"success": False, "message": "invalid image"}, XiangongyunManagerError),
    (502, {"error": "gateway"}, H3ProvisionUncertain),
])
def test_deploy_instance_classifies_rejection_and_uncertain_outcome(monkeypatch, status_code, payload, error_type):
    client = XiangongyunClient("fixture", "https://provider.invalid")

    def post(*args, **kwargs):
        response = requests.Response()
        response.status_code = status_code
        response._content = json.dumps(payload).encode()
        response._content_consumed = True
        return response

    monkeypatch.setattr(requests, "post", post)
    with pytest.raises(error_type):
        client.deploy_instance(gpu_model="NVIDIA GeForce RTX 4090 D 48G")


def test_deploy_instance_network_error_is_uncertain(monkeypatch):
    client = XiangongyunClient("fixture", "https://provider.invalid")

    def post(*args, **kwargs):
        raise requests.Timeout("timed out")

    monkeypatch.setattr(requests, "post", post)
    with pytest.raises(H3ProvisionUncertain, match="网络异常"):
        client.deploy_instance(gpu_model="NVIDIA GeForce RTX 4090 D 48G")


def test_formal_48g_provision_offer_requires_matching_48g_stock(monkeypatch):
    client = XiangongyunClient("fixture")
    monkeypatch.setattr(client, "list_gpus", lambda: [
        {"gpu_model": "NVIDIA GeForce RTX 4090 48G", "gpu_memory": 48, "price_per_hour": 3.79,
         "data_centers": [{"data_center_id": 1, "name": "浙江一区", "available": 5}]},
        {"gpu_model": "NVIDIA GeForce RTX 4090 D 48G", "gpu_memory": 48, "price_per_hour": 3.29,
         "data_centers": [{"data_center_id": 1, "name": "浙江一区", "available": 1},
                          {"data_center_id": 2, "name": "测试二区", "available": 4}]},
    ])
    assert client.formal_48g_provision_offer({1}) == {
        "gpu_model": "NVIDIA GeForce RTX 4090 D 48G", "data_center_id": 1,
        "data_center_name": "浙江一区", "price_per_hour": 3.29,
    }
    assert client.formal_48g_provision_offer({2})["data_center_id"] == 2
    assert client.formal_48g_provision_offer({3}) is None
    monkeypatch.setattr(client, "list_gpus", lambda: [
        {"gpu_model": "NVIDIA GeForce RTX 4090 D 48G", "gpu_memory": 48, "price_per_hour": 3.29,
         "data_centers": [{"data_center_id": 1, "name": "浙江一区", "available": 0}]},
    ])
    assert client.formal_48g_provision_offer({1}) is None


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


@pytest.fixture
def formal_48g_instance():
    return {"status": "shutdown", "gpu_model": "RTX 4090 D 48G", "gpu_used": 1,
            "data_center_id": 1, "data_center_name": "浙江一区"}


@pytest.mark.parametrize("overrides", [
    {"gpu_model": "RTX 4090 D"},
    {"gpu_model": "RTX 4090 D 24G", "data_center_id": None},
    {"gpu_model": "NVIDIA GeForce RTX 4090 D 48G", "price_per_hour": 999,
     "restore_quote": {"price_per_hour": 999, "currency": "CNY", "includes_image_fee": True}},
])
def test_formal_48g_preflight_only_queries_stock(monkeypatch, formal_48g_instance, overrides):
    client = XiangongyunClient("fixture", "https://provider.invalid")
    calls = []

    def get(url, **kwargs):
        calls.append(url)
        assert url == "https://provider.invalid/open/gpus"
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps({"data": [{
            "gpu_model": "NVIDIA GeForce RTX 4090 D 48G", "gpu_memory": 48,
            "data_centers": [{"data_center_id": 1, "available": 1}],
        }]}).encode()
        return response

    monkeypatch.setattr(requests, "get", get)
    assert client.formal_48g_preflight({**formal_48g_instance, **overrides}) is None
    assert calls == ["https://provider.invalid/open/gpus"]


@pytest.mark.parametrize("overrides", [
    {"status": "stopped"},
    {"gpu_model": "RTX 4090 48G"},
    {"gpu_used": 2},
    {"gpu_used": True},
    {"data_center_id": 2},
    {"data_center_id": True},
    {"data_center_id": None, "data_center_name": "浙江二区"},
])
def test_formal_48g_preflight_rejects_ineligible_instance(monkeypatch, formal_48g_instance, overrides):
    client = XiangongyunClient("fixture")
    monkeypatch.setattr(client, "list_gpus", lambda: pytest.fail("unexpected stock lookup"))
    assert isinstance(client.formal_48g_preflight({**formal_48g_instance, **overrides}), str)


def test_formal_48g_preflight_accepts_running_warm_without_stock_lookup(monkeypatch, formal_48g_instance):
    client = XiangongyunClient("fixture")
    monkeypatch.setattr(client, "list_gpus", lambda: pytest.fail("unexpected stock lookup"))
    assert client.formal_48g_preflight({**formal_48g_instance, "status": "running"}) is None


@pytest.mark.parametrize("overrides", [
    {"gpu_model": "RTX 4090 48G"},
    {"gpu_memory": 24},
    {"gpu_memory": "48"},
    {"data_centers": [], "available": 1},
    {"data_centers": [{"data_center_id": 2, "available": 1}]},
    {"data_centers": [{"data_center_id": 1, "available": 0}]},
    {"data_centers": [{"data_center_id": 1, "available": True}]},
])
def test_formal_48g_preflight_requires_exact_zone_stock(monkeypatch, formal_48g_instance, overrides):
    client = XiangongyunClient("fixture")
    stock = {"gpu_model": "RTX 4090 D 48G", "gpu_memory": 48,
             "data_centers": [{"data_center_id": 1, "available": 1}]}
    monkeypatch.setattr(client, "list_gpus", lambda: [{**stock, **overrides}])
    assert client.formal_48g_preflight(formal_48g_instance) == "浙江一区 RTX 4090 D 48G 无可核实库存"


@pytest.mark.parametrize(("overrides", "expected"), [
    ({}, True),
    ({"gpu_model": "NVIDIA GeForce RTX 4090 D 48G", "data_center_id": None}, True),
    ({"status": "booting"}, False),
    ({"status": "shutdown"}, False),
    ({"gpu_model": "RTX 4090 D 24G"}, False),
    ({"gpu_used": 2}, False),
    ({"data_center_id": 2}, False),
])
def test_is_formal_48g_instance_requires_running_exact_hardware(formal_48g_instance, overrides, expected):
    instance = {**formal_48g_instance, "status": "running", **overrides}
    assert XiangongyunClient.is_formal_48g_instance(instance) is expected


@pytest.mark.parametrize(("overrides", "expected"), [
    ({"status": "deploying"}, True),
    ({"status": "booting", "gpu_model": None, "gpu_used": None}, True),
    ({"status": "starting", "data_center_id": None, "data_center_name": "浙江一区"}, True),
    ({"status": "running"}, False),
    ({"status": "shutdown"}, False),
    ({"gpu_model": "RTX 4090 D 24G"}, False),
    ({"gpu_used": 2}, False),
    ({"gpu_used": True}, False),
    ({"data_center_id": 2}, False),
])
def test_is_formal_48g_starting_instance_waits_for_provider_start(formal_48g_instance, overrides, expected):
    instance = {**formal_48g_instance, **overrides}
    assert XiangongyunClient.is_formal_48g_starting_instance(instance) is expected


def test_formal_48g_release_does_not_follow_redirect(monkeypatch):
    client = XiangongyunClient("fixture", "https://provider.invalid")
    calls = []
    response = requests.Response()
    response.status_code = 307
    response.headers["Location"] = "https://redirect.invalid"
    response._content = b'{"success": true}'

    def post(url, **kwargs):
        calls.append((url, kwargs))
        return response

    monkeypatch.setattr(requests, "post", post)
    assert client.shutdown_release_gpu("inst-1", formal_48g=True) == {}
    assert calls == [("https://provider.invalid/open/instance/shutdown_release_gpu", {
        "json": {"id": "inst-1"},
        "headers": client._headers(),
        "timeout": 15,
        "allow_redirects": False,
    })]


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
