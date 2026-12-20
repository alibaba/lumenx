"""Xiangongyun (仙宫云) GPU instance lifecycle manager and batch scheduler.

Manages instance status discovery, on-demand booting (/open/instance/boot),
safe shutdown & GPU release (/open/instance/shutdown_release_gpu), and
batch task orchestration for up to 10 video generation jobs per session.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple
import requests
from requests.adapters import HTTPAdapter

logger = logging.getLogger(__name__)

DEFAULT_XIANGONGYUN_OPEN_API = "https://api.xiangongyun.com"
DEFAULT_H3_IMAGE_ID = os.environ.get("XIANGONGYUN_H3_IMAGE_ID", "4750495f-12bf-4bd7-93f4-f05b20dcbb77")
MAX_BATCH_SIZE = 10
_ORIG_REQUESTS_GET = requests.get
_ORIG_REQUESTS_POST = requests.post


class XiangongyunManagerError(RuntimeError):
    """Base error for Xiangongyun management operations."""
    pass


class H3BootStockRejected(XiangongyunManagerError):
    """The provider explicitly rejected allocation; no GPU was acquired."""


class H3ProvisionUncertain(XiangongyunManagerError):
    """Instance creation outcome is unknown; callers must observe before retrying."""


STARTING_STATES = {"booting", "starting", "deploying", "creating"}
STOPPED_STATES = {"shutdown", "stopped"}


@dataclass(frozen=True)
class H3NativeContract:
    image_id: str
    port: int
    ready_path: str
    instance_ids: frozenset[str]
    inference_token: str = field(default="", repr=False)

    @classmethod
    def from_env(cls, env):
        image = env.get("XIANGONGYUN_H3_NATIVE_IMAGE_ID", "").strip()
        port = env.get("XIANGONGYUN_H3_NATIVE_PORT", "").strip()
        path = env.get("XIANGONGYUN_H3_NATIVE_READY_PATH", "").strip()
        if (not image or not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535
                or not re.fullmatch(r"/[A-Za-z0-9_/-]+", path) or "//" in path):
            raise XiangongyunManagerError("未配置已验证的仙宫云原生 H3 镜像、推理端口或就绪路径；未启动生成")
        return cls(image, int(port), path, frozenset(
            x.strip() for x in env.get("XIANGONGYUN_H3_NATIVE_INSTANCE_IDS", "").split(",") if x.strip()
        ), env.get("XIANGONGYUN_H3_INFERENCE_TOKEN", ""))

    def accepts(self, instance):
        iid = instance.get("id")
        image = instance.get("image_id")
        return bool(isinstance(iid, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,49}", iid)
                    and (image == self.image_id if image else iid in self.instance_ids))

    def endpoint(self, instance_id):
        if not isinstance(instance_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,49}", instance_id):
            raise XiangongyunManagerError("仙宫云原生 H3 实例 ID 格式无效")
        return f"https://{instance_id}-{self.port}.container.x-gpu.com"


class XiangongyunClient:
    """HTTP client for Xiangongyun OpenAPI instance lifecycle."""

    def __init__(self, access_token: str, open_api_base: str = DEFAULT_XIANGONGYUN_OPEN_API):
        if not access_token:
            raise XiangongyunManagerError("未配置仙宫云 Access Token，请在平台设置中先绑定账号。")
        self.access_token = access_token.strip()
        self.open_api_base = open_api_base.rstrip("/")
        self._session = requests.Session()
        adapter = HTTPAdapter(pool_connections=8, pool_maxsize=8)
        self._session.mount("http://", adapter)
        self._session.mount("https://", adapter)

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def _get(self, url: str, **kwargs):
        if requests.get is _ORIG_REQUESTS_GET:
            return self._session.get(url, **kwargs)
        return requests.get(url, **kwargs)

    def _post(self, url: str, **kwargs):
        if requests.post is _ORIG_REQUESTS_POST:
            return self._session.post(url, **kwargs)
        return requests.post(url, **kwargs)

    def get_balance(self) -> float:
        """Fetch current balance in CNY."""
        try:
            resp = self._get(
                f"{self.open_api_base}/open/balance",
                headers=self._headers(),
                timeout=10,
            )
            if resp.status_code != 200:
                raise XiangongyunManagerError(f"查询仙宫云余额失败 (HTTP {resp.status_code})")
            payload = resp.json()
            data = payload.get("data") if isinstance(payload, dict) else None
            if isinstance(data, dict) and "balance" in data:
                return float(data["balance"])
            raise XiangongyunManagerError("仙宫云余额响应格式异常")
        except Exception as exc:
            if isinstance(exc, XiangongyunManagerError):
                raise
            raise XiangongyunManagerError(f"无法连接仙宫云余额接口: {exc}") from exc

    def get_image_price_per_hour(self, image_id: str) -> float:
        """Fetch an image's hourly authorization fee from Xiangongyun."""
        if not image_id:
            raise XiangongyunManagerError("仙宫云镜像 ID 无效")
        try:
            resp = self._get(
                f"{self.open_api_base}/open/image/{image_id}",
                headers=self._headers(),
                timeout=10,
            )
            if resp.status_code != 200:
                raise XiangongyunManagerError(f"查询仙宫云镜像费用失败 (HTTP {resp.status_code})")
            payload = resp.json()
        except Exception as exc:
            if isinstance(exc, XiangongyunManagerError):
                raise
            raise XiangongyunManagerError(f"无法连接仙宫云镜像接口: {exc}") from exc
        data = payload.get("data") if isinstance(payload, dict) else None
        raw = data.get("price") if isinstance(data, dict) else None
        if isinstance(raw, bool):
            raise XiangongyunManagerError("仙宫云镜像费用响应格式异常")
        try:
            from decimal import Decimal, InvalidOperation
            price = Decimal(str(raw))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise XiangongyunManagerError("仙宫云镜像费用响应格式异常") from exc
        if not price.is_finite() or price < 0:
            raise XiangongyunManagerError("仙宫云镜像费用响应格式异常")
        return float(price)

    def list_instances(self) -> List[Dict[str, Any]]:
        """List all instances under the account."""
        try:
            resp = self._get(
                f"{self.open_api_base}/open/instances",
                headers=self._headers(),
                timeout=10,
            )
            if resp.status_code != 200:
                raise XiangongyunManagerError(f"查询仙宫云实例列表失败 (HTTP {resp.status_code})")
            payload = resp.json()
            data = payload.get("data") if isinstance(payload, dict) else None
            if isinstance(data, dict):
                raw_list = data.get("list")
                if isinstance(raw_list, list):
                    return [item for item in raw_list if isinstance(item, dict)]
            return []
        except Exception as exc:
            if isinstance(exc, XiangongyunManagerError):
                raise
            raise XiangongyunManagerError(f"无法连接仙宫云实例接口: {exc}") from exc

    def get_instance(self, instance_id: str) -> Optional[Dict[str, Any]]:
        """Get details of a single instance."""
        instances = self.list_instances()
        for inst in instances:
            if inst.get("id") == instance_id:
                return inst
        return None

    def boot_managed_instance(self, instance_id: str) -> Dict[str, Any]:
        """Boot an existing managed instance without re-requesting its GPU binding."""
        return self.boot_instance(instance_id)

    def boot_instance(self, instance_id: str, *, formal_48g: bool = False) -> Dict[str, Any]:
        """Boot an existing instance, explicitly requesting one 48 GB card in formal mode."""
        payload: Dict[str, Any] = {"id": instance_id}
        if formal_48g:
            payload.update(gpu_model="NVIDIA GeForce RTX 4090 D 48G", gpu_count=1)
        try:
            resp = self._post(
                f"{self.open_api_base}/open/instance/boot",
                json=payload,
                headers=self._headers(),
                timeout=15,
                **({"allow_redirects": False} if formal_48g else {}),
            )
            if resp.status_code != 200:
                raise XiangongyunManagerError(
                    f"仙宫云实例开机请求失败 (HTTP {resp.status_code}): {resp.text[:200]}"
                )
            result = resp.json()
            if isinstance(result, dict) and result.get("success") is False:
                msg = result.get("message") or result.get("msg") or "未知错误"
                if any(word in msg for word in ("可用GPU不足", "GPU型号暂时不可用")):
                    raise H3BootStockRejected(msg)
                raise XiangongyunManagerError(f"仙宫云开机拒绝: {msg}")
            if not isinstance(result, dict) or result.get("success") is not True:
                raise XiangongyunManagerError("仙宫云开机回执未确认")
            return result
        except Exception as exc:
            if isinstance(exc, XiangongyunManagerError):
                raise
            raise XiangongyunManagerError(f"开机请求网络异常: {exc}") from exc

    def shutdown_release_gpu(self, instance_id: str, *, formal_48g: bool = False) -> Dict[str, Any]:
        """Request shutdown and GPU release for an instance."""
        try:
            resp = self._post(
                f"{self.open_api_base}/open/instance/shutdown_release_gpu",
                json={"id": instance_id},
                headers=self._headers(),
                timeout=15,
                **({"allow_redirects": False} if formal_48g else {}),
            )
            if resp.status_code != 200:
                logger.warning(
                    f"仙宫云关机释放 GPU 失败 (HTTP {resp.status_code}): {resp.text[:200]}"
                )
            return resp.json() if resp.status_code == 200 else {}
        except Exception as exc:
            logger.warning(f"关机释放 GPU 网络异常: {exc}")
            return {}

    def list_gpus(self) -> List[Dict[str, Any]]:
        """List available GPU models and stock counts across datacenters."""
        try:
            resp = self._get(
                f"{self.open_api_base}/open/gpus",
                headers=self._headers(),
                timeout=10,
            )
            if resp.status_code != 200:
                raise XiangongyunManagerError(f"查询仙宫云 GPU 库存失败 (HTTP {resp.status_code})")
            payload = resp.json()
            data = payload.get("data") if isinstance(payload, dict) else None
            if isinstance(data, list):
                return [item for item in data if isinstance(item, dict)]
            return []
        except Exception as exc:
            if isinstance(exc, XiangongyunManagerError):
                raise
            raise XiangongyunManagerError(f"无法连接仙宫云 GPU 库存接口: {exc}") from exc

    def has_available_gpu_for_instance(self, instance: Dict[str, Any]) -> bool:
        """Check current stock for a stopped instance's exact GPU and data center."""
        instance_model = str(instance.get("gpu_model") or instance.get("gpu") or "").strip().lower()
        if not instance_model:
            return False
        instance_dc = str(instance.get("data_center_name") or instance.get("data_center") or "").strip().lower()
        def matches(model: str) -> bool:
            normalized = model.strip().lower()
            return normalized == instance_model or normalized.endswith(instance_model) or instance_model.endswith(normalized)
        for gpu in self.list_gpus():
            provider_model = str(gpu.get("gpu_model") or gpu.get("name") or "")
            if not matches(provider_model):
                continue
            data_centers = gpu.get("data_centers")
            if isinstance(data_centers, list) and data_centers:
                for data_center in data_centers:
                    if not isinstance(data_center, dict):
                        continue
                    dc_name = str(data_center.get("name") or data_center.get("data_center_name") or "").strip().lower()
                    if instance_dc and dc_name and dc_name != instance_dc:
                        continue
                    if int(data_center.get("available") or 0) > 0:
                        return True
                continue
            if int(gpu.get("available") or 0) > 0:
                return True
        return False

    @staticmethod
    def formal_datacenter_id(instance: Dict[str, Any]) -> int | None:
        dc = instance.get("data_center_id")
        if type(dc) is int and dc > 0:
            return dc
        if dc is None and instance.get("data_center_name") == "浙江一区":
            return 1
        return None

    @classmethod
    def _is_formal_single_card(cls, instance: Dict[str, Any], datacenter_id: int) -> bool:
        count = instance.get("gpu_used")
        return type(count) is int and count == 1 and cls.formal_datacenter_id(instance) == datacenter_id

    @classmethod
    def is_formal_48g_instance(cls, instance: Dict[str, Any], *, datacenter_id: int = 1) -> bool:
        """Verify the running hardware reported after a formal boot."""
        model = str(instance.get("gpu_model") or "").strip().lower().removeprefix("nvidia geforce ")
        return (instance.get("status") == "running" and model == "rtx 4090 d 48g"
                and cls._is_formal_single_card(instance, datacenter_id))

    @classmethod
    def is_formal_48g_stopped_instance(cls, instance: Dict[str, Any], *, datacenter_id: int = 1) -> bool:
        model = str(instance.get("gpu_model") or "").strip().lower().removeprefix("nvidia geforce ")
        return (instance.get("status") == "shutdown"
                and model in {"rtx 4090 d", "rtx 4090 d 24g", "rtx 4090 d 48g"}
                and cls._is_formal_single_card(instance, datacenter_id))

    @classmethod
    def is_formal_48g_starting_instance(cls, instance: Dict[str, Any], *, datacenter_id: int = 1) -> bool:
        """A freshly deployed instance still starting; hardware is rechecked once running.

        Provider deploy is asynchronous and auto-starts the instance. While it reports a
        transitional status, no boot request or generation may be issued; callers wait and
        then apply the strict running/stopped checks.
        """
        status = str(instance.get("status") or "").lower()
        if status not in STARTING_STATES or cls.formal_datacenter_id(instance) != datacenter_id:
            return False
        model = str(instance.get("gpu_model") or "").strip().lower().removeprefix("nvidia geforce ")
        if model and model != "rtx 4090 d 48g":
            return False
        count = instance.get("gpu_used")
        return count is None or (type(count) is int and count == 1)

    def formal_48g_preflight(self, instance: Dict[str, Any], *, datacenter_id: int = 1) -> str | None:
        # A warm instance kept by the formal scheduler is already allocated and can be reused
        # without another stock check. Any other running state still requires a fresh boot.
        if self.is_formal_48g_instance(instance, datacenter_id=datacenter_id):
            return None
        if not self.is_formal_48g_stopped_instance(instance, datacenter_id=datacenter_id):
            location = "浙江一区原" if datacenter_id == 1 else "原机房的"
            return f"H3 48 GB 要求{location}单卡实例已关机"
        return self.formal_48g_stock_blocker(datacenter_id=datacenter_id)

    def formal_48g_stocked_datacenters(self) -> dict[int, str]:
        stocked = {}
        for gpu in self.list_gpus():
            model = str(gpu.get("gpu_model") or "").strip().lower().removeprefix("nvidia geforce ")
            memory = gpu.get("gpu_memory")
            if model != "rtx 4090 d 48g" or type(memory) is not int or memory != 48:
                continue
            centers = gpu.get("data_centers")
            if not isinstance(centers, list):
                continue
            for center in centers:
                if not isinstance(center, dict):
                    continue
                dc = center.get("data_center_id")
                available = center.get("available")
                if type(dc) is int and dc > 0 and type(available) is int and available > 0:
                    stocked[dc] = str(center.get("name") or ("浙江一区" if dc == 1 else dc))
        return stocked

    def formal_48g_stock_blocker(self, *, datacenter_id: int = 1) -> str | None:
        if datacenter_id in self.formal_48g_stocked_datacenters():
            return None
        location = "浙江一区" if datacenter_id == 1 else f"机房 {datacenter_id}"
        return f"{location} RTX 4090 D 48G 无可核实库存"

    def formal_48g_provision_offer(self, datacenters) -> Optional[dict]:
        """Return the cheapest in-stock 48 GB single-card option in an allowed datacenter."""
        from decimal import Decimal, InvalidOperation

        allowed = {int(dc) for dc in datacenters if type(dc) is int and dc > 0}
        if not allowed:
            return None
        options = []
        for gpu in self.list_gpus():
            model_raw = str(gpu.get("gpu_model") or "").strip()
            model = model_raw.lower().removeprefix("nvidia geforce ")
            memory = gpu.get("gpu_memory")
            if model != "rtx 4090 d 48g" or type(memory) is not int or memory != 48:
                continue
            try:
                price = Decimal(str(gpu.get("price_per_hour")))
            except (InvalidOperation, TypeError, ValueError):
                continue
            if not price.is_finite() or price <= 0:
                continue
            centers = gpu.get("data_centers")
            if not isinstance(centers, list):
                continue
            for center in centers:
                if not isinstance(center, dict):
                    continue
                dc = center.get("data_center_id")
                available = center.get("available")
                if type(dc) is not int or dc not in allowed or type(available) is not int or available <= 0:
                    continue
                name = str(center.get("name") or center.get("data_center_name")
                           or ("浙江一区" if dc == 1 else f"机房 {dc}"))
                options.append({
                    "gpu_model": model_raw or "NVIDIA GeForce RTX 4090 D 48G",
                    "data_center_id": dc,
                    "data_center_name": name,
                    "price_per_hour": float(price),
                })
        if not options:
            return None
        options.sort(key=lambda item: (item["price_per_hour"], item["data_center_id"]))
        return options[0]

    def pilot_preflight(self, instance, *, trial_48g=False):
        """Gate one pilot boot on instance facts, the hourly cap, balance and same-datacenter stock.

        An instance-level restore quote is used when the provider returns one; otherwise the
        instance's own hourly rate is the cap basis and the real charge is checked after the run.
        """
        from decimal import Decimal, InvalidOperation

        model = str(instance.get('gpu_model') or '').strip().lower().removeprefix('nvidia geforce ')
        memory = 48 if trial_48g else 24
        models = {'rtx 4090 d 48g'} if trial_48g else {'rtx 4090 d', 'rtx 4090 d 24g'}
        cap = Decimal('3.69' if trial_48g else '2.39')
        dc = instance.get('data_center_id')
        if (instance.get('status') != 'shutdown' or model not in models
                or (dc is not None and (type(dc) is not int or dc <= 0))
                or type(instance.get('gpu_used')) is not int or instance['gpu_used'] != 1):
            return '无法确认原实例已关机且绑定单张指定 GPU 和机房'
        if trial_48g and not (dc == 1 or (dc is None and instance.get('data_center_name') == '浙江一区')):
            return 'H3 48 GB 测试仅允许浙江一区'
        quote = instance.get('restore_quote')
        if isinstance(quote, dict) and quote.get('includes_image_fee') is True and quote.get('currency') == 'CNY':
            source, raw = '含镜像费恢复报价', quote.get('price_per_hour')
        elif trial_48g:
            return '无法确认 H3 48 GB 含镜像费恢复报价'
        else:
            source, raw = '实例小时费率', instance.get('price_per_hour')
        try:
            price = Decimal(str(raw))
        except InvalidOperation:
            return f'无法确认原实例{source}'
        if not price.is_finite() or not 0 < price <= cap:
            return f'原实例{source}无效或超出 ¥{cap}/小时'
        try:
            balance = Decimal(str(self.get_balance()))
        except (InvalidOperation, TypeError, ValueError):
            return '无法确认账户余额'
        if not balance.is_finite() or balance < price * 2:
            return '账户余额不足以覆盖两小时实例费用'
        stock = self.list_gpus()
        if dc is None:
            instance_dc_name = str(instance.get('data_center_name') or '').strip().lower()
            candidates = set()
            if instance_dc_name:
                for gpu in stock:
                    name = str(gpu.get('gpu_model') or '').strip().lower().removeprefix('nvidia geforce ')
                    if name != model or type(gpu.get('gpu_memory')) is not int or gpu['gpu_memory'] != memory:
                        continue
                    centers = gpu.get('data_centers')
                    if not isinstance(centers, list):
                        continue
                    for center in centers:
                        center_name = str(center.get('name') or center.get('data_center_name') or '').strip().lower()
                        center_id = center.get('data_center_id')
                        available = center.get('available')
                        if (center_name == instance_dc_name and type(center_id) is int and center_id > 0
                                and type(available) is int and available > 0):
                            candidates.add(center_id)
            if len(candidates) != 1:
                return f'无法确认原机房的 {memory} GB GPU 库存'
            dc = candidates.pop()
            if trial_48g and dc != 1:
                return 'H3 48 GB 测试仅允许浙江一区'

        for gpu in stock:
            name = str(gpu.get('gpu_model') or '').strip().lower().removeprefix('nvidia geforce ')
            if name != model or type(gpu.get('gpu_memory')) is not int or gpu['gpu_memory'] != memory:
                continue
            centers = gpu.get('data_centers')
            if isinstance(centers, list) and any(
                isinstance(c, dict) and type(c.get('data_center_id')) is int and c['data_center_id'] == dc
                and type(c.get('available')) is int and c['available'] > 0 for c in centers
            ):
                return None
        return f'无法确认原机房的 {memory} GB GPU 库存'

    def select_available_gpu_for_deploy(self, preferred_dc_id: int = 1) -> Optional[Tuple[str, int]]:
        """Select the best in-stock GPU model and data_center_id (preferring 48G for H3)."""
        gpus = self.list_gpus()
        candidates: List[Tuple[int, float, str, int]] = []
        for g in gpus:
            gpu_model = str(g.get("gpu_model") or g.get("name") or "").strip()
            if not gpu_model:
                continue
            gpu_mem = int(g.get("gpu_memory") or 0)
            price = float(g.get("price_per_hour") or 999.0)
            dcs = g.get("data_centers")
            if isinstance(dcs, list) and dcs:
                for dc in dcs:
                    if not isinstance(dc, dict):
                        continue
                    avail = int(dc.get("available") or 0)
                    if avail > 0:
                        dc_id = int(dc.get("data_center_id") or preferred_dc_id)
                        mem_tier = 2 if gpu_mem >= 48 else (1 if gpu_mem >= 24 else 0)
                        candidates.append((mem_tier, -price, gpu_model, dc_id))
            elif int(g.get("available") or 0) > 0:
                mem_tier = 2 if gpu_mem >= 48 else (1 if gpu_mem >= 24 else 0)
                candidates.append((mem_tier, -price, gpu_model, preferred_dc_id))
        if not candidates:
            return None
        candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
        _, _, best_gpu, best_dc = candidates[0]
        return best_gpu, best_dc

    def deploy_instance(
        self,
        *,
        gpu_model: str,
        data_center_id: int = 1,
        image_id: str = DEFAULT_H3_IMAGE_ID,
        name: Optional[str] = None,
    ) -> str:
        """Create one stopped instance in the caller's account; the user must confirm first."""
        payload: Dict[str, Any] = {
            "gpu_model": gpu_model,
            "gpu_count": 1,
            "data_center_id": data_center_id,
            "image": image_id,
            "image_type": "community",
            "storage": False,
            "storage_mount_path": "/root/cloud",
            "system_disk_expand": False,
            "system_disk_expand_size": 0,
            "name": name or f"LumenX-H3-{int(time.time())}",
        }
        try:
            resp = self._post(
                f"{self.open_api_base}/open/instance/deploy",
                json=payload,
                headers=self._headers(),
                timeout=20,
            )
        except Exception as exc:
            raise H3ProvisionUncertain(f"仙宫云创建实例网络异常: {exc}") from exc
        if resp.status_code != 200:
            message = f"仙宫云创建实例失败 (HTTP {resp.status_code}): {resp.text[:200]}"
            if resp.status_code >= 500:
                raise H3ProvisionUncertain(message)
            raise XiangongyunManagerError(message)
        try:
            result = resp.json()
        except Exception as exc:
            raise H3ProvisionUncertain("仙宫云创建实例返回格式异常") from exc
        if isinstance(result, dict) and result.get("success") is False:
            msg = result.get("message") or result.get("msg") or "未知错误"
            raise XiangongyunManagerError(f"仙宫云创建实例拒绝: {msg}")
        data = result.get("data") if isinstance(result, dict) else None
        inst_id = (
            data.get("id") if isinstance(data, dict)
            else (result.get("id") if isinstance(result, dict) else None)
        )
        if not isinstance(inst_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,49}", inst_id):
            raise H3ProvisionUncertain("仙宫云创建实例返回格式异常（未包含有效实例 ID）")
        return inst_id

    def list_running_endpoints(self) -> List[str]:
        """Return all currently running instance endpoint URLs."""
        endpoints: List[str] = []
        for inst in self.list_instances():
            if str(inst.get("status") or "").lower() == "running":
                ip = inst.get("public_ip") or inst.get("ip")
                port = inst.get("port") or 8000
                if ip:
                    endpoints.append(f"http://{ip}:{port}")
        return endpoints

    def probe_native(self, endpoint: str, contract: H3NativeContract) -> tuple[bool, str]:
        try:
            headers = {"Authorization": f"Bearer {contract.inference_token}"} if contract.inference_token else {}
            response = self._get(endpoint + contract.ready_path, timeout=2, allow_redirects=False,
                                 **({"headers": headers} if headers else {}))
            return response.status_code == 200, f"HTTP {response.status_code}"
        except requests.RequestException as exc:
            return False, type(exc).__name__

    def wait_until_managed_ready(
        self, instance_id: str, timeout_sec: int = 300,
        poll_interval: Optional[float] = None,
        probe_fn: Optional[Callable[[str], bool]] = None,
        *, contract: H3NativeContract, newly_deployed: bool = False,
    ) -> str:
        """Wait for a managed instance using the validated native H3 contract."""
        return self.wait_until_ready(
            instance_id, timeout_sec=timeout_sec, poll_interval=poll_interval,
            probe_fn=probe_fn, contract=contract, newly_deployed=newly_deployed,
        )

    def wait_until_ready(
        self, instance_id: str, timeout_sec: int = 300,
        poll_interval: Optional[float] = None,
        probe_fn: Optional[Callable[[str], bool]] = None,
        *, contract: H3NativeContract, newly_deployed: bool = False,
    ) -> str:
        start = time.monotonic()
        endpoint = contract.endpoint(instance_id)
        status, probe = "未出现", "尚未探测"
        while (elapsed := time.monotonic() - start) < timeout_sec:
            inst = self.get_instance(instance_id)
            if inst:
                status = str(inst.get("status") or "未知").lower()
                if status == "running":
                    if not contract.accepts(inst) and not (newly_deployed and not inst.get("image_id")):
                        raise XiangongyunManagerError("仙宫云实例未匹配已验证的原生 H3 映射")
                    ready, probe = ((probe_fn(endpoint), "自定义就绪探测") if probe_fn
                                    else self.probe_native(endpoint, contract))
                    if ready:
                        return endpoint
                elif status in {"error", "failed", "aborted"}:
                    raise XiangongyunManagerError(f"仙宫云实例启动失败：{status}")
            interval = poll_interval if poll_interval is not None else (1.5 if elapsed < 30 else 2.5)
            time.sleep(max(0, min(interval, timeout_sec - (time.monotonic() - start))))
        stage = "推理服务未就绪" if status == "running" else "实例启动超时"
        raise XiangongyunManagerError(f"仙宫云{stage}（{timeout_sec} 秒，最后状态：{status}，探测：{probe}）")

    def release_and_verify(self, instance_id: str, timeout_sec: int = 180) -> str:
        deadline = time.monotonic() + timeout_sec
        requested = False
        while time.monotonic() < deadline:
            try:
                status = str((self.get_instance(instance_id) or {}).get("status") or "").lower()
                if status == "shutdown":
                    return "released"
                # Release once the asynchronous boot finishes; a release sent while
                # still booting may be accepted without actually stopping the GPU.
                if status in {"running", "stopped", "error", "failed", "aborted"} and not requested:
                    requested = True  # A lost response does not permit replay.
                    response = self.shutdown_release_gpu(instance_id)
                    if not isinstance(response, dict) or response.get("success") is not True:
                        return "release_failed"
            except XiangongyunManagerError:
                pass
            time.sleep(max(0, min(5, deadline - time.monotonic())))
        # "release_pending" means no release was ever sent because the boot had not finished;
        # "release_unconfirmed" means one was sent and must never be replayed.
        return "release_unconfirmed" if requested else "release_pending"


_H3_PREFERRED_GPU_KEYWORDS = ("4090", "a100", "l40", "h100", "h800", "4090d")


def resolve_gpu_model_for_instance(inst: Optional[Dict[str, Any]]) -> Optional[str]:
    """Return the instance's GPU model or recommended H3 default for auto-boot."""
    if not isinstance(inst, dict):
        return None
    raw_gpu = str(inst.get("gpu_model") or inst.get("gpu") or "").strip()
    if raw_gpu:
        return raw_gpu
    name = str(inst.get("name") or "").lower()
    for kw in _H3_PREFERRED_GPU_KEYWORDS:
        if kw in name:
            return kw.upper()
    return "RTX 4090"


def select_best_h3_instance(instances: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Automatically match the best Xiangongyun instance (running + H3-capable GPU first)."""
    if not instances:
        return None

    def _score(inst: Dict[str, Any]) -> tuple[int, int, int]:
        status = str(inst.get("status") or "").lower()
        is_running = 1 if status == "running" else 0
        gpu_text = f"{inst.get('gpu_model', '')} {inst.get('name', '')}".lower()
        is_h3 = 1 if ("h3" in gpu_text or "minimax" in gpu_text) else 0
        gpu_rank = 0
        for idx, kw in enumerate(_H3_PREFERRED_GPU_KEYWORDS):
            if kw in gpu_text:
                gpu_rank = len(_H3_PREFERRED_GPU_KEYWORDS) - idx
                break
        return (is_running, is_h3, gpu_rank)

    return max(instances, key=_score)


def ensure_h3_instance(client: XiangongyunClient) -> Tuple[str, Optional[str], bool]:
    """Return an existing H3 instance; automatic instance creation is disabled."""
    instances = client.list_instances()
    if instances:
        best = select_best_h3_instance(instances)
        if best is not None:
            inst_id = str(best.get("id"))
            gpu_model = resolve_gpu_model_for_instance(best)
            if str(best.get("status") or "").lower() != "running":
                client.boot_instance(inst_id)
            return inst_id, gpu_model, False

    raise XiangongyunManagerError(
        "当前仙宫云账号没有可用的 H3 实例，自动部署已关闭；"
        "请先在仙宫云控制台创建并启动符合 H3 合同的实例后再重试。"
    )


class XiangongyunBatchRegistry:
    """In-memory thread-safe state registry for active and recent batch jobs."""

    def __init__(self):
        self._lock = threading.Lock()
        self._batches: Dict[str, Dict[str, Any]] = {}

    def register_batch(
        self,
        batch_id: str,
        project_id: str,
        frame_ids: List[str],
        task_ids: List[str],
        instance_id: str,
        auto_shutdown: bool = True,
    ) -> Dict[str, Any]:
        with self._lock:
            record = {
                "batch_id": batch_id,
                "project_id": project_id,
                "instance_id": instance_id,
                "frame_ids": list(frame_ids),
                "task_ids": list(task_ids),
                "auto_shutdown": auto_shutdown,
                "status": "queued",  # queued, booting, running, completed, failed, cancelled
                "current_step": "准备中",
                "completed_count": 0,
                "total_count": len(frame_ids),
                "error": None,
                "created_at": time.time(),
                "updated_at": time.time(),
            }
            self._batches[batch_id] = record
            return dict(record)

    def get_batch(self, batch_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            record = self._batches.get(batch_id)
            return dict(record) if record else None

    def update_batch(self, batch_id: str, **kwargs: Any) -> Optional[Dict[str, Any]]:
        with self._lock:
            record = self._batches.get(batch_id)
            if not record:
                return None
            record.update(kwargs)
            record["updated_at"] = time.time()
            return dict(record)

    def find_active_batch_for_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            for b in self._batches.values():
                if b["project_id"] == project_id and (b["status"] in {"queued", "booting", "running"} or b.get("release_status") in {"pending", "releasing"}):
                    return dict(b)
            return None


batch_registry = XiangongyunBatchRegistry()
