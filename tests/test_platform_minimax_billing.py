"""MiniMax text and image models billed through platform credits."""

from types import SimpleNamespace
from unittest.mock import Mock, patch
import sys

import pytest

from src.apps.comic_gen.llm_adapter import LLMAdapter
from src.apps.platform.config import PlatformConfig
from src.apps.platform.db import connect
from src.apps.platform.service import PlatformError, PlatformService
from src.core.compute_billing import bind_compute_billing, reset_compute_billing
from src.models.minimax_image import MINIMAL_PNG_BYTES, MinimaxImageModel


def _platform(tmp_path):
    svc = PlatformService(PlatformConfig(enabled=True, database_url=f"sqlite:///{tmp_path / 'platform.db'}"))
    admin = svc.register("admin", "a" * 12, role="admin")
    user = svc.register("creator", "b" * 12)
    return svc, admin, user


def _bind_platform_billing(svc, actor, providers=frozenset({"minimax"})):
    return bind_compute_billing({
        "mode": "platform_credits",
        "actor": actor,
        "reserve": lambda provider, model, prompt, completion, generation_id, key: svc.reserve_for_usage(
            actor, provider, model, prompt, completion, generation_id, key),
        "settle": lambda reservation_id, provider, model, prompt, completion: svc.settle_for_usage(
            actor, reservation_id, provider, model, prompt, completion),
        "release": lambda reservation_id: svc.release_credits(actor, reservation_id),
        "media_reserve": lambda provider, model, media_kind, units, generation_id, key: svc.reserve_media_credits(
            actor, provider, model, media_kind, units, generation_id, key),
        "media_settle": lambda reservation_id, provider, model, media_kind, actual_units: svc.settle_media_credits(
            actor, reservation_id, actual_units, provider=provider, model=model, media_kind=media_kind),
        "media_release": lambda reservation_id: svc.release_credits(actor, reservation_id),
        "media_estimate": lambda provider, model, media_kind, units: svc.estimate_media_credits(
            provider, model, media_kind, units),
        "credit_balance": lambda: svc.credit_balance(actor)["available_credits"],
        "media_billing_providers": providers,
    })


def _image_http_mocks():
    post = Mock()
    post.status_code = 200
    post.json.return_value = {
        "base_resp": {"status_code": 0, "status_msg": "success"},
        "data": {"image_urls": ["https://mock.minimax.chat/files/out.png"]},
    }
    get = Mock()
    get.status_code = 200
    get.content = MINIMAL_PNG_BYTES
    return post, get


@pytest.mark.parametrize(
    ("model_name", "api_model", "expected_credits"),
    [
        ("minimax/h3-image", "MiniMax-H3-Image", 30),
        ("minimax/h3-image-highspeed", "MiniMax-H3-Image-Highspeed", 15),
        ("minimax/image-01", "image-01", 4),
    ],
)
def test_minimax_image_reserves_and_settles_platform_credits(tmp_path, model_name, api_model, expected_credits):
    svc, admin, user = _platform(tmp_path)
    svc.grant_credits(admin, user["id"], 100, "trial", "mm-image-grant")
    model = MinimaxImageModel({"output_root": str(tmp_path)}, env={"MINIMAX_API_KEY": "platform-minimax-key"})
    post, get = _image_http_mocks()
    token = _bind_platform_billing(svc, user)
    try:
        with patch("src.models.minimax_image.requests.post", return_value=post) as post_call, \
             patch("src.models.minimax_image.requests.get", return_value=get):
            path, _ = model.generate("a cat", str(tmp_path / f"{api_model}.png"), model_name=model_name)
    finally:
        reset_compute_billing(token)

    assert path.endswith(f"{api_model}.png")
    assert post_call.call_args[1]["headers"]["Authorization"] == "Bearer platform-minimax-key"
    assert post_call.call_args[1]["json"]["model"] == api_model
    assert svc.credit_balance(user)["available_credits"] == 100 - expected_credits
    with connect(svc.path) as c:
        row = c.execute(
            "SELECT estimated_credits,settled_credits,released_credits,pricing_version,status FROM credit_reservations"
        ).fetchone()
    assert tuple(row) == (expected_credits, expected_credits, 0, "2026-12-20.3", "settled")


def test_minimax_image_provider_failure_releases_reservation(tmp_path):
    svc, admin, user = _platform(tmp_path)
    svc.grant_credits(admin, user["id"], 100, "trial", "mm-image-release-grant")
    model = MinimaxImageModel({"output_root": str(tmp_path)}, env={"MINIMAX_API_KEY": "platform-minimax-key"})
    post = Mock()
    post.status_code = 200
    post.json.return_value = {"base_resp": {"status_code": 1008, "status_msg": "balance insufficient"}}
    token = _bind_platform_billing(svc, user)
    try:
        with patch("src.models.minimax_image.requests.post", return_value=post):
            with pytest.raises(RuntimeError, match="额度不足"):
                model.generate("a cat", str(tmp_path / "failed.png"), model_name="minimax/h3-image")
    finally:
        reset_compute_billing(token)

    assert svc.credit_balance(user)["available_credits"] == 100
    with connect(svc.path) as c:
        row = c.execute(
            "SELECT estimated_credits,settled_credits,released_credits,status FROM credit_reservations"
        ).fetchone()
    assert tuple(row) == (30, 0, 30, "released")


def test_minimax_image_skips_credits_when_provider_not_enabled(tmp_path):
    svc, admin, user = _platform(tmp_path)
    svc.grant_credits(admin, user["id"], 100, "trial", "mm-image-gate-grant")
    model = MinimaxImageModel({"output_root": str(tmp_path)}, env={"MINIMAX_API_KEY": "platform-minimax-key"})
    post, get = _image_http_mocks()
    token = _bind_platform_billing(svc, user, providers=frozenset({"mulerouter"}))
    try:
        with patch("src.models.minimax_image.requests.post", return_value=post) as post_call, \
             patch("src.models.minimax_image.requests.get", return_value=get):
            model.generate("a cat", str(tmp_path / "unbilled.png"), model_name="minimax/h3-image")
    finally:
        reset_compute_billing(token)

    assert post_call.called
    assert svc.credit_balance(user)["available_credits"] == 100
    with connect(svc.path) as c:
        assert c.execute("SELECT COUNT(*) FROM credit_reservations").fetchone()[0] == 0


def test_minimax_image_blocks_generation_when_credits_are_insufficient(tmp_path):
    svc, _, user = _platform(tmp_path)
    model = MinimaxImageModel({"output_root": str(tmp_path)}, env={"MINIMAX_API_KEY": "platform-minimax-key"})
    post, get = _image_http_mocks()
    token = _bind_platform_billing(svc, user)
    try:
        with patch("src.models.minimax_image.requests.post", return_value=post) as post_call, \
             patch("src.models.minimax_image.requests.get", return_value=get):
            with pytest.raises(PlatformError) as exc_info:
                model.generate("a cat", str(tmp_path / "blocked.png"), model_name="minimax/h3-image")
    finally:
        reset_compute_billing(token)

    assert exc_info.value.code == "insufficient_credits"
    post_call.assert_not_called()
    assert not (tmp_path / "blocked.png").exists()


def test_minimax_text_reserves_and_settles_platform_credits(tmp_path, monkeypatch):
    class FakeOpenAI:
        def __init__(self, **kwargs):
            self.settings = kwargs
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

        def _create(self, **kwargs):
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="MiniMax reply"))],
                usage=SimpleNamespace(prompt_tokens=10, completion_tokens=4, total_tokens=14),
                model=kwargs["model"],
            )

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))
    svc, admin, user = _platform(tmp_path)
    svc.grant_credits(admin, user["id"], 100, "trial", "mm-text-grant")
    adapter = LLMAdapter(env={"MINIMAX_API_KEY": "platform-minimax-key"})
    token = _bind_platform_billing(svc, user)
    try:
        result = adapter.chat([{"role": "user", "content": "hello"}], model="minimax-m4-highspeed")
    finally:
        reset_compute_billing(token)

    assert result == "MiniMax reply"
    # Reserve: 1 input + 5 output = 6. Settle: 10 prompt tokens -> 1, 4 completion -> 1 = 2.
    assert svc.credit_balance(user)["available_credits"] == 98
    with connect(svc.path) as c:
        row = c.execute(
            "SELECT estimated_credits,settled_credits,released_credits,pricing_version,status FROM credit_reservations"
        ).fetchone()
    assert tuple(row) == (6, 2, 4, "2026-12-20.1", "settled")
