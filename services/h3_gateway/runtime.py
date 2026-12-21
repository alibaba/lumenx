"""Private Pinngoo ComfyUI runtime and single-instance Xiangongyun controls."""

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import requests

from src.models.xiangongyun_comfyui import (
    PREFIX,
    ComfyH3Client,
    ComfyPending,
    ComfyTerminalError,
    H3ComfyContract,
)
from src.models.xiangongyun_manager import (
    DEFAULT_XIANGONGYUN_OPEN_API,
    XiangongyunClient,
)

WORKFLOW = (
    Path(__file__).resolve().parents[2] / "config/xiangongyun/h3_comfyui_pinngoo.json"
)
DIGEST = "c49fd3de241b4b675c8220c43665f0fdb7ae7ecbdd8000e6fd25daf2deb4d493"
# The worker host owns an authenticated forward to this instance's loopback.
ORIGIN = "http://127.0.0.1:18188"


@dataclass(frozen=True)
class Profile:
    instance: str
    cap: float
    contract: H3ComfyContract = field(repr=False)

    @classmethod
    def load(cls, env):
        instance = env["H3_XGY_INSTANCE"]
        cap = float(env["H3_XGY_MAX_CNY_HOUR"])
        if (
            not re.fullmatch("[a-z0-9][a-z0-9-]{0,49}", instance)
            or instance == "offline-1"
            or not math.isfinite(cap)
            or cap <= 0
        ):
            raise ValueError("Invalid runtime settings")
        return cls(instance, cap, cls.workflow(env))

    @staticmethod
    def workflow(env):
        contract = H3ComfyContract.from_env(
            {
                PREFIX + "PROFILE": str(WORKFLOW),
                PREFIX + "TOKEN": env.get("H3_XGY_COMFY_TOKEN", ""),
            }
        )
        raw = WORKFLOW.read_bytes()
        if (
            hashlib.sha256(raw).hexdigest() != DIGEST
            or json.loads(raw) != contract.profile
        ):
            raise ValueError("Unexpected workflow revision")
        return contract

    @property
    def binding(self):
        return {
            "gateway": "g3-v1",
            "runtime": "pinngoo-comfyui-8188",
            "image": self.contract.image_id,
            "model": "Singularity_ref2va_Pruned_v1.3_int8",
            "workflow_sha256": DIGEST,
            "instance": self.instance,
            "max_cny_hour": self.cap,
        }


class BootRejected(ValueError):
    pass


class Management(XiangongyunClient):
    def __init__(self, profile, token):
        super().__init__(token.strip())
        self._session.trust_env = False
        self.profile = profile

    def _get(self, url, **kwargs):
        paths = (
            "instances",
            "balance",
            "gpus",
            "image/" + self.profile.contract.image_id,
        )
        if url not in {
            DEFAULT_XIANGONGYUN_OPEN_API + "/open/" + path for path in paths
        }:
            raise ValueError("Unexpected management operation")
        response = self._session.get(url, allow_redirects=False, **kwargs)
        if response.status_code != 200 or response.json().get("success") is False:
            raise ValueError("Management query unavailable")
        return response

    def _post(self, url, **kwargs):
        raise ValueError("Unscoped management write disabled")

    def _command(self, operation, name):
        if name != self.profile.instance or operation not in (
            "boot",
            "shutdown_release_gpu",
        ):
            raise ValueError("Unexpected management target")
        payload = {"id": name}
        if operation == "boot":
            payload.update(gpu_model="NVIDIA GeForce RTX 4090 D 48G", gpu_count=1)
        with self._session.post(
            DEFAULT_XIANGONGYUN_OPEN_API + "/open/instance/" + operation,
            headers=self._headers(),
            json=payload,
            allow_redirects=False,
            timeout=15,
        ) as response:
            receipt = response.json() if response.status_code == 200 else None
            if isinstance(receipt, dict) and receipt.get("success") is True:
                return
            if (
                operation == "boot"
                and isinstance(receipt, dict)
                and receipt.get("success") is False
            ):
                raise BootRejected("Instance boot rejected")
        raise ValueError("Unconfirmed management operation")

    def inspect_instance(self):
        item = self.get_instance(self.profile.instance)
        if (
            not item
            or not self.profile.contract.accepts(item)
            or self.formal_datacenter_id(item) != 1
        ):
            raise ValueError("Unbound instance")
        return item

    def preflight(self):
        offer = self.formal_48g_provision_offer([1])
        if not offer:
            raise ValueError("Stock unavailable")
        if not self.is_formal_48g_stopped_instance(self.inspect_instance()):
            raise ValueError("Dedicated stopped instance required")
        hourly = offer["price_per_hour"] + self.get_image_price_per_hour(
            self.profile.contract.image_id
        )
        balance = self.get_balance()
        if (
            not math.isfinite(balance)
            or hourly > self.profile.cap
            or balance < hourly * 2
        ):
            raise ValueError("Budget unavailable")

    def start(self):
        self._command("boot", self.profile.instance)

    def release(self, name):
        self._command("shutdown_release_gpu", name)

    def status(self, db, name):
        if name != self.profile.instance:
            raise ValueError("Unbound instance")
        item = self.inspect_instance()
        if item.get("status") == "running" and not self.is_formal_48g_instance(item):
            return "wrong_hardware"
        return item.get("status")


class InferenceFailed(ValueError):
    pass


class Runtime(ComfyH3Client):
    def __init__(self, profile):
        super().__init__(ORIGIN, profile.contract)
        self.session = requests.Session()
        self.session.trust_env = False

    def request(self, method, path, **kwargs):
        return self.session.request(
            method,
            ORIGIN + path,
            headers=self.headers,
            timeout=(5, 25),
            allow_redirects=False,
            **kwargs,
        )

    def upload(self, task, request, image):
        suffix = request.reference_image.mime_type.split("/")[1]
        spec = SimpleNamespace(
            id=task,
            prompt=request.prompt,
            duration=request.duration_sec,
            resolution=request.resolution,
        )
        try:
            return self.prepare(spec, [("frame." + suffix, image)])
        except (AttributeError, KeyError, TypeError) as exc:
            raise ValueError("Invalid upload receipt") from exc

    def history(self, prompt):
        try:
            self.result(prompt)
        except ComfyPending:
            return False
        except ComfyTerminalError as exc:
            raise InferenceFailed from exc
        return True

    def fetch(self, prompt, request, path):
        try:
            self.download(self.result(prompt), path)
        except ComfyPending as exc:
            raise ValueError("Output unavailable") from exc
