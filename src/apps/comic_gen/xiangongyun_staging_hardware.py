"""Explicit hardware wiring for an isolated Studio H3 app, never auto-installed."""

from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
from typing import TYPE_CHECKING

import requests

from ...models.xiangongyun_comfyui import PREFIX, ComfyH3Client, batch_contract
from ...models.xiangongyun_manager import DEFAULT_XIANGONGYUN_OPEN_API, XiangongyunClient

if TYPE_CHECKING:
    from .api import OfflineH3Adapters
    from ..platform.service import PlatformService


class _ScopedProvider(XiangongyunClient):
    def __init__(self, token: str, instance: str, execute: bool):
        if not isinstance(token, str) or not token.strip():
            raise ValueError('An explicit staging provider credential is required')
        super().__init__(token, open_api_base=DEFAULT_XIANGONGYUN_OPEN_API)
        self._instance = instance
        self._execute = execute
        self._session.trust_env = False

    def _get(self, url, **kwargs):
        return super()._get(url, allow_redirects=False, **kwargs)

    def _post(self, url, **kwargs):
        if not self._execute:
            raise PermissionError('Staging hardware execution is disabled')
        return super()._post(url, allow_redirects=False, **kwargs)

    def _check(self, instance_id):
        if instance_id != self._instance:
            raise ValueError('Instance is outside the staging binding')

    def _check_execution(self, instance_id):
        self._check(instance_id)
        if not self._execute:
            raise PermissionError('Staging hardware execution is disabled')

    def get_instance(self, instance_id):
        self._check(instance_id)
        instance = super().get_instance(instance_id)
        if instance is not None:
            self._check(instance.get('id'))
        return instance

    def boot_instance(self, instance_id):
        self._check_execution(instance_id)
        return super().boot_instance(instance_id)

    def wait_until_ready(self, instance_id, **kwargs):
        self._check_execution(instance_id)
        return super().wait_until_ready(instance_id, **kwargs)

    def release_and_verify(self, instance_id):
        self._check_execution(instance_id)
        return super().release_and_verify(instance_id)

    def shutdown_release_gpu(self, instance_id):
        self._check_execution(instance_id)
        return super().shutdown_release_gpu(instance_id)


class _ReadOnlyProvider:
    def __init__(self, client):
        self._client = client

    def get_instance(self, instance_id):
        return self._client.get_instance(instance_id)

    def list_gpus(self):
        return self._client.list_gpus()

    def get_balance(self):
        return self._client.get_balance()

    def pilot_preflight(self, instance, *, trial_48g=False):
        self._client._check(instance.get('id'))
        return XiangongyunClient.pilot_preflight(self, instance, trial_48g=trial_48g)


class _LifecycleProvider(_ReadOnlyProvider):
    def __init__(self, client, contract):
        super().__init__(client)
        self._contract = contract

    def pilot_preflight(self, instance, *, trial_48g=False):
        if not self._client._execute:
            return 'Staging hardware execution is disabled'
        return super().pilot_preflight(instance, trial_48g=trial_48g)

    def boot_instance(self, instance_id):
        return self._client.boot_instance(instance_id)

    def wait_until_ready(self, instance_id, *, contract, probe_fn, **kwargs):
        self._client._check_execution(instance_id)
        if contract != self._contract or not callable(probe_fn):
            raise ValueError('Readiness probe requires the staging ComfyUI contract')
        return self._client.wait_until_ready(instance_id, contract=self._contract, probe_fn=probe_fn, **kwargs)

    def release_and_verify(self, instance_id):
        return self._client.release_and_verify(instance_id)

    def shutdown_release_gpu(self, instance_id):
        return self._client.shutdown_release_gpu(instance_id)


class _StagingComfyClient(ComfyH3Client):
    def request(self, method, path, **kwargs):
        # Keep staging credentials off ambient proxies and netrc configuration.
        with requests.Session() as session:
            session.trust_env = False
            return session.request(method, self.endpoint + path, headers=self.headers,
                                   timeout=(5, 25), allow_redirects=False, **kwargs)


def build_h3_staging_hardware_adapters(
    *, platform: 'PlatformService', actor: str, project: str, instance: str,
    profile: Path, estimate_cny: str, batch_budget_cny: str, daily_budget_cny: str,
    inference_token: str = '', allow_execution: bool = False, admission_open: bool = False,
) -> 'OfflineH3Adapters':
    """Build without network I/O. The caller must supply a separately isolated platform.

    Keep read-only preflight outside the scheduler; mounting adapters starts its worker.
    """
    from .api import OfflineH3Adapters

    if any(not callable(getattr(platform, method, None)) for method in
           ('authenticate', 'resolve_xiangongyun_token', 'is_project_bound')):
        raise ValueError('An explicit isolated platform binding is required')
    if any(not isinstance(value, str) or not value.strip() for value in (actor, project, instance)):
        raise ValueError('Explicit staging actor, project and instance are required')
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,49}', instance):
        raise ValueError('Invalid staging instance ID')
    if not isinstance(allow_execution, bool) or not isinstance(admission_open, bool):
        raise ValueError('Staging switches must be explicit booleans')
    if admission_open and not allow_execution:
        raise ValueError('Admission requires separately authorized hardware execution')
    if not isinstance(profile, Path) or not profile.is_absolute():
        raise ValueError('An absolute staging workflow path is required')
    if not isinstance(inference_token, str):
        raise ValueError('Invalid staging inference credential')
    for value in (estimate_cny, batch_budget_cny, daily_budget_cny):
        try:
            if not isinstance(value, str) or not Decimal(value).is_finite() or Decimal(value) <= 0:
                raise ValueError('Staging budget values must be positive decimal strings')
        except InvalidOperation as exc:
            raise ValueError('Invalid staging budget value') from exc

    scope = dict(ENABLED='1' if admission_open else '0', ACTOR=actor, PROJECT=project,
                 INSTANCE=instance, ESTIMATE_CNY=estimate_cny, BATCH_BUDGET_CNY=batch_budget_cny,
                 DAILY_BUDGET_CNY=daily_budget_cny)
    environment = {f'{PREFIX}STAGING_{key}': value for key, value in scope.items()}
    environment.update({PREFIX + 'PROFILE': str(profile), PREFIX + 'TOKEN': inference_token,
                        'XIANGONGYUN_OPEN_API_BASE': DEFAULT_XIANGONGYUN_OPEN_API})
    _, expected_contract = batch_contract(environment, selected='comfyui')
    expected_endpoint = expected_contract.endpoint(instance)

    def readonly(token):
        return _ReadOnlyProvider(_ScopedProvider(token, instance, False))

    def provider(token):
        return _LifecycleProvider(_ScopedProvider(token, instance, allow_execution), expected_contract)

    def comfy(endpoint, contract):
        if not allow_execution:
            raise PermissionError('Staging hardware execution is disabled')
        if endpoint != expected_endpoint or contract != expected_contract:
            raise ValueError('ComfyUI endpoint or contract is outside the staging binding')
        return _StagingComfyClient(expected_endpoint, expected_contract)

    return OfflineH3Adapters(environment=environment, platform=platform, readonly=readonly,
                             provider=provider, comfy=comfy)
