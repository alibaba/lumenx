"""Xiangongyun (仙宫云) H3 video generation model adapter.

Connects to MiniMax H3 self-hosted instance running on Xiangongyun GPU infrastructure,
supporting I2V (image-to-video) and R2V (reference-to-video) with native audio/dialogue.
"""

from __future__ import annotations

import base64
import logging
import os
import shutil
import threading
import time
from collections import OrderedDict
from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional, Tuple

import requests
from requests.adapters import HTTPAdapter

from .base import VideoGenModel

logger = logging.getLogger(__name__)

DEFAULT_XIANGONGYUN_OPEN_API = "https://api.xiangongyun.com"

_HTTP_SESSION = requests.Session()
_HTTP_ADAPTER = HTTPAdapter(pool_connections=16, pool_maxsize=16)
_HTTP_SESSION.mount("http://", _HTTP_ADAPTER)
_HTTP_SESSION.mount("https://", _HTTP_ADAPTER)
_ORIG_REQUESTS_GET = requests.get
_ORIG_REQUESTS_POST = requests.post


def _http_get(url: str, **kwargs):
    if requests.get is _ORIG_REQUESTS_GET:
        return _HTTP_SESSION.get(url, **kwargs)
    return requests.get(url, **kwargs)


def _http_post(url: str, **kwargs):
    if requests.post is _ORIG_REQUESTS_POST:
        return _HTTP_SESSION.post(url, **kwargs)
    return requests.post(url, **kwargs)

_CACHE_LOCK = threading.Lock()
_IMAGE_B64_CACHE: OrderedDict[Tuple[str, float, int], str] = OrderedDict()
_IMAGE_B64_CACHE_MAX = 64

# Path to standard test fixture MP4 for offline/simulation mode
FIXTURE_MP4_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "tests", "fixtures", "studio-motion-smoke", "new.mp4")
)

# Minimal 32-byte MP4 ftyp container as an emergency fallback
MINIMAL_MP4_BYTES = (
    b"\x00\x00\x00\x1cftypisom\x00\x00\x02\x00isomiso2mp41\x00\x00\x00\x08free"
)


def is_xiangongyun_model(name: str | None) -> bool:
    normalized = (name or "").lower()
    return normalized == "h3" or normalized.startswith(("xiangongyun", "h3-", "h3/"))


class H3GenerationUncertain(RuntimeError):
    """No trustworthy terminal inference response was received."""


class XiangongyunH3Model(VideoGenModel):
    """Adapter for Xiangongyun-hosted MiniMax H3 video generation."""

    def __init__(self, config: Dict[str, Any], *, env: Mapping[str, str] | None = None):
        super().__init__(config)
        self._env = os.environ if env is None else MappingProxyType(dict(env))
        self.access_token = (
            self.config.get("access_token")
            or self._env.get("XIANGONGYUN_ACCESS_TOKEN")
            or self._env.get("XIANGONG_ACCESS_TOKEN", "")
        )
        self.open_api_base = (
            self.config.get("open_api_base")
            or self._env.get("XIANGONGYUN_OPEN_API_BASE")
            or DEFAULT_XIANGONGYUN_OPEN_API
        ).rstrip("/")
        self.endpoint = (
            self.config.get("endpoint")
            or ("" if self.config.get("require_managed_endpoint") else self._env.get("XIANGONGYUN_H3_ENDPOINT", ""))
        ).rstrip("/")
        self.model_name = self.config.get("params", {}).get("model_name", "xiangongyun-h3-i2v")
        self.simulate = bool(int(self._env.get("XIANGONGYUN_SIMULATE", "0")))

    def find_running_instance_endpoint(self) -> Optional[str]:
        if not self.access_token:
            return None
        from .xiangongyun_manager import H3NativeContract, XiangongyunClient
        contract = H3NativeContract.from_env(self._env)
        client = XiangongyunClient(self.access_token, self.open_api_base)
        for instance in client.list_instances():
            if instance.get("status") == "running" and contract.accepts(instance):
                endpoint = contract.endpoint(instance["id"])
                if client.probe_native(endpoint, contract)[0]:
                    return endpoint
        return None

    def _resolve_image_input(self, image_ref: Optional[str]) -> Optional[str]:
        """Convert local image references to data URIs, or pass through remote URLs."""
        if not image_ref:
            return None
        if image_ref.startswith(("http://", "https://", "data:")):
            return image_ref

        # Check local paths
        candidates = [image_ref]
        if self.output_root:
            candidates.append(os.path.join(self.output_root, image_ref))

        for path in candidates:
            if os.path.isfile(path):
                try:
                    stat = os.stat(path)
                    cache_key = (os.path.abspath(path), stat.st_mtime, stat.st_size)
                    with _CACHE_LOCK:
                        cached = _IMAGE_B64_CACHE.get(cache_key)
                        if cached is not None:
                            _IMAGE_B64_CACHE.move_to_end(cache_key)
                            return cached
                    with open(path, "rb") as f:
                        data = f.read()
                    mime = "image/png"
                    if path.lower().endswith((".jpg", ".jpeg")):
                        mime = "image/jpeg"
                    elif path.lower().endswith(".webp"):
                        mime = "image/webp"
                    encoded = base64.b64encode(data).decode("utf-8")
                    uri = f"data:{mime};base64,{encoded}"
                    with _CACHE_LOCK:
                        _IMAGE_B64_CACHE[cache_key] = uri
                        _IMAGE_B64_CACHE.move_to_end(cache_key)
                        while len(_IMAGE_B64_CACHE) > _IMAGE_B64_CACHE_MAX:
                            _IMAGE_B64_CACHE.popitem(last=False)
                    return uri
                except Exception as exc:
                    logger.warning(f"Failed to read image file {path}: {exc}")
                    break

        return image_ref

    def generate(
        self,
        prompt: str,
        output_path: str,
        img_url: str = None,
        img_path: str = None,
        **kwargs,
    ) -> Tuple[str, float]:
        """Generate video using Xiangongyun H3 model (I2V or R2V).

        Args:
            prompt: Text prompt describing motion/dialogue.
            output_path: Target mp4 destination file path.
            img_url: Source first frame URL or output-relative path.
            img_path: Source first frame local file path.
            **kwargs: Additional parameters including duration, resolution, audio, seed, ref_image_urls.

        Returns:
            Tuple of (output_file_path, duration_seconds).
        """
        start_time = time.time()
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

        duration = max(3, min(15, int(kwargs.get("duration", 5))))
        resolution = str(kwargs.get("resolution") or "768p")
        aspect_ratio = str(kwargs.get("aspect_ratio") or "16:9")
        audio = bool(kwargs.get("audio", True))
        seed = kwargs.get("seed")
        generation_mode = kwargs.get("generation_mode", "i2v")
        ref_image_urls = kwargs.get("ref_image_urls") or kwargs.get("reference_image_urls") or []
        model = kwargs.get("model") or self.model_name

        # Resolve live execution endpoint
        endpoint = self.endpoint

        # Simulation / offline test fallback
        if self.simulate:
            logger.info("Xiangongyun H3 running in simulation/offline mode")
            if os.path.isfile(FIXTURE_MP4_PATH):
                shutil.copy2(FIXTURE_MP4_PATH, output_path)
            else:
                with open(output_path, "wb") as f:
                    f.write(MINIMAL_MP4_BYTES)
            elapsed = time.time() - start_time
            return output_path, elapsed

        if not endpoint:
            if not self.access_token:
                raise RuntimeError("仙宫云 H3 模型未配置 Access Token 或 Endpoint")
            from .xiangongyun_manager import (
                H3NativeContract, XiangongyunClient, STOPPED_STATES, STARTING_STATES,
            )
            contract = H3NativeContract.from_env(self._env)
            client = XiangongyunClient(self.access_token, self.open_api_base)
            candidates = [i for i in client.list_instances() if contract.accepts(i)]
            for states in ({"running"}, STARTING_STATES, STOPPED_STATES):
                instance = next((i for i in candidates if i.get("status") in states), None)
                if instance:
                    break
            if not instance:
                raise RuntimeError("未找到匹配已验证原生 H3 合同的实例；请配置实例或使用批量入口部署")
            if instance["status"] in STOPPED_STATES:
                if not client.has_available_gpu_for_instance(instance):
                    raise RuntimeError("仙宫云当前没有可分配的匹配 GPU 库存")
                client.boot_instance(instance["id"])
            endpoint = client.wait_until_ready(instance["id"], contract=contract)

        # Live API dispatch
        image_payload = self._resolve_image_input(img_path or img_url)
        resolved_refs = [
            self._resolve_image_input(ref) for ref in ref_image_urls[:9]
        ] if ref_image_urls else []

        payload: Dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "duration": duration,
            "resolution": resolution,
            "aspect_ratio": aspect_ratio,
            "audio": audio,
            "generation_mode": generation_mode,
        }
        if seed is not None:
            payload["seed"] = seed
        if image_payload:
            payload["image"] = image_payload
        if resolved_refs:
            payload["reference_images"] = resolved_refs

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, video/mp4",
        }
        inference_token = self._env.get("XIANGONGYUN_H3_INFERENCE_TOKEN")
        if self.config.get("managed_endpoint") or not self.endpoint:
            if inference_token:
                headers["Authorization"] = f"Bearer {inference_token}"
        elif inference_token or self.access_token:
            headers["Authorization"] = f"Bearer {inference_token or self.access_token}"

        api_url = f"{endpoint}/v1/video/generation"
        try:
            response = _http_post(api_url, json=payload, headers=headers, timeout=600, allow_redirects=False)
        except requests.RequestException as exc:
            raise H3GenerationUncertain("H3 生成请求结果未知，请勿重发") from exc
        if response.status_code >= 500:
            raise H3GenerationUncertain(f"H3 生成结果未知 (HTTP {response.status_code})")
        if response.status_code != 200:
            raise RuntimeError(
                f"Xiangongyun H3 generation failed with HTTP {response.status_code}: {response.text[:300]}"
            )

        content_type = response.headers.get("Content-Type", "")
        is_binary_mp4 = "video/mp4" in content_type or (
            isinstance(response.content, (bytes, bytearray)) and response.content.startswith(b"\x00\x00\x00")
        )
        if is_binary_mp4:
            # Direct binary MP4 stream returned
            with open(output_path, "wb") as f:
                f.write(response.content)
        else:
            # JSON response containing video_url or base64
            res_json = response.json()
            if isinstance(res_json, dict) and res_json.get("video_url"):
                video_url = res_json["video_url"]
                dl_resp = _http_get(video_url, timeout=300)
                if dl_resp.status_code != 200:
                    raise RuntimeError(f"Failed to download generated video from {video_url}")
                with open(output_path, "wb") as f:
                    f.write(dl_resp.content)
            elif isinstance(res_json, dict) and res_json.get("video_base64"):
                b64_data = base64.b64decode(res_json["video_base64"])
                with open(output_path, "wb") as f:
                    f.write(b64_data)
            else:
                raise RuntimeError(f"Xiangongyun H3 returned unrecognized response: {res_json}")

        if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
            raise RuntimeError("Xiangongyun H3 generation produced an empty video file")

        elapsed = time.time() - start_time
        return output_path, elapsed
