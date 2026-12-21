# ─────────────────────────────────────────────────────────────────────────────
# IMPORTANT — handler async/sync convention (audited 2026-05-21):
#
# DEFAULT every new endpoint to `def`, NOT `async def`.
#
# FastAPI's contract:
#   - `async def` handlers run on the asyncio event loop. If the body does any
#     blocking I/O (sync HTTP call, json.dump, requests.post, openai sync
#     client, ffmpeg via subprocess.run, etc.) it FREEZES every other request
#     until the blocking call returns — including unrelated GETs the modal
#     uses to load config. Symptom: "modal stuck on 加载配置中...".
#   - `def` handlers get auto-dispatched to anyio's threadpool, so blocking
#     I/O doesn't touch the event loop. Concurrent requests stay responsive.
#
# Use `async def` ONLY when the body has `await` (streaming uploads, real
# asyncio primitives, awaiting `call_next` in middleware, asyncio.to_thread).
#
# The 7 legitimate async endpoints (verified to use await): middleware
# add_cache_control_header, create_project, reparse_project,
# import_file_preview, import_file_confirm, upload_t2i_frame,
# analyze_script_for_styles. All others are `def` for a reason.
# ─────────────────────────────────────────────────────────────────────────────
from contextlib import asynccontextmanager, contextmanager
from fastapi import FastAPI, APIRouter, HTTPException, BackgroundTasks, UploadFile, File, Request, Depends, Query
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, ValidationError, StrictBool, StrictInt, StrictStr, field_validator
from typing import Optional, Dict, List, Any, Annotated, Literal, Callable
import asyncio
import math
import time
from dataclasses import dataclass
import json
import hashlib
import os
import shutil
import sys
import uuid
import logging
import tempfile
import threading
from pathlib import Path
from urllib.parse import quote, urlsplit
if os.environ.get("LUMENX_TEST_ISOLATED") != "1":
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:
        pass
from src.lumenx_service_identity import LUMENX_PROTOCOL_VERSION, LUMENX_SERVICE_NAME
from .models import (
    DialogueAudioOptions,
    ArtDirection,
    PromptConfig,
    ProviderBackend,
    ProviderRoutingConfig,
    Script,
    Series,
    STORYBOARD_FRAME_MAX_REFERENCE_IMAGES,
    STORYBOARD_REFERENCE_LIMIT_MESSAGE,
    StoryboardFrame,
    StoryboardReferenceLimitError,
    VideoTask,
)
from ...core.compute_routing import (
    RouteAdmissionDecision,
    RouteAdmissionRequest,
    RouteDecision,
    RouteResolutionError,
    ShotRoutingRequest,
    default_compute_route_resolver,
)
from fastapi.responses import JSONResponse, Response
from ...utils.json_storage import (
    StorageConflictError, StorageError, serialize_json,
    read_json, atomic_write_json, atomic_write_text,
)
from .documents import (
    DocumentNotFound,
    DocumentProjectNotFound,
    DocumentStore,
    UnsafeDocumentId,
)
from ...utils.app_access import (
    AppAccessState,
    LumenXAccessMiddleware,
    configure_app_access,
    is_access_required,
    is_request_authenticated,
)
from ...core.token_usage import bind_token_usage_recorder, reset_token_usage_recorder
from ...core.provider_credentials import bind_provider_credentials, current_provider_credential, reset_provider_credential
from ...core.compute_billing import bind_compute_billing, current_compute_billing, reset_compute_billing
from ...utils.media_static import ManagedMediaStaticFiles
from .series_import import ConfirmImportRequest, ImportPreviewUnavailable, MAX_IMPORT_TEXT_BYTES
from .series_episode import CreateSeriesEpisodeRequest, SeriesEpisodeCreationReceipt
from ...utils.app_logging import app_log_context, create_app_file_handler
from dotenv import dotenv_values, set_key
from ...utils.runtime_environment import RuntimeEnvironment, validate_environment
from ...utils.request_identity import validate_client_request_id
from ...models.provider_runtime import (
    ProviderRuntimeBuildResult,
    build_provider_runtime_for_admission,
    build_provider_runtime_for_scope,
)
from ...models.provider_tasks import ProviderScope
from .provider_runtime import build_studio_provider_recovery_runtime
from .project_package import DEFAULT_MAX_PACKAGE_BYTES, ProjectPackageError
from .asset_image_execution import AssetImageRequestCommand, AssetImageRequestNotFound
from .asset_image_wire import asset_image_request_wire
from .motion_reference import MotionReferenceAdmissionRejected
from ..atelier.api import router as atelier_router
from ..atelier.export_history import ExportReferenceCheckUnavailable
from ...utils.media_refs import payload_contains_managed_ref
from ..atelier.export_history_api import router as atelier_export_history_router
from ..atelier.sequence_export_api import router as atelier_sequence_export_router
from ..atelier.generation_api import router as atelier_generation_router
from ..atelier.agent_api import router as atelier_agent_router
from ..atelier.agent_loop_api import router as atelier_agent_loop_router
from ..atelier.project_package_api import router as atelier_project_package_router
from ..playground.api import router as playground_router
from ..platform.api import router as platform_router
from .paid_admission_composition import make_paid_admission_request_resolver
from ..platform.config import PlatformConfig
from ..platform.service import PlatformError, PlatformService


class OSSImageUploader:
    def __new__(cls, *args, **kwargs):
        from ...utils.oss_utils import OSSImageUploader as RealOSSImageUploader

        return RealOSSImageUploader(*args, **kwargs)

    @staticmethod
    def reset_instance():
        from ...utils.oss_utils import OSSImageUploader as RealOSSImageUploader

        return RealOSSImageUploader.reset_instance()


def sign_media_refs_in_response(*args, **kwargs):
    from ...utils.oss_utils import sign_media_refs_in_response as real_sign_media_refs_in_response

    return real_sign_media_refs_in_response(*args, **kwargs)


def get_pipeline(request: Request) -> Any:
    pipeline = request.app.state.pipeline
    check = getattr(pipeline, "assert_storage_available", None)
    if callable(check):
        check()
    return pipeline


router = APIRouter()
logger = logging.getLogger(__name__)

_ENVIRONMENT_HEADER = "x-lumenx-environment"
_ENVIRONMENT_HEADER_EXEMPT_PATHS = {"/health", "/auth/session", "/runtime/environment"}


def _canonical_uuid4(value: str) -> str:
    try:
        parsed = uuid.UUID(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid environment binding") from exc
    if parsed.version != 4 or str(parsed) != value:
        raise ValueError("Invalid environment binding")
    return value


def _environment_response(status_code: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse(
        {"code": code, "detail": detail},
        status_code=status_code,
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


def get_request_user(request: Request) -> Optional[dict]:
    user = getattr(request.state, "platform_user", None)
    if user is not None:
        return user
    platform = getattr(request.app.state, "platform_service", None)
    if platform is not None:
        authorization = request.headers.get("authorization", "")
        if authorization.lower().startswith("bearer "):
            try:
                return platform.authenticate(authorization[7:].strip())
            except Exception:
                return None
    return None


def require_platform_config_admin(request: Request) -> None:
    if getattr(request.app.state, "platform_service", None) is None:
        return  # Standalone configuration remains protected by AppAccess.
    actor = get_request_user(request)
    if actor is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    if actor.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Platform administrator required")


_LEGACY_IMAGE_BYOK_UNSUPPORTED_DETAIL = "此生图入口不支持个人凭证，请使用支持个人凭证的入口或手动切换算力来源。"
_MINIMAX_IMAGE_BYOK_REQUIRED_DETAIL = "MiniMax 生图需要有效的 MiniMax 个人凭证，请检查个人凭证配置或手动切换算力来源。"


def require_platform_billing_for_legacy_image() -> None:
    if (current_compute_billing() or {}).get("mode") == "byok":
        raise HTTPException(status_code=422, detail=_LEGACY_IMAGE_BYOK_UNSUPPORTED_DETAIL)


def require_legacy_image_billing(models: Optional[List[Optional[str]]] = None) -> None:
    """Allow BYOK legacy images only for bound MiniMax models; never fall back to platform keys."""
    billing = current_compute_billing() or {}
    if billing.get("mode") != "byok":
        return
    from .assets import is_minimax_image_model

    selected = list(models or [])
    if not selected or not all(is_minimax_image_model(model) for model in selected):
        raise HTTPException(status_code=422, detail=_LEGACY_IMAGE_BYOK_UNSUPPORTED_DETAIL)
    actor = billing.get("actor") or {}
    personal = current_provider_credential("minimax")
    if not (
        isinstance(personal, dict)
        and personal.get("provider") == "minimax"
        and actor.get("id")
        and personal.get("credential_ref")
        and isinstance(personal.get("secret"), str)
        and personal["secret"].strip()
    ):
        raise HTTPException(status_code=422, detail=_MINIMAX_IMAGE_BYOK_REQUIRED_DETAIL)


def _legacy_character_has_reference(pipeline: Any, view: Any, root_kind: str, asset_id: str) -> bool:
    from .assets import has_full_body_reference_input

    try:
        target, _ = pipeline._saved_asset_image_target(view, asset_id, "character", root_kind=root_kind)
    except ValueError:
        return False
    return bool(target is not None and has_full_body_reference_input(target))


def _legacy_asset_image_models(pipeline: Any, root_kind: str, root_id: str, request: Any) -> List[Optional[str]]:
    try:
        view = pipeline._read_asset_image_view(root_kind, root_id)
    except ValueError:
        view = (None, None, None)
    root = view[0]
    t2i_model = request.model_name or (root.model_settings.t2i_model if root is not None else None)
    i2i_model = root.model_settings.i2i_model if root is not None else None
    if request.asset_type != "character":
        return [t2i_model]
    generation_type = request.generation_type
    if generation_type == "reference_sheet":
        return [t2i_model]
    if generation_type == "full_body":
        if _legacy_character_has_reference(pipeline, view, root_kind, request.asset_id):
            return [i2i_model if root_kind == "project" and i2i_model else "wan2.6-image"]
        return [t2i_model]
    if generation_type in {"three_view", "headshot"}:
        return [i2i_model if root_kind == "project" and i2i_model else "dashscope"]
    if generation_type == "all":
        has_reference = _legacy_character_has_reference(pipeline, view, root_kind, request.asset_id)
        full_body_model = ((i2i_model if root_kind == "project" and i2i_model else "wan2.6-image")
                           if has_reference else t2i_model)
        derived_model = i2i_model if root_kind == "project" and i2i_model else "dashscope"
        return [full_body_model, derived_model]
    return [None]


def require_legacy_asset_generation_billing(
    pipeline: Any, root_kind: str, root_id: str, request: Any,
) -> None:
    if (current_compute_billing() or {}).get("mode") != "byok":
        return
    require_legacy_image_billing(_legacy_asset_image_models(pipeline, root_kind, root_id, request))


def require_legacy_batch_asset_billing(pipeline: Any, script_id: str) -> None:
    if (current_compute_billing() or {}).get("mode") != "byok":
        return
    try:
        view = pipeline._read_asset_image_view("project", script_id)
    except ValueError:
        view = (None, None, None)
    script = view[0]
    if script is None:
        require_legacy_image_billing([None])
        return
    models: List[Optional[str]] = [script.model_settings.t2i_model]
    if script.characters:
        models.append(script.model_settings.i2i_model)
    require_legacy_image_billing(models)


def require_legacy_storyboard_render_billing(pipeline: Any, script_id: str) -> None:
    if (current_compute_billing() or {}).get("mode") != "byok":
        return
    from ...utils.model_catalog import get_catalog_accessor

    try:
        view = pipeline._read_asset_image_view("project", script_id)
    except ValueError:
        view = (None, None, None)
    script = view[0]
    model = (get_catalog_accessor().resolve_to_flat(script.model_settings.i2i_model)
             if script is not None else None)
    require_legacy_image_billing([model])


def check_project_access(project_id: str, request: Request, pipeline: Any) -> Script:
    script = pipeline.get_script(project_id)
    if not script:
        raise HTTPException(status_code=404, detail="Project not found")
    user = get_request_user(request)
    platform = getattr(request.app.state, "platform_service", None)
    if platform is not None:
        if user and user.get("role") == "admin":
            return script
        user_id = user["id"] if user else None
        bound = platform.is_project_bound(user_id=user_id, product="studio", project_id=project_id) if (platform and user_id) else False
        if not user or (script.owner_user_id != user_id and not bound):
            raise HTTPException(status_code=404, detail="Project not found")
    return script


def check_series_access(series_id: str, request: Request, pipeline: Any) -> Series:
    series = pipeline.get_series(series_id)
    if not series:
        raise HTTPException(status_code=404, detail="Series not found")
    user = get_request_user(request)
    platform = getattr(request.app.state, "platform_service", None)
    if platform is not None:
        if user and user.get("role") == "admin":
            return series
        user_id = user["id"] if user else None
        bound = platform.is_project_bound(user_id=user_id, product="studio", project_id=series_id) if (platform and user_id) else False
        if not user or (series.owner_user_id != user_id and not bound):
            raise HTTPException(status_code=404, detail="Series not found")
    return series


def _storage_error_json(exc: StorageError) -> JSONResponse:
    conflict = isinstance(exc, StorageConflictError)
    return JSONResponse(
        {
            "code": "storage_conflict" if conflict else "storage_unavailable",
            "detail": "The saved version changed; reload and retry" if conflict else
            "Saving is unavailable; restart the application before continuing",
            "commit_uncertain": exc.commit_uncertain,
        },
        status_code=409 if conflict else 503,
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


def _current_storage_id_for_request(request: Request) -> str:
    pipeline = request.app.state.pipeline
    check = getattr(pipeline, "assert_storage_available", None)
    if callable(check):
        check()
    identity = getattr(pipeline, "storage_identity", None)
    from ...utils.storage_identity import validate_storage_identity

    return str(validate_storage_identity(identity)["storage_id"])


def _default_prompts() -> Dict[str, str]:
    from .llm import (
        DEFAULT_ENTITY_EXTRACTION_PROMPT,
        DEFAULT_R2V_POLISH_PROMPT,
        DEFAULT_STORYBOARD_EXTRACTION_PROMPT,
        DEFAULT_STORYBOARD_POLISH_PROMPT,
        DEFAULT_STYLE_ANALYSIS_PROMPT,
        DEFAULT_VIDEO_POLISH_PROMPT,
    )

    return {
        "storyboard_polish": DEFAULT_STORYBOARD_POLISH_PROMPT,
        "video_polish": DEFAULT_VIDEO_POLISH_PROMPT,
        "r2v_polish": DEFAULT_R2V_POLISH_PROMPT,
        "entity_extraction": DEFAULT_ENTITY_EXTRACTION_PROMPT,
        "style_analysis": DEFAULT_STYLE_ANALYSIS_PROMPT,
        "storyboard_extraction": DEFAULT_STORYBOARD_EXTRACTION_PROMPT,
    }



router.include_router(playground_router, prefix="/playground")
router.include_router(atelier_router, prefix="/atelier")
router.include_router(atelier_sequence_export_router, prefix="/atelier")
router.include_router(atelier_export_history_router, prefix="/atelier")
router.include_router(atelier_generation_router, prefix="/atelier")
router.include_router(atelier_agent_router, prefix="/atelier")
router.include_router(atelier_agent_loop_router, prefix="/atelier")
router.include_router(atelier_project_package_router, prefix="/atelier")


def _project_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _load_runtime_config(*, user_data_dir: Path | None, load_config: bool) -> RuntimeEnvironment:
    if not load_config:
        return RuntimeEnvironment(dict(os.environ))
    if user_data_dir is not None:
        return RuntimeEnvironment(load_user_config(user_data_dir=user_data_dir))
    initial = dict(os.environ)
    env_path = _project_root() / ".env"
    if env_path.exists():
        if env_path.is_symlink():
            raise StorageError("Configuration file cannot be a symlink")
        initial.update({key: value for key, value in dotenv_values(env_path).items() if value is not None})
    return RuntimeEnvironment(initial)


def _ensure_output_dirs(data_dir: Path) -> None:
    for rel in (
        "",
        "uploads",
        "video",
        "assets",
        "audio",
        "export",
        "storyboard",
        "playground/images",
        "playground/videos",
        "playground/uploads",
    ):
        (data_dir / rel).mkdir(parents=True, exist_ok=True)


def _mount_output_routes(target_app: FastAPI, data_dir: Path) -> None:
    output_prefixes = (
        "uploads",
        "assets",
        "video",
        "audio",
        "cache",
        "export",
        "storyboard",
        "video_inputs",
        "playground",
        "outputs",
    )
    mounts = [
        ("/files/outputs/videos", data_dir / "video", "files_outputs_videos", ()),
        ("/files/outputs/assets", data_dir / "assets", "files_outputs_assets", ()),
        ("/files/outputs", data_dir, "files_outputs", output_prefixes),
        ("/files/videos", data_dir / "video", "files_videos", ()),
        ("/files/assets", data_dir / "assets", "files_assets", ()),
        ("/files/playground", data_dir / "playground", "files_playground", ()),
        ("/files", data_dir, "files", output_prefixes),
    ]
    existing_paths = {getattr(route, "path", None) for route in target_app.router.routes}
    for path, directory, name, prefixes in mounts:
        if path not in existing_paths:
            target_app.mount(
                path,
                ManagedMediaStaticFiles(directory=str(directory), allowed_prefixes=prefixes),
                name=name,
            )


_CLASSIC_PROVIDER_MODELS = {"wan2.6-i2v", "wan2.6-i2v-flash", "wan2.7-i2v"}


class _InjectedProviderRuntimeSelector:
    def __init__(self, runtime):
        self._runtime = runtime

    def classic_compatibility(self):
        return ProviderRuntimeBuildResult(self._runtime)

    def for_admission(self, *, provider_model_id: str, gateway: str):
        runtime = self._runtime
        if runtime is None:
            return ProviderRuntimeBuildResult(None, "provider_recovery_runtime_missing")
        if runtime.scope.gateway != gateway:
            return ProviderRuntimeBuildResult(None, "unsupported_dashscope_gateway")
        if gateway == "dashscope" and provider_model_id not in _CLASSIC_PROVIDER_MODELS:
            return ProviderRuntimeBuildResult(None, "unsupported_provider_model")
        return ProviderRuntimeBuildResult(runtime)

    def for_scope(self, scope: ProviderScope):
        runtime = self._runtime
        if runtime is None:
            return ProviderRuntimeBuildResult(None, "provider_recovery_runtime_missing")
        if runtime.scope != scope:
            return ProviderRuntimeBuildResult(None, "unsupported_provider_scope")
        return ProviderRuntimeBuildResult(runtime)


class _ManagedProviderRuntimeSelector:
    def __init__(self, runtime_environment: RuntimeEnvironment, *, output_root: Path):
        self._runtime_environment = runtime_environment
        self._output_root = output_root
        self._classic = None
        self._admission: dict[tuple[str, str], object] = {}
        self._scoped: dict[tuple, object] = {}
        self._lock = threading.RLock()

    def classic_compatibility(self):
        with self._lock:
            if self._classic is None:
                self._classic = build_studio_provider_recovery_runtime(
                    self._runtime_environment,
                    output_root=self._output_root,
                )
            return self._classic

    def for_admission(self, *, provider_model_id: str, gateway: str):
        key = (provider_model_id, gateway)
        with self._lock:
            if key not in self._admission:
                self._admission[key] = build_provider_runtime_for_admission(
                    self._runtime_environment,
                    output_root=self._output_root,
                    provider_model_id=provider_model_id,
                    gateway=gateway,
                )
            return self._admission[key]

    def for_scope(self, scope: ProviderScope):
        with self._lock:
            classic = self.classic_compatibility()
            if classic.runtime is not None and classic.runtime.scope == scope:
                return classic
            key = tuple(sorted(scope.to_dict().items()))
            if key not in self._scoped:
                self._scoped[key] = build_provider_runtime_for_scope(
                    self._runtime_environment,
                    output_root=self._output_root,
                    scope=scope,
                )
            return self._scoped[key]


def _managed_provider_runtime_selector(target_app: FastAPI) -> _ManagedProviderRuntimeSelector:
    runtime_environment = target_app.state.runtime_environment
    output_root = target_app.state.data_dir
    return runtime_environment.client(
        "provider-runtime-selector",
        lambda snapshot: _ManagedProviderRuntimeSelector(
            RuntimeEnvironment(dict(snapshot)),
            output_root=output_root,
        ),
    )


def _current_runtime_for_scope(target_app: FastAPI, scope: ProviderScope):
    runtime = getattr(target_app.state, "provider_recovery_runtime", None)
    if runtime is not None and getattr(runtime, "scope", None) == scope:
        return runtime
    return None


def _provider_runtime_lock(target_app: FastAPI) -> threading.RLock:
    lock = getattr(target_app.state, "provider_recovery_runtime_lock", None)
    if lock is None:
        lock = threading.RLock()
        target_app.state.provider_recovery_runtime_lock = lock
    return lock


def _set_provider_recovery_runtime_state(target_app: FastAPI, *, owner: str, reason: str | None = None) -> None:
    target_app.state.provider_recovery_runtime_owner = owner
    target_app.state.provider_recovery_runtime_reason = reason


def _register_provider_recovery_runtime(target_app: FastAPI, *, allow_injected: bool) -> None:
    runtime_pipeline = target_app.state.pipeline
    if allow_injected and getattr(runtime_pipeline, "provider_recovery_runtime", None) is not None:
        selector = _InjectedProviderRuntimeSelector(runtime_pipeline.provider_recovery_runtime)
        target_app.state.provider_runtime_selector = selector
        runtime_pipeline.provider_runtime_selector = selector
        target_app.state.provider_recovery_runtime = runtime_pipeline.provider_recovery_runtime
        _set_provider_recovery_runtime_state(target_app, owner="injected")
        return

    selector = _managed_provider_runtime_selector(target_app)
    target_app.state.provider_runtime_selector = selector
    runtime_pipeline.provider_runtime_selector = selector
    result = selector.classic_compatibility()
    runtime_pipeline.provider_recovery_runtime = result.runtime
    target_app.state.provider_recovery_runtime = result.runtime
    _set_provider_recovery_runtime_state(
        target_app,
        owner="managed" if result.runtime is not None else "none",
        reason=result.reason,
    )


def _start_provider_recovery_dispatcher_if_ready(target_app: FastAPI) -> None:
    if not getattr(target_app.state, "provider_recovery_recover_orphan_tasks", False):
        return
    atelier_dispatcher = getattr(target_app.state, "atelier_generation_dispatcher", None)
    if atelier_dispatcher is not None:
        atelier_dispatcher.start()
        atelier_dispatcher.wake()
    playground_dispatcher = getattr(target_app.state, "playground_video_recovery_dispatcher", None)
    if playground_dispatcher is not None:
        playground_dispatcher.start()
        playground_dispatcher.wake()
    if hasattr(target_app.state, "provider_recovery_dispatcher"):
        wake = getattr(target_app.state.provider_recovery_dispatcher, "wake", None)
        if callable(wake):
            wake()
        return
    runtime_pipeline = target_app.state.pipeline
    if getattr(runtime_pipeline, "provider_recovery_runtime", None) is None and getattr(runtime_pipeline, "provider_runtime_selector", None) is None:
        return
    # Only explicitly registered recovery capabilities may run here. Startup
    # never infers credentials or converts legacy tasks into new submissions.
    from .provider_recovery_dispatcher import StudioProviderRecoveryDispatcher

    dispatcher = StudioProviderRecoveryDispatcher(runtime_pipeline)
    target_app.state.provider_recovery_dispatcher = dispatcher
    dispatcher.start()


def _refresh_managed_provider_recovery_runtime(target_app: FastAPI) -> None:
    with _provider_runtime_lock(target_app):
        if getattr(target_app.state, "provider_recovery_runtime_owner", None) == "injected":
            return
        _register_provider_recovery_runtime(target_app, allow_injected=False)
        if getattr(target_app.state.pipeline, "provider_recovery_runtime", None) is None:
            dispatcher = getattr(target_app.state, "provider_recovery_dispatcher", None)
            wake = getattr(dispatcher, "wake", None)
            if callable(wake):
                wake()
            atelier_dispatcher = getattr(target_app.state, "atelier_generation_dispatcher", None)
            if atelier_dispatcher is not None:
                atelier_dispatcher.wake()
            return
        _start_provider_recovery_dispatcher_if_ready(target_app)



def _safe_planner_credential_ref(env: Dict[str, str], provider_id: str) -> str | None:
    provider_prefix = provider_id.upper().replace("-", "_")
    for key in (
        "LLM_CREDENTIAL_REF",
        "LLM_CREDENTIAL_ALIAS",
        f"{provider_prefix}_CREDENTIAL_REF",
        f"{provider_prefix}_CREDENTIAL_ALIAS",
    ):
        value = env.get(key)
        if isinstance(value, str) and value.strip():
            candidate = value.strip()
            lowered = candidate.lower()
            if any(marker in lowered for marker in ("authorization", "bearer ", "api_key", "apikey", "secret", "token=", "sk-", "http://", "https://")):
                return None
            return candidate[:128]
    return None


def _planner_endpoint_identity(provider_id: str, env: Dict[str, str]) -> tuple[str, str]:
    from ...utils.endpoints import get_provider_base_url

    if provider_id == "openai":
        endpoint = (env.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    else:
        endpoint = f"{get_provider_base_url('DASHSCOPE', env=env)}/compatible-mode/v1"
    endpoint_hash = hashlib.sha256(endpoint.encode("utf-8")).hexdigest()
    return endpoint_hash, f"{provider_id}-compatible-{endpoint_hash[:12]}"


def _planner_config_identity_for_runtime(
    *,
    provider_id: str,
    model_id: str,
    env: Dict[str, str],
    storage_identity: str,
) -> Any:
    from ..atelier.models import AtelierAgentPlannerConfigIdentity

    endpoint_hash, provider_scope = _planner_endpoint_identity(provider_id, env)
    return AtelierAgentPlannerConfigIdentity(
        provider_scope=provider_scope,
        runtime_config_id=f"llm-endpoint-{endpoint_hash[:24]}",
        model_config_version=model_id,
        credential_ref=_safe_planner_credential_ref(env, provider_id),
        storage_identity=storage_identity,
    )


def _configure_runtime(
    target_app: FastAPI,
    *,
    data_dir: str | os.PathLike[str] = "output",
    user_data_dir: str | os.PathLike[str] | None = None,
    load_config: bool = True,
    setup_logs: bool = False,
    pipeline_instance: Any | None = None,
    recover_orphan_tasks: bool = True,
    warmup_demucs: bool = False,
    access_state: AppAccessState | None = None,
    access_mode: str | None = None,
    access_token: str | None = None,
    access_allowed_origins: str | list[str] | tuple[str, ...] | None = None,
    access_session_ttl_seconds: int | None = None,
    access_max_sessions: int | None = None,
    access_cookie_secure: bool | None = None,
    runtime_values: dict[str, str] | None = None,
) -> FastAPI:
    output_dir = Path(data_dir).expanduser().resolve()
    user_root = Path(user_data_dir).expanduser().resolve() if user_data_dir is not None else None
    if setup_logs:
        log_root = (user_root or output_dir.parent) / "logs"
        log_root.mkdir(parents=True, exist_ok=True)
        log_id, handler = create_app_file_handler(log_root / "app.log")
        # Level configuration stays process-wide, matching the existing runtime.
        # Handler lifetime belongs to this application; records are context-filtered.
        if logging.getLogger().getEffectiveLevel() > logging.INFO:
            logging.getLogger().setLevel(logging.INFO)
        logging.getLogger().addHandler(handler)
        target_app.state.app_log_id = log_id
        target_app.state.owned_log_handlers = [handler]
    with app_log_context(getattr(target_app.state, "app_log_id", None)):
        configured_values = (dict(runtime_values) if runtime_values is not None else
                             dict(_load_runtime_config(user_data_dir=user_root, load_config=load_config).snapshot()))
        # CLI credentials are execution authority, never a portable project setting.
        # Include the storage root and login realm so two apps cannot share a profile.
        profile_scope = json.dumps([
            str(output_dir), configured_values.get("MULERUN_SITE", "sg"),
            configured_values.get("MULERUN_API_BASE_URL") or configured_values.get("MULERUN_BASE_URL", ""),
        ]).encode("utf-8")
        profile_id = hashlib.sha256(profile_scope).hexdigest()[:24]
        configured_values["LUMENX_MULERUN_HOME"] = str((user_root or output_dir) / ".runtime" / "mulerun" / profile_id)
        runtime_environment = RuntimeEnvironment(configured_values)
        target_app.state.runtime_environment = runtime_environment
        from ...utils.mulerun_profile import MuleRunLoginSession
        target_app.state.mulerun_login_session = MuleRunLoginSession(
            profile_home=configured_values["LUMENX_MULERUN_HOME"], env=runtime_environment.snapshot(),
        )
        if access_state is not None:
            configure_app_access(
                access_state,
                mode=access_mode if access_mode is not None else runtime_environment.snapshot().get("LUMENX_ACCESS_MODE"),
                token=access_token if access_token is not None else runtime_environment.snapshot().get("LUMENX_ACCESS_TOKEN"),
                allowed_origins=access_allowed_origins if access_allowed_origins is not None else runtime_environment.snapshot().get("LUMENX_ACCESS_ALLOWED_ORIGINS"),
                session_ttl_seconds=access_session_ttl_seconds,
                max_sessions=access_max_sessions,
                cookie_secure=access_cookie_secure,
                access_code_store_path=(user_root or output_dir.parent) / ".runtime" / "access_code_redemptions.sqlite3",
            )
        _ensure_output_dirs(output_dir)
        from .pipeline import ComicGenPipeline

        runtime_pipeline = pipeline_instance or ComicGenPipeline(
            data_dir=output_dir,
            recover_orphan_tasks=recover_orphan_tasks,
            warmup_demucs=warmup_demucs,
            repair_series_bindings=recover_orphan_tasks,
            runtime_environment=runtime_environment,
        )
        # Register ownership before any later import or initialization can fail.
        target_app.state.pipeline = runtime_pipeline
        runtime_pipeline.runtime_environment = runtime_environment
        platform = getattr(target_app.state, "platform_service", None)
        if platform is not None:
            runtime_pipeline._resolve_personal_image_credential = (
                lambda user_id, credential_id: platform.resolve_credential({"id": user_id}, credential_id)
            )
        from ..playground.provider_video_execution import PlaygroundProviderVideoExecutionService
        from ..playground.recovery_dispatcher import PlaygroundVideoRecoveryDispatcher
        from ..playground.service import PlaygroundService
        from ..playground.storage import PlaygroundStorage
        from ...models.provider_binding import ProviderCredentialStore
        from ...models.provider_recovery import ProviderRecoveryError

        target_app.state.data_dir = output_dir
        target_app.state.user_data_dir = user_root
        target_app.state.provider_recovery_recover_orphan_tasks = bool(recover_orphan_tasks)
        target_app.state.provider_recovery_runtime_lock = threading.RLock()
        with _provider_runtime_lock(target_app):
            _register_provider_recovery_runtime(target_app, allow_injected=pipeline_instance is not None)
        target_app.state.playground_storage = PlaygroundStorage(
            output_dir,
            writer_lock=getattr(runtime_pipeline, "_writer_lock", None),
            runtime_check=getattr(runtime_pipeline, "assert_storage_available", None),
        )
        target_app.state.provider_credential_store = ProviderCredentialStore(
            output_dir,
            writer_lock=target_app.state.playground_storage._writer_lock,
            runtime_lock=target_app.state.playground_storage._lock,
        )

        def provider_runtime_for_scope(scope):
            current = _current_runtime_for_scope(target_app, scope)
            if current is not None:
                return current
            selector = getattr(target_app.state, "provider_runtime_selector", None)
            if selector is None:
                raise ProviderRecoveryError("provider_recovery_runtime_missing")
            result = selector.for_scope(scope)
            if result.runtime is None:
                raise ProviderRecoveryError(result.reason or "provider_recovery_runtime_missing")
            return result.runtime

        target_app.state.playground_video_execution = PlaygroundProviderVideoExecutionService(
            target_app.state.playground_storage,
            runtime_provider=provider_runtime_for_scope,
            credential_store=target_app.state.provider_credential_store,
        )
        target_app.state.playground_service = PlaygroundService(
            target_app.state.playground_storage,
            data_dir=output_dir,
            library_writer=runtime_pipeline.create_library_asset,
            runtime_environment=runtime_environment,
            video_scope_runtime_provider=provider_runtime_for_scope,
            provider_credential_store=target_app.state.provider_credential_store,
            video_execution_service=target_app.state.playground_video_execution,
        )
        target_app.state.playground_video_recovery_dispatcher = PlaygroundVideoRecoveryDispatcher(
            target_app.state.playground_storage,
            target_app.state.playground_video_execution,
        )
        from ..atelier.agent_service import AtelierAgentReadOnlyService
        from ..atelier.service import AtelierService
        from ..atelier.storage import AtelierStorage

        target_app.state.atelier_storage = AtelierStorage(
            output_dir,
            # Playground already borrowed the real pipeline lease or acquired
            # the sole fallback lease for a non-writing injected pipeline.
            writer_lock=target_app.state.playground_storage._writer_lock,
            lock=getattr(runtime_pipeline, "_save_lock", None),
            runtime_check=getattr(runtime_pipeline, "assert_storage_available", None),
            mark_storage_failed=getattr(runtime_pipeline, "mark_storage_failed", None),
        )
        target_app.state.atelier_service = AtelierService(
            target_app.state.atelier_storage,
            source_project_exists=lambda project_id: any(
                project.id == project_id for project in runtime_pipeline.read_committed_projects()
            ),
        )
        target_app.state.atelier_agent_service = AtelierAgentReadOnlyService(target_app.state.atelier_storage)
        from ..atelier.sequence_export_dispatcher import SequenceExportDispatcher
        from ..atelier.sequence_export_service import SequenceExportService
        from ..atelier.export_history import ExportHistoryService

        target_app.state.atelier_sequence_export_service = SequenceExportService(
            target_app.state.atelier_storage
        )
        target_app.state.atelier_export_history_service = ExportHistoryService(
            target_app.state.atelier_storage,
            external_reference_guard=_build_export_history_external_guard(target_app),
        )
        target_app.state.atelier_sequence_export_dispatcher = SequenceExportDispatcher(
            target_app.state.atelier_sequence_export_service
        )
        from ..atelier.generation_admission import AtelierGenerationAdmissionService
        from ..atelier.candidate_judgment import AtelierCandidateJudgmentService
        from ..atelier.generation_execution import AtelierGenerationExecutionService
        from ..atelier.generation_execution_router import AtelierGenerationExecutionRouter
        from ..atelier.generation_dispatcher import AtelierGenerationDispatcher
        from ..atelier.generation_selection import AtelierGenerationSelectionService
        from ..atelier.generation_commands import image_contract_options
        from ..atelier.media_generation_admission import AtelierMediaGenerationAdmissionService
        from ..atelier.media_generation_execution import AtelierMediaGenerationExecutionService
        from ...models.provider_binding import MuleRunCliRouteIdentity
        from ...models.provider_media_intents import prepared_tts_from_sync_record
        from ...models.provider_media_runtime import bind_media_runtime_authority, resolve_media_runtime_authority, mulerun_routes_from_snapshot
        from ...models.provider_tasks import ProviderScope
        from ...utils.storage_identity import initialize_storage_identity

        atelier_store = target_app.state.atelier_storage
        generation_credentials = target_app.state.provider_credential_store
        atelier_storage_identity = str(initialize_storage_identity(output_dir, writer_lock=atelier_store._writer_lock)["storage_id"])
        _configure_platform_artifact_resolver(target_app, runtime_pipeline, atelier_store, atelier_storage_identity)

        generation_runtime_for_scope = provider_runtime_for_scope

        def bind_generation_credential(*, provider_model_id: str, gateway: str):
            selector = getattr(target_app.state, "provider_runtime_selector", None)
            if selector is None:
                current = getattr(target_app.state, "provider_recovery_runtime", None)
                selector = _InjectedProviderRuntimeSelector(current)
            result = selector.for_admission(provider_model_id=provider_model_id, gateway=gateway)
            runtime = result.runtime
            if runtime is None:
                raise ProviderRecoveryError(result.reason or "provider_recovery_runtime_missing")
            try:
                return generation_credentials.bind(runtime.scope, runtime.resolve_secret())
            except StorageError as exc:
                atelier_store._record_storage_failure(exc)
                raise

        def mulerun_routes() -> MuleRunCliRouteIdentity:
            return mulerun_routes_from_snapshot(runtime_environment.snapshot())

        def mulerun_profile_home():
            value = runtime_environment.snapshot().get("LUMENX_MULERUN_HOME")
            return value or None

        def bind_media_generation_authority(*, media_kind: str, provider_model_id: str, preview):
            if media_kind == "image":
                contract = image_contract_options(preview.intent)
                if contract:
                    return bind_media_runtime_authority(
                        runtime_environment, generation_credentials,
                        image_intent=preview.intent, image_contract_version=contract["image_contract_version"],
                    )
                return bind_media_runtime_authority(
                    runtime_environment,
                    generation_credentials,
                    image_intent=preview.intent,
                    mulerun_routes=mulerun_routes(),
                    mulerun_profile_home=mulerun_profile_home(),
                )
            if media_kind == "audio":
                return bind_media_runtime_authority(
                    runtime_environment,
                    generation_credentials,
                    prepared_tts=preview.prepared,
                )
            raise ValueError("atelier_media_generation_kind_invalid")

        def resolve_media_generation_authority(record):
            media_kind = record.media_kind
            prepared_tts = prepared_tts_from_sync_record(record) if media_kind == "audio" else None
            return resolve_media_runtime_authority(
                runtime_environment,
                generation_credentials,
                media_kind=media_kind,
                provider_model_id=record.provider_model_id,
                scope=ProviderScope.from_dict(record.scope),
                credential_ref=record.credential_ref,
                **({"image_contract_version": record.intent["intent_contract_version"]}
                   if media_kind == "image" and "intent_contract_version" in record.intent else {}),
                prepared_tts=prepared_tts,
                mulerun_profile_home=mulerun_profile_home(),
            )

        h3_runtime = getattr(target_app.state, "atelier_h3_runtime", None)
        target_app.state.atelier_generation_admission = AtelierGenerationAdmissionService(
            atelier_store, credential_provider=bind_generation_credential, h3_runtime=h3_runtime,
        )
        target_app.state.atelier_media_generation_admission = AtelierMediaGenerationAdmissionService(
            atelier_store,
            authority_provider=bind_media_generation_authority,
            server_storage_identity=atelier_storage_identity,
        )
        target_app.state.atelier_video_generation_execution = AtelierGenerationExecutionService(
            atelier_store, runtime_provider=generation_runtime_for_scope, credential_store=generation_credentials,
            h3_runtime=h3_runtime,
        )
        target_app.state.atelier_media_generation_execution = AtelierMediaGenerationExecutionService(
            atelier_store, authority_resolver=resolve_media_generation_authority,
        )
        target_app.state.atelier_generation_execution = AtelierGenerationExecutionRouter(
            atelier_store,
            target_app.state.atelier_video_generation_execution,
            target_app.state.atelier_media_generation_execution,
        )
        target_app.state.atelier_generation_dispatcher = AtelierGenerationDispatcher(
            atelier_store, target_app.state.atelier_generation_execution,
        )
        from ..atelier.generation_draft import AtelierGenerationDraftService
        from ..atelier.candidate_branch import AtelierCandidateBranchService

        target_app.state.atelier_generation_selection = AtelierGenerationSelectionService(atelier_store)
        target_app.state.atelier_candidate_judgment = AtelierCandidateJudgmentService(atelier_store)
        target_app.state.atelier_candidate_branch = AtelierCandidateBranchService(atelier_store)
        target_app.state.atelier_generation_draft = AtelierGenerationDraftService(atelier_store)
        from ..atelier.agent_executor import AtelierAgentExecutor

        target_app.state.atelier_agent_executor = AtelierAgentExecutor(
            atelier_store,
            credential_provider=bind_generation_credential,
            generation_scheduler=lambda project_id, attempt_id: target_app.state.atelier_generation_dispatcher.schedule(
                project_id, attempt_id,
            ),
        )
        from ..atelier.agent_loop import AtelierAgentLoopService
        from ..atelier.agent_loop_model_planner import ModelBackedLoopPlanner, ModelPlannerConfig
        from ..atelier.agent_loop_planner import plan_deterministic_loop
        from .llm_adapter import LLMAdapter

        def model_planner_config() -> ModelPlannerConfig:
            env = runtime_environment.snapshot()
            adapter = LLMAdapter(env=env)
            provider_id = adapter.provider
            model_id = adapter._get_default_model()

            def bounded_model_chat(messages, *, model, max_completion_tokens, timeout, response_format):
                return adapter.chat_result(
                    messages,
                    model=model,
                    max_completion_tokens=max_completion_tokens,
                    timeout=timeout,
                    response_format=response_format,
                )

            return ModelPlannerConfig(
                provider_id=provider_id,
                model_id=model_id,
                config_identity=_planner_config_identity_for_runtime(
                    provider_id=provider_id,
                    model_id=model_id,
                    env=dict(env),
                    storage_identity=atelier_storage_identity,
                ),
                max_completion_tokens=1024,
                timeout_seconds=60.0,
                bounded_chat=bounded_model_chat,
            )

        def bounded_model_chat(messages, *, model, max_completion_tokens, timeout, response_format):
            raise RuntimeError("model planner config did not bind a bounded chat executor")
        from ..atelier.project_package_service import AtelierProjectPackageService

        target_app.state.atelier_project_package_service = AtelierProjectPackageService(
            atelier_store,
            storage_id=atelier_storage_identity,
        )
        target_app.state.atelier_agent_loop_service = AtelierAgentLoopService(
            atelier_store,
            planner=plan_deterministic_loop,
            model_planner=ModelBackedLoopPlanner(
                config_provider=model_planner_config,
                bounded_chat=bounded_model_chat,
            ),
            id_factory=lambda: uuid.uuid4().hex,
            server_storage_identity=atelier_storage_identity,
            credential_provider=bind_generation_credential,
            generation_scheduler=lambda project_id, attempt_id: target_app.state.atelier_generation_dispatcher.schedule(
                project_id, attempt_id,
            ),
        )
        _mount_output_routes(target_app, output_dir)
        logger.info(
            "STARTUP: OSS_ENDPOINT=%s, OSS_BUCKET_NAME=%s, OSS_BASE_PATH=%s",
            runtime_environment.snapshot().get("OSS_ENDPOINT"),
            runtime_environment.snapshot().get("OSS_BUCKET_NAME"),
            runtime_environment.snapshot().get("OSS_BASE_PATH"),
        )
        _start_provider_recovery_dispatcher_if_ready(target_app)
    return target_app


def _cleanup_runtime(target_app: FastAPI) -> None:
    for name in ("h3_staging_queue", "h3_queue"):
        queue = getattr(target_app.state, name, None)
        if queue is not None:
            queue.stop.set()
            if queue.thread is not None:
                queue.thread.join()
    dispatcher = getattr(target_app.state, "provider_recovery_dispatcher", None)
    if dispatcher is not None:
        dispatcher.request_stop()
    generation_dispatcher = getattr(target_app.state, "atelier_generation_dispatcher", None)
    if generation_dispatcher is not None:
        generation_dispatcher.request_stop()
    playground_video_dispatcher = getattr(target_app.state, "playground_video_recovery_dispatcher", None)
    if playground_video_dispatcher is not None:
        playground_video_dispatcher.request_stop()
    export_dispatcher = getattr(target_app.state, "atelier_sequence_export_dispatcher", None)
    if export_dispatcher is not None:
        try:
            export_dispatcher.request_stop()
        except Exception:
            with app_log_context(getattr(target_app.state, "app_log_id", None)):
                logger.warning("Failed to stop Atelier export dispatcher")
    if playground_video_dispatcher is not None and not playground_video_dispatcher.join(timeout=5.0):
        with app_log_context(getattr(target_app.state, "app_log_id", None)):
            logger.warning("Waiting for Playground video dispatcher to stop before storage close")
        if not playground_video_dispatcher.join(timeout=None):
            raise StorageConflictError("Playground video dispatcher did not stop before storage close")
    atelier_storage = getattr(target_app.state, "atelier_storage", None)
    if atelier_storage is not None:
        # Seal stale product references before releasing the shared owner lease.
        atelier_storage.close()
    runtime_pipeline = getattr(target_app.state, "pipeline", None)
    close = getattr(runtime_pipeline, "close", None)
    if callable(close):
        close()
    if dispatcher is not None:
        # Provider HTTP can outlive the bounded join. The closed pipeline rejects
        # its late result before the storage lease can be reused by another app.
        dispatcher.join(timeout=5.0)
    if export_dispatcher is not None:
        export_dispatcher.join(timeout=5.0)
    if generation_dispatcher is not None:
        generation_dispatcher.join(timeout=5.0)
    login_session = getattr(target_app.state, "mulerun_login_session", None)
    if login_session is not None:
        try:
            login_session.close()
        except Exception:
            with app_log_context(getattr(target_app.state, "app_log_id", None)):
                logger.warning("Failed to stop owned MuleRun login process")
    storage = getattr(target_app.state, "playground_storage", None)
    if storage is not None:
        storage.close()
    access_state = getattr(target_app.state, "app_access", None)
    if access_state is not None:
        access_state.sessions.clear()
    for handler in getattr(target_app.state, "owned_log_handlers", []):
        logging.getLogger().removeHandler(handler)
        handler.close()
    for name in (
        "pipeline",
        "h3_queue",
        "h3_staging_queue",
        "h3_staging_readonly",
        "offline_h3",
        "playground_storage",
        "playground_service",
        "playground_video_execution",
        "playground_video_recovery_dispatcher",
        "provider_credential_store",
        "atelier_storage",
        "atelier_service",
        "atelier_agent_service",
        "atelier_agent_executor",
        "atelier_agent_loop_service",
        "atelier_project_package_service",
        "atelier_sequence_export_service",
        "atelier_export_history_service",
        "atelier_sequence_export_dispatcher",
        "atelier_generation_admission",
        "atelier_media_generation_admission",
        "atelier_video_generation_execution",
        "atelier_media_generation_execution",
        "atelier_generation_execution",
        "atelier_generation_dispatcher",
        "atelier_generation_selection",
        "atelier_candidate_branch",
        "platform_artifact_resolver",
        "provider_recovery_runtime",
        "runtime_environment",
        "mulerun_login_session",
        "provider_recovery_dispatcher",
        "provider_recovery_runtime_owner",
        "provider_recovery_runtime_reason",
        "provider_recovery_recover_orphan_tasks",
        "provider_recovery_runtime_lock",
        "data_dir",
        "user_data_dir",
        "owned_log_handlers",
        "app_log_id",
    ):
        if hasattr(target_app.state, name):
            delattr(target_app.state, name)


def _build_export_history_external_guard(target_app: FastAPI):
    @contextmanager
    def guard(_project, export):
        pipeline = getattr(target_app.state, "pipeline", None)
        playground_storage = getattr(target_app.state, "playground_storage", None)
        save_lock = getattr(pipeline, "_save_lock", None)
        playground_lock = getattr(playground_storage, "_lock", None)
        if pipeline is None or save_lock is None or playground_storage is None or playground_lock is None:
            raise ExportReferenceCheckUnavailable("External reference checker is unavailable")
        target_ref = export.video_url
        with save_lock:
            with playground_lock:
                try:
                    if hasattr(pipeline, "assert_storage_available"):
                        pipeline.assert_storage_available()
                    if hasattr(playground_storage, "_require_writable"):
                        playground_storage._require_writable()
                    elif hasattr(playground_storage, "require_writable"):
                        playground_storage.require_writable()
                    elif hasattr(playground_storage, "_require_runtime"):
                        playground_storage._require_runtime()
                    has_reference = _export_ref_in_studio_payloads(pipeline, target_ref) or _export_ref_in_playground_payloads(playground_storage, target_ref)
                except Exception as exc:
                    raise ExportReferenceCheckUnavailable("External reference checker is unavailable") from exc
                yield not has_reference

    return guard


def _configure_platform_artifact_resolver(target_app: FastAPI, runtime_pipeline: Any, atelier_storage: Any, storage_id: str) -> None:
    """Inject product-owned artifact resolvers once both stores are live."""

    platform = getattr(target_app.state, "platform_service", None)
    if platform is None:
        return
    from ...core.artifact_resolver import ArtifactProduct, ProductArtifactResolver
    from ...utils.media_versions import managed_media_file_exists, verify_managed_media_file
    from ..atelier.artifact_resolver import AtelierArtifactResolver
    from .artifact_resolver import StudioArtifactResolver

    max_bytes = 200 * 1024 * 1024

    def owns(actor_id: str, product: ArtifactProduct, project_id: str) -> bool:
        return platform.is_project_bound(
            user_id=actor_id,
            product=product.value,
            project_id=project_id,
            storage_id=storage_id,
        )

    def atelier_media_verifier(relative_path: str, expected_sha256: str, expected_size: int) -> None:
        scope = atelier_storage._media_write_scope()
        verify_managed_media_file(
            relative_path,
            output_root=scope.data_dir,
            writer_lock=scope.writer_lock,
            storage_guard=scope.storage_guard,
            expected_sha256=expected_sha256,
            expected_size=expected_size,
            max_bytes=max_bytes,
            media_kind="video",
        )

    def read_studio_project(project_id: str):
        try:
            return runtime_pipeline.read_committed_script(project_id)
        except Exception:
            return None

    def studio_media_probe(media_ref: str) -> tuple[str, int]:
        guard = getattr(runtime_pipeline, "_provider_media_storage_guard", None)
        writer_lock = getattr(runtime_pipeline, "_writer_lock", None)
        output_root = getattr(runtime_pipeline, "data_dir", None)
        output_path = getattr(runtime_pipeline, "_output_ref_path", None)
        if guard is None or writer_lock is None or output_root is None or output_path is None:
            raise ValueError("Studio managed media verifier is unavailable")
        with guard():
            if not managed_media_file_exists(
                media_ref,
                output_root=output_root,
                writer_lock=writer_lock,
                storage_guard=guard,
                media_kind="video",
            ):
                raise ValueError("Studio managed media is missing")
            path = Path(output_path(media_ref))
            digest = hashlib.sha256()
            size = 0
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    size += len(chunk)
                    if size > max_bytes:
                        raise ValueError("Studio managed media exceeds max size")
                    digest.update(chunk)
            sha256 = digest.hexdigest()
            verify_managed_media_file(
                media_ref,
                output_root=output_root,
                writer_lock=writer_lock,
                storage_guard=guard,
                expected_sha256=sha256,
                expected_size=size,
                max_bytes=max_bytes,
                media_kind="video",
            )
            return sha256, size

    resolver = ProductArtifactResolver(
        studio=StudioArtifactResolver(
            read_studio_project,
            ownership_check=lambda actor_id, project_id: owns(actor_id, ArtifactProduct.STUDIO, project_id),
            media_probe=studio_media_probe,
        ),
        atelier=AtelierArtifactResolver(
            atelier_storage,
            ownership_check=lambda actor_id, project_id: owns(actor_id, ArtifactProduct.ATELIER, project_id),
            media_verifier=atelier_media_verifier,
        ),
    )
    platform.set_artifact_resolver(resolver)
    target_app.state.platform_artifact_resolver = resolver


def _export_ref_in_studio_payloads(pipeline: Any, target_ref: str) -> bool:
    output_root = getattr(pipeline, "data_dir", None) or getattr(pipeline, "output_dir", None) or "output"
    projects = [item.model_dump(mode="json") for item in pipeline.read_committed_projects()]
    series = [item.model_dump(mode="json") for item in pipeline.read_committed_series()]
    library = pipeline.list_library_assets().model_dump(mode="json")
    return (
        payload_contains_managed_ref(projects, target_ref, output_root)
        or payload_contains_managed_ref(series, target_ref, output_root)
        or payload_contains_managed_ref(library, target_ref, output_root)
    )


def _export_ref_in_playground_payloads(playground_storage: Any, target_ref: str) -> bool:
    output_root = getattr(playground_storage, "data_dir", None) or "output"
    history = [item.model_dump(mode="json") for item in getattr(playground_storage, "_history", [])]
    templates = [item.model_dump(mode="json") for item in getattr(playground_storage, "_templates", [])]
    return payload_contains_managed_ref(history, target_ref, output_root) or payload_contains_managed_ref(templates, target_ref, output_root)


@dataclass(frozen=True)
class OfflineH3Adapters:
    environment: dict[str, str]
    platform: PlatformService
    readonly: Callable
    provider: Callable
    comfy: Callable


def _lifespan_factory(
    *,
    data_dir: str | os.PathLike[str],
    user_data_dir: str | os.PathLike[str] | None,
    load_config: bool,
    setup_logs: bool,
    pipeline_instance: Any | None,
    recover_orphan_tasks: bool,
    warmup_demucs: bool,
    access_state: AppAccessState | None,
    access_mode: str | None,
    access_token: str | None,
    access_allowed_origins: str | list[str] | tuple[str, ...] | None,
    access_session_ttl_seconds: int | None,
    access_max_sessions: int | None,
    access_cookie_secure: bool | None,
    offline_h3: OfflineH3Adapters | None,
):
    @asynccontextmanager
    async def lifespan(target_app: FastAPI):
        try:
            _configure_runtime(
                target_app,
                data_dir=data_dir,
                user_data_dir=user_data_dir,
                load_config=load_config,
                setup_logs=setup_logs,
                pipeline_instance=pipeline_instance,
                recover_orphan_tasks=recover_orphan_tasks,
                warmup_demucs=warmup_demucs,
                access_state=access_state,
                access_mode=access_mode,
                access_token=access_token,
                access_allowed_origins=access_allowed_origins,
                access_session_ttl_seconds=access_session_ttl_seconds,
                access_max_sessions=access_max_sessions,
                access_cookie_secure=access_cookie_secure,
                runtime_values=offline_h3.environment if offline_h3 is not None else None,
            )
            if offline_h3 is not None:
                _configure_offline_h3(target_app, target_app.state.pipeline, offline_h3)
            elif isinstance(getattr(target_app.state.pipeline, "data_dir", None), (str, os.PathLike)):
                _configure_h3_queue(target_app, target_app.state.pipeline)
            with app_log_context(getattr(target_app.state, "app_log_id", None)):
                yield
        finally:
            with app_log_context(getattr(target_app.state, "app_log_id", None)):
                _cleanup_runtime(target_app)

    return lifespan


def create_app(
    *,
    data_dir: str | os.PathLike[str] = "output",
    user_data_dir: str | os.PathLike[str] | None = None,
    load_config: bool = True,
    setup_logs: bool = False,
    pipeline_instance: Any | None = None,
    recover_orphan_tasks: bool = False,
    warmup_demucs: bool = False,
    access_mode: str | None = None,
    access_token: str | None = None,
    access_allowed_origins: str | list[str] | tuple[str, ...] | None = None,
    access_session_ttl_seconds: int | None = None,
    access_max_sessions: int | None = None,
    access_cookie_secure: bool | None = None,
    paid_admission_callbacks_factory: Callable[..., dict[str, Any]] | None = None,
    offline_h3: OfflineH3Adapters | None = None,
    atelier_h3_runtime=None,
) -> FastAPI:
    if offline_h3 is not None and (load_config or recover_orphan_tasks or warmup_demucs or
                                   not Path(data_dir).is_absolute() or pipeline_instance is None):
        raise ValueError("Offline H3 requires an explicit isolated pipeline and data directory")
    access_state = AppAccessState()
    target_app = FastAPI(
        title="AI Comic Gen API",
        lifespan=_lifespan_factory(
            data_dir=data_dir,
            user_data_dir=user_data_dir,
            load_config=load_config,
            setup_logs=setup_logs,
            pipeline_instance=pipeline_instance,
            recover_orphan_tasks=recover_orphan_tasks,
            warmup_demucs=warmup_demucs,
            access_state=access_state,
            access_mode=access_mode,
            access_token=access_token,
            access_allowed_origins=access_allowed_origins,
            access_session_ttl_seconds=access_session_ttl_seconds,
            access_max_sessions=access_max_sessions,
            access_cookie_secure=access_cookie_secure,
            offline_h3=offline_h3,
        ),
    )
    target_app.state.atelier_h3_runtime = atelier_h3_runtime
    target_app.state.app_access = access_state
    target_app.include_router(router)
    if offline_h3 is not None:
        target_app.state.platform_service = offline_h3.platform
    elif PlatformConfig.from_env().enabled:
        target_app.include_router(platform_router, prefix="/api/platform")
        target_app.state.platform_service = PlatformService(PlatformConfig.from_env())
        if paid_admission_callbacks_factory is not None:
            target_app.state.paid_admission_request_resolver = make_paid_admission_request_resolver(
                platform_enabled=True,
                callbacks_factory=paid_admission_callbacks_factory,
            )

    @target_app.middleware("http")
    async def bind_platform_identity(request: Request, call_next):
        platform = getattr(request.app.state, "platform_service", None)
        actor = None
        if platform is not None:
            authorization = request.headers.get("authorization", "")
            if authorization.lower().startswith("bearer "):
                try:
                    actor = platform.authenticate(authorization[7:].strip())
                except Exception:
                    actor = None
        request.state.platform_user = actor
        product = request.headers.get("x-lumenx-product", "core")
        billing_mode = request.headers.get("x-lumenx-billing-mode", "platform_credits")
        credential_ref = request.headers.get("x-lumenx-credential-ref")
        credential_refs_header = request.headers.get("x-lumenx-credential-refs")
        if request.url.path.startswith("/config/") or request.url.path in {"/debug/config", "/diagnose/log_tail"}:
            # Global configuration is authorized by role, not a generation preference.
            billing_mode, credential_ref, credential_refs_header = "platform_credits", None, None
        if billing_mode not in {"platform_credits", "byok"}:
            return JSONResponse({"detail": "invalid billing mode"}, status_code=400)
        credential_refs: list[str] = []
        for candidate in [*(credential_refs_header or "").split(","), credential_ref or ""]:
            ref = candidate.strip()
            if ref and ref not in credential_refs:
                credential_refs.append(ref)
        if len(credential_refs) > 50:
            return JSONResponse({"detail": "too many credential refs"}, status_code=400)
        if billing_mode == "byok" and (actor is None or platform is None or not credential_refs):
            return JSONResponse({"detail": "BYOK credential is required"}, status_code=400)
        if billing_mode == "platform_credits" and (credential_ref or credential_refs_header):
            return JSONResponse({"detail": "credential ref is only valid in BYOK mode"}, status_code=400)
        provider_credentials: list[dict[str, Any]] = []
        if credential_refs and actor is not None and platform is not None:
            for ref in credential_refs:
                try:
                    provider_credentials.append(platform.resolve_credential(actor, ref))
                except PlatformError as exc:
                    return JSONResponse({"detail": {"code": exc.code, "message": exc.message}}, status_code=exc.status)
        billing_token = bind_compute_billing({
            "mode": billing_mode,
            "actor": actor,
            "reserve": (lambda provider, model, prompt, completion, generation_id, key: platform.reserve_for_usage(actor, provider, model, prompt, completion, generation_id, key))
                if actor is not None and platform is not None and billing_mode == "platform_credits" else None,
            "settle": (lambda reservation_id, provider, model, prompt, completion: platform.settle_for_usage(actor, reservation_id, provider, model, prompt, completion))
                if actor is not None and platform is not None and billing_mode == "platform_credits" else None,
            "release": (lambda reservation_id: platform.release_credits(actor, reservation_id))
                if actor is not None and platform is not None and billing_mode == "platform_credits" else None,
            "media_reserve": (lambda provider, model, media_kind, units, generation_id, key: platform.reserve_media_credits(
                actor, provider, model, media_kind, units, generation_id, key))
                if actor is not None and platform is not None and billing_mode == "platform_credits" else None,
            "media_settle": (lambda reservation_id, provider, model, media_kind, actual_units: platform.settle_media_credits(
                actor, reservation_id, actual_units, provider=provider, model=model, media_kind=media_kind))
                if actor is not None and platform is not None and billing_mode == "platform_credits" else None,
            "media_release": (lambda reservation_id: platform.release_credits(actor, reservation_id))
                if actor is not None and platform is not None and billing_mode == "platform_credits" else None,
            "media_estimate": (lambda provider, model, media_kind, units: platform.estimate_media_credits(
                provider, model, media_kind, units))
                if actor is not None and platform is not None and billing_mode == "platform_credits" else None,
            "credit_balance": (lambda: platform.credit_balance(actor)["available_credits"])
                if actor is not None and platform is not None and billing_mode == "platform_credits" else None,
            "media_billing_providers": (getattr(getattr(platform, "config", None), "media_billing_providers", frozenset({"mulerouter", "minimax"}))
                if actor is not None and platform is not None and billing_mode == "platform_credits" else frozenset()),
        })
        recorded_credential_ref = credential_refs[0] if len(credential_refs) == 1 else (credential_ref or None)
        recorder_token = bind_token_usage_recorder(
            (lambda event: platform.record_token_usage(actor, {**event, "product": product, "metadata": {**(event.get("metadata") or {}), "billing_mode": billing_mode, "credential_ref": recorded_credential_ref}}))
            if actor is not None and platform is not None else None
        )
        credential_token = bind_provider_credentials(provider_credentials)
        try:
            return await call_next(request)
        finally:
            reset_token_usage_recorder(recorder_token)
            reset_provider_credential(credential_token)
            reset_compute_billing(billing_token)

    @target_app.exception_handler(RequestValidationError)
    async def request_validation_response(request: Request, exc: RequestValidationError):
        route_path = getattr(request.scope.get("route"), "path", None)
        safe_validation_routes = {
            "/config/env",
            "/config/test-key",
            "/projects/{script_id}/video_tasks",
            "/projects/{script_id}/asset_image_requests",
            "/series/{series_id}/asset_image_requests",
            "/projects/{project_id}/document",
            "/projects/{project_id}/sync_derivation",
            "/projects/{project_id}/shot_blocks/{shot_id}/confirm",
        }
        # Included routers can retain their unprefixed route.path. Identify our
        # product router by its matched endpoint, not a client-supplied URL.
        endpoint_module = getattr(request.scope.get("endpoint"), "__module__", None)
        atelier_validation = endpoint_module in {
            "src.apps.atelier.api",
            "src.apps.atelier.sequence_export_api",
            "src.apps.atelier.export_history_api",
            "src.apps.atelier.generation_api",
            "src.apps.atelier.agent_api",
            "src.apps.atelier.agent_loop_api",
            "src.apps.atelier.project_package_api",
        }
        platform_validation = bool(endpoint_module and endpoint_module.startswith("src.apps.platform"))
        if not atelier_validation and not platform_validation and (
            request.method != "POST" or route_path not in safe_validation_routes
        ):
            return await request_validation_exception_handler(request, exc)
        # FastAPI's default validation response includes the invalid input.
        # JSON permits neither NaN nor Infinity, so rejected finite-scalar or
        # document-content validation can make the default 422 response fail while
        # rendering. For these exact routes, omit raw input from the error body;
        # admission already failed before any task, snapshot, or write observes it.
        detail = []
        for error in exc.errors():
            item = {key: value for key, value in error.items() if key != "input"}
            if isinstance(item.get("ctx"), dict):
                item["ctx"] = {
                    key: value if value is None or isinstance(value, (str, int, bool))
                    or isinstance(value, float) and math.isfinite(value) else str(value)
                    for key, value in item["ctx"].items()
                }
            detail.append(item)
        return JSONResponse(status_code=422, content={"detail": detail})

    @target_app.exception_handler(StorageError)
    async def storage_error_response(request: Request, exc: StorageError):
        conflict = isinstance(exc, StorageConflictError)
        return JSONResponse(status_code=409 if conflict else 503, content={
            "code": "storage_conflict" if conflict else "storage_unavailable",
            "detail": "The saved version changed; reload and retry" if conflict else
                      "Saving is unavailable; restart the application before continuing",
            "commit_uncertain": exc.commit_uncertain,
        })
    target_app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )

    @target_app.middleware("http")
    async def bind_app_log_context(request: Request, call_next):
        with app_log_context(getattr(request.app.state, "app_log_id", None)):
            return await call_next(request)

    @target_app.middleware("http")
    async def add_runtime_cache_headers(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/files/"):
            if response.status_code in (200, 206, 304):
                response.headers["Cache-Control"] = "public, max-age=86400"
            else:
                # Never let a browser cache a missing/forbidden media error and
                # replay it after the file becomes available.
                response.headers["Cache-Control"] = "no-store"
        return response

    @target_app.middleware("http")
    async def enforce_environment_header(request: Request, call_next):
        if request.method.upper() == "OPTIONS" or request.url.path in _ENVIRONMENT_HEADER_EXEMPT_PATHS:
            return await call_next(request)
        requested_storage_id = request.headers.get(_ENVIRONMENT_HEADER)
        if requested_storage_id is None:
            return await call_next(request)
        try:
            requested_storage_id = _canonical_uuid4(requested_storage_id)
        except ValueError:
            return _environment_response(
                400,
                "invalid_environment",
                "Invalid environment binding",
            )
        if is_access_required(request.scope) and not is_request_authenticated(request.scope):
            return await call_next(request)
        try:
            current_storage_id = _current_storage_id_for_request(request)
        except StorageError as exc:
            return _storage_error_json(exc)
        if current_storage_id != requested_storage_id:
            return _environment_response(
                409,
                "environment_changed",
                "The storage environment changed; refresh before continuing",
            )
        return await call_next(request)

    target_app.add_middleware(
        LumenXAccessMiddleware,
        state=access_state,
        external_bearer_authenticator=(
            getattr(target_app.state, "platform_service", None).authenticate
            if getattr(target_app.state, "platform_service", None) is not None else None
        ),
    )

    return target_app


# Allow-list map for uploaded file extensions: keys come from the (untrusted)
# client filename, values are trusted literals safe to embed in server paths.
_UPLOAD_EXT_MAP = {
    ".png": ".png", ".jpg": ".jpg", ".jpeg": ".jpeg", ".webp": ".webp",
    ".gif": ".gif", ".bmp": ".bmp", ".svg": ".svg", ".ico": ".ico",
    ".mp4": ".mp4", ".mov": ".mov", ".webm": ".webm", ".avi": ".avi",
    ".mkv": ".mkv", ".mp3": ".mp3", ".wav": ".wav", ".m4a": ".m4a",
    ".aac": ".aac", ".ogg": ".ogg", ".flac": ".flac",
    ".txt": ".txt", ".md": ".md", ".pdf": ".pdf", ".json": ".json",
}


def _safe_upload_ext(filename: Optional[str]) -> str:
    """Return a trusted file extension literal for an uploaded filename.

    Unknown/missing extensions fall back to empty string so the stored file
    is still saved under its random UUID name.
    """
    ext = os.path.splitext(filename or "")[1].lower()
    return _UPLOAD_EXT_MAP.get(ext, "")


@router.get("/debug/config", dependencies=[Depends(require_platform_config_admin)])
def debug_config(active_pipeline: Any = Depends(get_pipeline)):
    """Diagnostic endpoint to check OSS and path configuration."""
    uploader = _runtime_uploader(active_pipeline)
    environment = getattr(active_pipeline, "runtime_environment", None)
    env = os.environ if environment is None else environment.snapshot()
    return {
        "oss_configured": uploader.is_configured,
        "oss_bucket_initialized": uploader.bucket is not None,
        "oss_base_path": env.get("OSS_BASE_PATH", "lumenx"),
        "output_dir_exists": Path(active_pipeline.data_dir).exists(),
        "output_contents": os.listdir(active_pipeline.data_dir) if Path(active_pipeline.data_dir).exists() else [],
        "cwd": os.getcwd(),
        "env_vars_present": {
            "OSS_ENDPOINT": bool(env.get("OSS_ENDPOINT")),
            "OSS_BUCKET_NAME": bool(env.get("OSS_BUCKET_NAME")),
            "ALIBABA_CLOUD_ACCESS_KEY_ID": bool(env.get("ALIBABA_CLOUD_ACCESS_KEY_ID")),
        }
    }

def _runtime_uploader(pipeline):
    environment = getattr(pipeline, "runtime_environment", None)
    if environment is None:
        return OSSImageUploader()
    return environment.client(
        "studio.oss", lambda env: OSSImageUploader(env=env, output_root=pipeline.data_dir),
    )


def signed_response(data, *, media_fields=None, pipeline: Any = None, runtime: Any = None):
    """Helper to sign OSS URLs in data before returning to frontend.
    
    Handles Pydantic models, lists of models, and dicts.
    Returns a JSONResponse with signed URLs.
    """
    if data is None:
        return JSONResponse(content=None)
    
    freshness_script = data if pipeline is not None and isinstance(data, Script) else None

    # Convert Pydantic models to dict
    if hasattr(data, "model_dump"):
        processed_data = data.model_dump()
    elif isinstance(data, list):
        processed_data = [item.model_dump() if hasattr(item, "model_dump") else item for item in data]
    else:
        processed_data = data

    if freshness_script is not None and isinstance(processed_data, dict):
        processed_data["merged_video_freshness"] = pipeline.merge_video_freshness(freshness_script)
    
    # Sign declared media fields when OSS is configured, and always remove
    # incoming response-only sidecars before returning data.
    processed_data = sign_media_refs_in_response(processed_data, _runtime_uploader(runtime or pipeline), media_fields=media_fields)
    
    # Return JSONResponse directly to avoid Pydantic re-validation stripping fields
    return JSONResponse(content=processed_data)


# ============================================================
# Shared Request Models (used by both Project and Series endpoints)
# ============================================================

class GenerateAssetRequest(BaseModel):
    asset_id: str
    asset_type: str
    style_preset: str = "Cinematic"
    reference_image_url: Optional[str] = None
    style_prompt: Optional[str] = None
    generation_type: str = "all"  # 'full_body', 'three_view', 'headshot', 'all', 'reference_sheet'
    prompt: Optional[str] = None
    apply_style: bool = Field(True, strict=True)
    negative_prompt: Optional[str] = None
    batch_size: int = Field(1, ge=1, strict=True)
    model_name: Optional[str] = None
    aspect_ratio: Optional[str] = None

class ToggleLockRequest(BaseModel):
    asset_id: str
    asset_type: str

class UpdateAssetImageRequest(BaseModel):
    asset_id: str
    asset_type: str
    image_url: str

class UpdateAssetAttributesRequest(BaseModel):
    asset_id: str
    asset_type: str
    attributes: Dict[str, Any]


@router.get("/runtime/environment")
def runtime_environment(request: Request, active_pipeline: Any = Depends(get_pipeline)):
    identity = getattr(active_pipeline, "storage_identity", None)
    if not isinstance(identity, dict):
        raise StorageError("Storage identity is not initialized")
    from ...utils.storage_identity import validate_storage_identity

    return JSONResponse(
        content={
            **validate_storage_identity(identity),
            "platform_enabled": getattr(request.app.state, "platform_service", None) is not None,
        },
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


@router.get("/health")
def health_check(
    request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Lightweight liveness probe used by the Diagnose UI on stuck
    tasks and by external uptime checks. Intentionally cheap: no DB
    hit, no provider call, just a 200 + a few facts the frontend can
    show next to the spinner ("backend reachable, log file at X")."""
    user_root = getattr(request.app.state, "user_data_dir", None)
    log_dir = Path(user_root or Path(active_pipeline.data_dir).parent) / "logs"
    log_file = log_dir / "app.log"
    response = {
        "ok": True,
        "service": LUMENX_SERVICE_NAME,
        "protocol_version": LUMENX_PROTOCOL_VERSION,
        "time": time.time(),
    }
    if not is_access_required(request.scope) or is_request_authenticated(request.scope):
        response.update({
            "log_file": str(log_file),
            "log_dir": str(log_dir),
            "studio_projects": len(getattr(active_pipeline, "scripts", {})),
        })
    return response


@router.get("/diagnose/log_tail", dependencies=[Depends(require_platform_config_admin)])
def diagnose_log_tail(request: Request, lines: int = 200):
    """Return the last N lines of the app log + an ERROR/Exception
    summary so the Diagnose UI on stuck tasks can show actual log
    content instead of just a path. Read-only, capped to 1000 lines so
    a runaway client can't hose the process."""
    capped = max(1, min(int(lines or 200), 1000))
    user_root = request.app.state.user_data_dir or request.app.state.data_dir.parent
    log_path = str(Path(user_root) / "logs" / "app.log")
    if not os.path.exists(log_path):
        return {"path": log_path, "lines": [], "errors": [], "missing": True}
    try:
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            # Read all, then tail. App.log is bounded by the rotating
            # handler (≤ 5 MB active) so this is safe.
            all_lines = f.readlines()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Could not read log: {exc}")
    tail = all_lines[-capped:] if len(all_lines) > capped else all_lines
    error_keywords = ("ERROR", "Exception", "Failed", "Unauthorized", "Traceback")
    errors = [
        ln.rstrip("\n")
        for ln in tail
        if any(k in ln for k in error_keywords)
    ][-30:]
    return {
        "path": log_path,
        "total_lines": len(all_lines),
        "returned_lines": len(tail),
        "lines": [ln.rstrip("\n") for ln in tail],
        "errors": errors,
        "missing": False,
    }


@router.get("/system/check")
def check_system():
    """Check system dependencies (ffmpeg, etc.) and configuration."""
    from ...utils.system_check import run_system_checks
    return run_system_checks()





@router.post("/upload")
def upload_file(
    file: UploadFile = File(...),
    active_pipeline: Any = Depends(get_pipeline),
):
    """Uploads a file and returns its URL (OSS if configured, else local)."""
    try:
        file_ext = _safe_upload_ext(file.filename)
        filename = f"{uuid.uuid4()}{file_ext}"
        local_url = f"uploads/{filename}"
        upload_dir = Path(active_pipeline.data_dir) / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        file_path = str(upload_dir / filename)

        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # Try uploading to OSS. Keep the legacy display `url` behavior, but
        # always expose the managed local ref for callers that must persist a
        # local media identity (for example Studio closing frames).
        oss_url = _runtime_uploader(active_pipeline).upload_image(file_path)
        if oss_url:
            return signed_response({"url": oss_url, "local_url": local_url}, media_fields={"url"}, runtime=active_pipeline)

        # Fallback to local URL (relative path for frontend getAssetUrl)
        return signed_response({"url": local_url, "local_url": local_url}, media_fields={"url"}, runtime=active_pipeline)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class UploadAssetRequest(BaseModel):
    upload_type: str  # "full_body" | "head_shot" | "three_views" | "image"
    description: Optional[str] = None  # User-modified description for reverse generation


@router.post("/projects/{script_id}/assets/{asset_type}/{asset_id}/upload")
def upload_asset(
    script_id: str,
    asset_type: str,
    asset_id: str,
    upload_type: str,
    http_request: Request,
    description: Optional[str] = None,
    file: UploadFile = File(...),
    active_pipeline: Any = Depends(get_pipeline),
):
    """
    Uploads an image as a new variant for an asset.
    The uploaded image is marked as the 'upload source' for reverse generation.
    
    - asset_type: "character", "scene", or "prop"
    - upload_type: "full_body", "head_shot", "three_views", or "image" (for scene/prop)
    - description: Optional modified description for the asset
    """
    try:
        check_project_access(script_id, http_request, active_pipeline)
        owner = active_pipeline.validate_asset_upload(script_id, asset_type, asset_id, upload_type)
        if upload_type == "reference_sheet" and owner[0] != "script":
            raise HTTPException(status_code=409, detail="请到角色所属的系列或资产库替换主图")
        # 1. Save file locally first
        file_ext = _safe_upload_ext(file.filename)
        filename = f"{uuid.uuid4()}{file_ext}"
        upload_dir = Path(active_pipeline.data_dir) / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        file_path = str(upload_dir / filename)
        
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # 2. Mirror to OSS while the managed upload remains the source of truth.
        active_pipeline.assert_storage_available()
        uploader = _runtime_uploader(active_pipeline)
        uploader.upload_image(file_path)
        
        # 3. Keep the already-written local bytes available for Core freezing.
        active_pipeline.add_uploaded_asset_variant(
            script_id=script_id,
            asset_type=asset_type,
            asset_id=asset_id,
            upload_type=upload_type,
            image_url=f"uploads/{filename}",
            description=description,
            expected_owner=owner,
        )
        
        return get_project(script_id, request=http_request, pipeline=active_pipeline)
        
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        logger.exception(f"Error uploading asset: {e}")
        raise HTTPException(status_code=500, detail=str(e))


class CreateProjectRequest(BaseModel):
    title: str
    text: str
    workflow_mode: str = "r2v"  # "r2v" (default) or "i2v_legacy"
    # Optional series binding (T9). When set, the new project is created as
    # the next episode of this series (episode_number = current max + 1).
    # Omit for a standalone project — behavior unchanged.
    series_id: Optional[str] = None


@router.post("/projects", response_model=Script)
async def create_project(
    request: CreateProjectRequest,
    http_request: Request,
    skip_analysis: bool = False,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Creates a new project from a novel text.

    When `series_id` is provided the project is bound as the next episode
    of that series; omitting it keeps the standalone-project behavior
    unchanged.
    """
    if request.series_id:
        check_series_access(request.series_id, http_request, active_pipeline)
    user = get_request_user(http_request)
    owner_user_id = user["id"] if user else None
    # to_thread keeps the event loop free during LLM analysis and preserves the
    # request's credential and billing context inside the worker.
    try:
        result = await asyncio.to_thread(
            active_pipeline.create_project, request.title, request.text, skip_analysis,
            request.workflow_mode, request.series_id, owner_user_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    if user:
        platform = getattr(http_request.app.state, "platform_service", None)
        if platform:
            try:
                platform.record_project_owner(user_id=user["id"], product="studio", project_id=result.id)
            except Exception as e:
                logger.warning(f"Failed to record project owner binding: {e}")
    return signed_response(result, runtime=active_pipeline)



class ExtractPreviewRequest(BaseModel):
    text: str


class ReparseProjectRequest(ExtractPreviewRequest):
    expected_revision: int = Field(..., ge=0, strict=True)


class UpdateScriptTextRequest(BaseModel):
    text: str
    expected_revision: int = Field(..., ge=0, strict=True)


class RewriteScriptRequest(BaseModel):
    script_text: str
    skill_prompt: str
    model: Optional[str] = Field("", max_length=128)


@router.put("/projects/{script_id}/text", response_model=Script)
def update_script_text(
    script_id: str,
    request: UpdateScriptTextRequest,
    http_request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Persist `original_text` without re-parsing entities.

    Used by ScriptProcessor's onBlur so typing survives reload/navigation
    without triggering an LLM round-trip. Heavy reparse stays bound to the
    explicit "提取实体" CTA.
    """
    check_project_access(script_id, http_request, active_pipeline)
    try:
        script = active_pipeline.update_script_text(
            script_id, request.text, expected_revision=request.expected_revision,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return signed_response(script, runtime=active_pipeline)


@router.put("/projects/{script_id}/reparse", response_model=Script)
async def reparse_project(
    script_id: str,
    request: ReparseProjectRequest,
    http_request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Re-parses the text for an existing project, replacing all entities."""
    check_project_access(script_id, http_request, active_pipeline)
    from .pipeline import ProjectGenerationError

    try:
        result = await asyncio.to_thread(
            active_pipeline.reparse_project, script_id, request.text,
            expected_revision=request.expected_revision,
        )
        return signed_response(result, runtime=active_pipeline)
    except ProjectGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



@router.post("/projects/{script_id}/extract_preview")
async def extract_preview(
    script_id: str,
    request: ExtractPreviewRequest,
    http_request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Dry-run entity extraction — returns entities without saving."""
    check_project_access(script_id, http_request, active_pipeline)
    from .pipeline import ProjectGenerationError

    try:
        # to_thread preserves the request's credential and billing context.
        result = await asyncio.to_thread(active_pipeline.extract_preview, script_id, request.text)
        return {
            "characters": [c.dict() for c in result.characters],
            "scenes": [s.dict() for s in result.scenes],
            "props": [p.dict() for p in result.props],
        }
    except ProjectGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


async def _execute_script_rewrite(
    request: RewriteScriptRequest,
    http_request: Request,
) -> dict:
    if not request.script_text.strip():
        raise HTTPException(status_code=400, detail="剧本内容不能为空")
    if not request.skill_prompt.strip():
        raise HTTPException(status_code=400, detail="改写 Skill 指令不能为空")

    from .llm_adapter import LLMAdapter
    env = getattr(http_request.app.state, "runtime_environment", None)
    adapter = LLMAdapter(env=env.snapshot() if env else None)
    requested_model = (request.model or "").strip()
    if requested_model:
        # Always validate the explicitly selected model against its provider.
        # is_configured may be true via BYOK MiniMax default routing even when
        # the caller selected a DashScope model without a DashScope credential.
        if not adapter.is_model_configured(requested_model):
            raise HTTPException(status_code=502, detail=adapter.missing_credential_detail(requested_model))
    elif not adapter.is_configured:
        raise HTTPException(status_code=502, detail=adapter.missing_credential_detail())

    system_prompt = (
        "你是一位资深专业的影视与 AI 短剧编剧。你的任务是根据用户给定的【改写 Skill 指令】，"
        "对提供的【剧本原稿】进行高质量改写。\n"
        "输出规范：\n"
        "1. 严格遵循用户的 Skill 指令要求。\n"
        "2. 直接输出改写后的完整剧本文本，保留或优化剧本分场结构。\n"
        "3. 切勿输出任何前言、客套话、解释说明或 markdown 代码块外的多余文本。\n"
    )
    user_message = (
        f"【改写 Skill 指令】：\n{request.skill_prompt.strip()}\n\n"
        f"【剧本原稿】：\n{request.script_text.strip()}"
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_message},
    ]

    model = adapter.normalize_model(requested_model) if requested_model else adapter._get_default_model()
    try:
        # to_thread copies the request context, so the adapter keeps the caller's credentials.
        result = await asyncio.to_thread(
            adapter.chat, messages, model=model, timeout=120.0
        )
        rewritten_text = (result or "").strip()
        if rewritten_text.startswith("```"):
            lines = rewritten_text.splitlines()
            if len(lines) >= 2 and lines[0].startswith("```"):
                if lines[-1].startswith("```"):
                    lines = lines[1:-1]
                else:
                    lines = lines[1:]
                rewritten_text = "\n".join(lines).strip()

        return {
            "rewritten_text": rewritten_text,
            "model": model,
        }
    except Exception as e:
        logger.exception("rewrite_script error")
        raise HTTPException(status_code=502, detail=f"AI 改写失败: {str(e)}") from e


@router.post("/script/rewrite")
async def rewrite_standalone_script(
    request: RewriteScriptRequest,
    http_request: Request,
):
    """Rewrite standalone script text using LLM without requiring an existing saved project."""
    return await _execute_script_rewrite(request, http_request)


@router.post("/projects/{script_id}/rewrite_script")
async def rewrite_script(
    script_id: str,
    request: RewriteScriptRequest,
    http_request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Rewrite script using LLM with user-selected and customized skill instructions."""
    check_project_access(script_id, http_request, active_pipeline)
    return await _execute_script_rewrite(request, http_request)


@router.get("/projects/", response_model=List[dict])
def list_projects(
    request: Request,
    all: bool = Query(False, description="When true and user is admin, return all projects across the platform"),
    active_pipeline: Any = Depends(get_pipeline),
):
    """Lists all projects from backend storage."""
    scripts = active_pipeline.read_committed_projects()
    user = get_request_user(request)
    platform = getattr(request.app.state, "platform_service", None)
    if platform is not None:
        if user and user.get("role") == "admin" and all:
            return signed_response(scripts, runtime=active_pipeline)
        elif user:
            user_id = user["id"]
            bound_ids = platform.get_user_bound_project_ids(user_id=user_id, product="studio")
            scripts = [
                s for s in scripts
                if (getattr(s, "owner_user_id", None) == user_id or s.id in bound_ids)
            ]
        else:
            scripts = []
    return signed_response(scripts, runtime=active_pipeline)


def _public_exception_detail(exc: Exception, messages: tuple[str, ...], fallback: str) -> str:
    """Return server-owned feedback, never text taken from an exception."""
    detail = str(exc)
    for message in messages:
        if detail == message:
            return message
    logger.warning("Studio request rejected", exc_info=(type(exc), exc, exc.__traceback__))
    return fallback


_PACKAGE_VALIDATION_DETAILS = (
    "Invalid project package zip", "Project package is too large",
    "Project package has too many media files", "Project package is missing required metadata",
    "Project package metadata could not be read", "Project package project payload is invalid",
    "Project package metadata is not strict JSON", "Project package source metadata is invalid",
    "Unsupported package schema", "Unsupported package kind", "Unexpected package entry",
    "Imported media target collision",
    "Project package could not be written", "Package source series differs from the project relation",
    "Unsafe dynamic field contains external reference", "Unsafe dynamic field contains undeclared media reference",
    "Project package manifest must be an object", "Project package media manifest is invalid",
    "Image selection is outside its asset", "Variant selection is outside its asset",
    "Missing packaged asset for video task", "Duplicate project entity identity",
    "Project package metadata is not valid JSON", "Media reference must be a non-empty string",
    "Package media directory changed", "Package media path is unavailable or unsafe",
    "Package media must be a bounded regular file", "Package media exceeds size limit",
    "Package media changed during export", "Duplicate package entry", "Project package has too many files",
    "Project package media entry is invalid", "Project package media path is invalid",
    "Project package media path does not match logical ref", "Project package media hash is invalid",
    "Project package media size is invalid", "Package media target changed",
    "Media manifest does not match project references", "Missing or ambiguous packaged task asset",
    "Invalid prepared image history", "Prepared image has no managed output",
    "Prepared image proofs disagree", "Prepared image bytes differ from their proof",
    "Prepared image is stored at another owner", "Prepared frame image belongs to another owner",
    "Prepared frame image has no unique packaged frame", "Variant identity refers to different media",
    "Selected take belongs to a different frame", "Video task points at a different project",
    STORYBOARD_REFERENCE_LIMIT_MESSAGE,
) + tuple(
    f"Prepared {label} {problem}"
    for label in ("three-view image", "reference sheet", "headshot image", "full-body image", "scene image", "prop image")
    for problem in ("has lost its project owner", "has no unique packaged target", "has no unique packaged character")
)


def _package_error_response(status_code: int, code: str, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"code": code, "detail": _public_exception_detail(
            exc, _PACKAGE_VALIDATION_DETAILS, "Project package is invalid",
        )},
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


class ProjectPackageTooLarge(Exception):
    pass


async def _read_raw_project_package(request: Request) -> bytes:
    media_type = (request.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
    if media_type and media_type not in {"application/zip", "application/octet-stream"}:
        raise HTTPException(status_code=415, detail="Project package must be application/zip or application/octet-stream")
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > DEFAULT_MAX_PACKAGE_BYTES:
                raise ProjectPackageTooLarge("Project package is too large")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid Content-Length") from exc
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > DEFAULT_MAX_PACKAGE_BYTES:
            raise ProjectPackageTooLarge("Project package is too large")
        body.extend(chunk)
    return bytes(body)


@router.get("/projects/{script_id}/package/export")
def export_project_package(script_id: str, active_pipeline: Any = Depends(get_pipeline)):
    try:
        artifact = active_pipeline.export_project_package(script_id)
    except ProjectPackageError as exc:
        return _package_error_response(422, "project_package_invalid", exc)
    except ValueError as exc:
        if str(exc) == "Script not found":
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return _package_error_response(422, "project_package_invalid", exc)
    filename = f"lumenx-project-{script_id}.lumenx.zip"
    return Response(
        content=artifact.data,
        media_type="application/zip",
        headers={
            "Cache-Control": "no-store",
            "Pragma": "no-cache",
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
        },
    )


@router.post("/projects/package/import", response_model=Script)
async def import_project_package(request: Request, active_pipeline: Any = Depends(get_pipeline)):
    try:
        package_bytes = await _read_raw_project_package(request)
        script = await asyncio.to_thread(active_pipeline.import_project_package, package_bytes)
    except ProjectPackageTooLarge as exc:
        return _package_error_response(413, "project_package_too_large", exc)
    except ProjectPackageError as exc:
        return _package_error_response(422, "project_package_invalid", exc)
    except ValueError as exc:
        return _package_error_response(422, "project_package_invalid", exc)
    return signed_response(script, runtime=active_pipeline)


@router.post("/projects/{script_id}/toggle_starred")
def toggle_project_starred(
    script_id: str,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Toggle the user-starred (featured shortlist) flag on a project."""
    try:
        script = active_pipeline.toggle_project_starred(script_id)
        return signed_response(script, runtime=active_pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================
# Series CRUD
# ============================================================

class CreateSeriesRequest(BaseModel):
    title: str
    description: str = ""
    workflow_mode: str = "r2v"
    # R2V v2 Phase 6 — content mode (scripted | freeform), defaults
    # scripted (traditional script-first flow).
    content_mode: str = "scripted"
    # PR-3e (r2v-workflow-v3) — Visual control preference.
    # 'r2v' (节奏优先, default) | 'i2v' (画面优先).
    default_generation_mode: str = "r2v"
    # Production mode: 'linear' (普通剧) or 'interactive' (互动剧/影游)
    production_mode: str = "linear"


class UpdateSeriesRequest(BaseModel):
    expected_revision: int = Field(..., ge=0, strict=True)
    # exclude_unset keeps omitted fields untouched; explicit null is invalid.
    title: str = ""
    description: str = ""
    workflow_mode: str = ""
    content_mode: str = ""
    default_generation_mode: str = ""
    production_mode: str = ""
    # R2V v2: series-level art_direction baseline (Phase 2). Inherits +
    # override flows at the episode level read this as the source of truth.
    art_direction: Optional[ArtDirection] = None


@router.post("/series")
def create_series(request: CreateSeriesRequest,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Create a new Series."""
    user = get_request_user(http_request)
    owner_user_id = user["id"] if user else None
    series = pipeline.create_series(
        request.title,
        request.description,
        request.workflow_mode,
        request.content_mode,
        request.default_generation_mode,
        request.production_mode,
        owner_user_id=owner_user_id,
    )
    if user:
        platform = getattr(http_request.app.state, "platform_service", None)
        if platform:
            try:
                platform.record_project_owner(user_id=user["id"], product="studio", project_id=series.id)
            except Exception as e:
                logger.warning(f"Failed to record series owner binding: {e}")
    return signed_response(series, runtime=pipeline)


@router.get("/series")
def list_series(
    request: Request,
    all: bool = Query(False, description="When true and user is admin, return all series across the platform"),
    pipeline: Any = Depends(get_pipeline),
):
    """List all Series."""
    series_list = pipeline.read_committed_series()
    user = get_request_user(request)
    platform = getattr(request.app.state, "platform_service", None)
    if platform is not None:
        if user and user.get("role") == "admin" and all:
            return signed_response(series_list, runtime=pipeline)
        elif user:
            user_id = user["id"]
            bound_ids = platform.get_user_bound_project_ids(user_id=user_id, product="studio")
            series_list = [
                s for s in series_list
                if (getattr(s, "owner_user_id", None) == user_id or s.id in bound_ids)
            ]
        else:
            series_list = []
    return signed_response(series_list, runtime=pipeline)


@router.get("/series/{series_id}")
def get_series(series_id: str,
    request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Get Series details including assets and episode list."""
    series, episodes = pipeline.read_committed_series_view(series_id)
    if not series:
        raise HTTPException(status_code=404, detail="Series not found")
    user = get_request_user(request)
    platform = getattr(request.app.state, "platform_service", None)
    if platform is not None:
        if user and user.get("role") == "admin":
            pass
        else:
            user_id = user["id"] if user else None
            bound = platform.is_project_bound(user_id=user_id, product="studio", project_id=series_id) if (platform and user_id) else False
            if not user or (series.owner_user_id != user_id and not bound):
                raise HTTPException(status_code=404, detail="Series not found")
    # Include episode summaries
    result = series.model_dump()
    result["episodes"] = [
        {
            "id": ep.id,
            "title": ep.title,
            "episode_number": ep.episode_number,
            "created_at": ep.created_at,
            "updated_at": ep.updated_at,
        }
        for ep in episodes
    ]
    return signed_response(result, runtime=pipeline)


@router.put("/series/{series_id}")
def update_series(series_id: str, request: UpdateSeriesRequest,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Update Series fields. Uses `exclude_unset=True` so explicitly-null
    values (e.g. `{"art_direction": null}` to clear baseline) are honored,
    while fields the client didn't send remain untouched."""
    check_series_access(series_id, http_request, pipeline)
    try:
        updates = request.model_dump(exclude_unset=True, exclude={"expected_revision"})
        series = pipeline.update_series(series_id, updates, expected_revision=request.expected_revision)
        return signed_response(series, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/series/{series_id}")
def delete_series(series_id: str,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Delete a Series and disassociate its episodes."""
    check_series_access(series_id, http_request, pipeline)
    try:
        pipeline.delete_series(series_id)
        return {"status": "deleted"}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


class AddEpisodeRequest(BaseModel):
    script_id: str
    episode_number: Optional[int] = None


@router.post("/series/{series_id}/episode_requests", response_model=SeriesEpisodeCreationReceipt)
def create_series_episode(series_id: str, request: CreateSeriesEpisodeRequest,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    check_series_access(series_id, http_request, pipeline)
    try:
        receipt = pipeline.create_series_episode(series_id, request)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    series = pipeline.get_series(series_id)
    if series and series.owner_user_id:
        platform = getattr(http_request.app.state, "platform_service", None)
        if platform:
            try:
                platform.record_project_owner(user_id=series.owner_user_id, product="studio", project_id=receipt.episode_id)
            except Exception as e:
                logger.warning(f"Failed to record episode owner binding: {e}")
    return receipt


@router.get("/series/{series_id}/episode_requests/{client_request_id}", response_model=SeriesEpisodeCreationReceipt)
def read_series_episode_creation(series_id: str, client_request_id: str,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    check_series_access(series_id, http_request, pipeline)
    try:
        return pipeline.read_series_episode_creation(series_id, client_request_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/series/{series_id}/episodes")
def add_episode_to_series(series_id: str, request: AddEpisodeRequest,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Add an existing project as an episode to a Series."""
    check_series_access(series_id, http_request, pipeline)
    check_project_access(request.script_id, http_request, pipeline)
    try:
        series = pipeline.add_episode_to_series(series_id, request.script_id, request.episode_number)
        return signed_response(series, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/series/{series_id}/episodes/{script_id}")
def remove_episode_from_series(series_id: str, script_id: str,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Remove an episode from a Series (does not delete the project)."""
    check_series_access(series_id, http_request, pipeline)
    try:
        series = pipeline.remove_episode_from_series(series_id, script_id)
        return signed_response(series, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/series/{series_id}/episodes")
def get_series_episodes(series_id: str,
    request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Get all episodes in a Series."""
    check_series_access(series_id, request, pipeline)
    try:
        series, episodes = pipeline.read_committed_series_view(series_id)
        if series is None:
            raise ValueError("Series not found")
        return signed_response(episodes, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/series/{series_id}/prompt_config")
def get_series_prompt_config(series_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Get Series prompt config with system defaults."""
    series, _ = pipeline.read_committed_series_view(series_id)
    if not series:
        raise HTTPException(status_code=404, detail="Series not found")
    return {
        "prompt_config": series.prompt_config.model_dump(),
        "defaults": {
            key: _default_prompts()[key]
            for key in ("storyboard_polish", "video_polish", "r2v_polish", "storyboard_extraction")
        },
    }


@router.put("/series/{series_id}/prompt_config")
def update_series_prompt_config(series_id: str, config: PromptConfig,
    pipeline: Any = Depends(get_pipeline),
):
    """Update Series-level prompt config."""
    try:
        series = pipeline.update_series(series_id, {"prompt_config": config})
        return signed_response(series, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ============================================================
# Series Model Settings
# ============================================================

class UpdateModelSettingsRequest(BaseModel):
    t2i_model: Optional[str] = None
    i2i_model: Optional[str] = None
    image_model: Optional[str] = None
    i2v_model: Optional[str] = None
    r2v_model: Optional[str] = None
    character_aspect_ratio: Optional[str] = None
    scene_aspect_ratio: Optional[str] = None
    prop_aspect_ratio: Optional[str] = None
    storyboard_aspect_ratio: Optional[str] = None

@router.get("/series/{series_id}/model_settings")
def get_series_model_settings(series_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Get Series model settings."""
    series, _ = pipeline.read_committed_series_view(series_id)
    if not series:
        raise HTTPException(status_code=404, detail="Series not found")
    return series.model_settings.model_dump()


@router.put("/series/{series_id}/model_settings")
def update_series_model_settings(series_id: str, settings: UpdateModelSettingsRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Update Series-level model settings."""
    try:
        series = pipeline.update_series_model_settings(series_id, settings.model_dump(exclude_unset=True))
        return signed_response(series, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ============================================================
# Series Asset Operations
# ============================================================

@router.get("/series/{series_id}/assets")
def get_series_assets(series_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Get all shared assets from a Series."""
    series, _ = pipeline.read_committed_series_view(series_id)
    if not series:
        raise HTTPException(status_code=404, detail="Series not found")
    return signed_response({
        "characters": [c.model_dump() for c in series.characters],
        "scenes": [s.model_dump() for s in series.scenes],
        "props": [p.model_dump() for p in series.props],
    }, runtime=pipeline)


@router.post("/series/{series_id}/assets/generate")
def generate_series_asset(
    series_id: str,
    request: GenerateAssetRequest,
    background_tasks: BackgroundTasks,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Generate a single asset for a Series (async)."""
    from .pipeline import CommandValidationError, ProjectContextError

    require_legacy_asset_generation_billing(active_pipeline, "series", series_id, request)
    try:
        series, task_id = active_pipeline.generate_series_asset(
            series_id,
            request.asset_id,
            request.asset_type,
            request.style_preset,
            request.reference_image_url,
            request.style_prompt,
            request.generation_type,
            request.prompt,
            request.apply_style,
            request.negative_prompt,
            request.batch_size,
            request.model_name,
            request.aspect_ratio,
        )
        background_tasks.add_task(active_pipeline.process_asset_generation_task, task_id)
        response_data = series.dict()
        response_data["_task_id"] = task_id
        return signed_response(response_data, runtime=active_pipeline)
    except CommandValidationError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ProjectContextError as e:
        raise HTTPException(status_code=404 if e.not_found else 422, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/series/{series_id}/assets/toggle_lock")
def toggle_series_asset_lock(series_id: str, request: ToggleLockRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Toggle the locked status of a Series asset."""
    try:
        series = pipeline.toggle_series_asset_lock(series_id, request.asset_id, request.asset_type)
        return signed_response(series, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/series/{series_id}/assets/toggle_starred")
def toggle_series_asset_starred(series_id: str, request: ToggleLockRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Toggle the starred (library shortlist) status of a Series asset."""
    try:
        series = pipeline.toggle_series_asset_starred(series_id, request.asset_id, request.asset_type)
        return signed_response(series, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/series/{series_id}/assets/update_image")
def update_series_asset_image(series_id: str, request: UpdateAssetImageRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Update a Series asset's image URL."""
    try:
        series = pipeline.update_series_asset_image(series_id, request.asset_id, request.asset_type, request.image_url)
        return signed_response(series, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/series/{series_id}/assets/update_attributes")
def update_series_asset_attributes(series_id: str, request: UpdateAssetAttributesRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Update arbitrary attributes of a Series asset."""
    try:
        series = pipeline.update_series_asset_attributes(
            series_id, request.asset_id, request.asset_type, request.attributes
        )
        return signed_response(series, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class ImportAssetsRequest(BaseModel):
    source_series_id: str
    asset_ids: List[str]


# R2V v2 Phase 5 — quick-create CRUD for series-shared assets.
# Used by Cast step's "+ 新角色 / 新场景 / 新道具" modal. Optional
# `image_url` lets the user attach a pre-uploaded master sheet so the
# new asset isn't blank.
class CreateSeriesAssetRequest(BaseModel):
    name: str
    description: Optional[str] = ""
    persona: Optional[str] = ""        # characters only — grouping label
    image_url: Optional[str] = None    # optional uploaded master sheet
    voice_id: Optional[str] = None     # characters only — TTS voice binding


def _setting_http_error(exc: ValueError) -> HTTPException:
    from .pipeline import CommandValidationError
    if isinstance(exc, (CommandValidationError, ValidationError)):
        return HTTPException(status_code=422, detail="Settings must contain valid values and UTF-8 text")
    return HTTPException(status_code=404, detail=str(exc))


def _create_series_asset(pipeline, series_id: str, asset_type: str, request: CreateSeriesAssetRequest):
    try:
        return signed_response(pipeline.create_series_asset(series_id, asset_type, **request.model_dump()), runtime=pipeline)
    except ValueError as exc:
        raise _setting_http_error(exc) from exc


@router.post("/series/{series_id}/characters")
def create_series_character(series_id: str, request: CreateSeriesAssetRequest,
    pipeline: Any = Depends(get_pipeline),
):
    return _create_series_asset(pipeline, series_id, "character", request)


@router.post("/series/{series_id}/scenes")
def create_series_scene(series_id: str, request: CreateSeriesAssetRequest,
    pipeline: Any = Depends(get_pipeline),
):
    return _create_series_asset(pipeline, series_id, "scene", request)


@router.post("/series/{series_id}/props")
def create_series_prop(series_id: str, request: CreateSeriesAssetRequest,
    pipeline: Any = Depends(get_pipeline),
):
    return _create_series_asset(pipeline, series_id, "prop", request)


@router.post("/series/{series_id}/assets/import")
def import_series_assets(series_id: str, request: ImportAssetsRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Deep-copy assets from another Series into this one."""
    try:
        series, imported_ids, skipped_ids = pipeline.import_assets_from_series(series_id, request.source_series_id, request.asset_ids)
        return signed_response(series, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================
# Global Asset Library (project-independent shared pool) — CRUD + promote
# ============================================================
# Mirrors the /series/{id}/assets endpoints, one level up: a curated,
# project-independent pool any project can reference. All mutations route
# through the ComicGenPipeline.*_library_asset methods so the Playground
# "录入资产库" flow stays consistent with these endpoints.

class CreateLibraryAssetRequest(BaseModel):
    asset_type: str                    # "character" | "scene" | "prop"
    name: str
    description: Optional[str] = ""
    persona: Optional[str] = ""        # characters only — grouping label
    image_url: Optional[str] = None    # optional pre-uploaded master image
    voice_id: Optional[str] = None     # characters only — TTS voice binding


class UpdateLibraryAssetRequest(BaseModel):
    # Generic patch — only the fields the client actually sends are applied
    # (PATCH semantics; PUT here is lenient/partial).
    name: Optional[str] = None
    description: Optional[str] = None
    persona: Optional[str] = None
    image_url: Optional[str] = None
    voice_id: Optional[str] = None
    starred: Optional[bool] = None
    locked: Optional[bool] = None
    visual_weight: Optional[int] = None


class PromoteAssetRequest(BaseModel):
    source_kind: str   # "project" | "series"
    source_id: str
    asset_type: str    # "character" | "scene" | "prop"
    asset_id: str


class ForkFromLibraryRequest(BaseModel):
    asset_type: str          # "character" | "scene" | "prop"
    library_asset_id: str    # id of the source asset in the global library


@router.get("/library/assets")
def get_library_assets(
    pipeline: Any = Depends(get_pipeline),
):
    """List all assets in the global shared pool."""
    lib = pipeline.list_library_assets()
    return signed_response({
        "revision": lib.revision,
        "characters": [c.model_dump() for c in lib.characters],
        "scenes": [s.model_dump() for s in lib.scenes],
        "props": [p.model_dump() for p in lib.props],
    }, runtime=pipeline)


@router.post("/library/assets")
def create_library_asset(request: CreateLibraryAssetRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Create a new asset in the global shared pool."""
    try:
        payload = request.model_dump(exclude={"asset_type"})
        asset = pipeline.create_library_asset(request.asset_type, payload)
        return signed_response(asset.model_dump(), runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/library/assets/upload")
def upload_library_asset_image(
    file: UploadFile = File(...),
    active_pipeline: Any = Depends(get_pipeline),
):
    """Upload an image to use as a global library asset's master image.

    Saves the file under output/uploads/ (served via the /files static mount)
    and returns {"image_url": <path-or-URL the frontend can load>}. When OSS
    is configured the returned URL is the (signed) OSS URL; otherwise a local
    relative path "uploads/<name>" resolvable through the frontend's
    getAssetUrl helper. The caller then passes this image_url to
    POST /library/assets (image_url=...) or PATCH /library/assets/{type}/{id}
    to attach it to a library asset. Mirrors the generic /upload endpoint but
    returns the {image_url} contract the library UI expects.
    """
    try:
        file_ext = _safe_upload_ext(file.filename)
        filename = f"{uuid.uuid4()}{file_ext}"
        upload_dir = Path(active_pipeline.data_dir) / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        file_path = str(upload_dir / filename)
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        # Prefer OSS when configured (signed), else fall back to local path.
        oss_url = _runtime_uploader(active_pipeline).upload_image(file_path)
        if oss_url:
            return signed_response({"image_url": oss_url}, runtime=active_pipeline)
        return {"image_url": f"uploads/{filename}"}
    except Exception as e:
        logger.exception("upload_library_asset_image failed")
        raise HTTPException(status_code=500, detail=str(e))


@router.api_route("/library/assets/{asset_type}/{asset_id}", methods=["PUT", "PATCH"])
def update_library_asset(asset_type: str, asset_id: str, request: UpdateLibraryAssetRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Patch a global library asset (only the provided fields are applied)."""
    try:
        patch = request.model_dump(exclude_unset=True)
        asset = pipeline.update_library_asset(asset_type, asset_id, patch)
        return signed_response(asset.model_dump(), runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/library/assets/{asset_type}/{asset_id}")
def delete_library_asset(asset_type: str, asset_id: str, force: bool = False,
    pipeline: Any = Depends(get_pipeline),
):
    """Delete an asset from the global shared pool.

    Reference-integrity (design Q2): if any storyboard frame in any project or
    series still references this asset (via scene_id / character_ids /
    prop_ids), the delete is refused with HTTP 409 and the referrers are
    listed — unless ``force=true`` is passed, which deletes anyway and leaves
    those references dangling (the asset resolver simply drops the unknown id).
    """
    try:
        pipeline.delete_library_asset(asset_type, asset_id, force=force)
        return {"status": "deleted", "asset_type": asset_type, "id": asset_id}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        if e.__class__.__name__ == "LibraryAssetInUseError":
            raise HTTPException(
                status_code=409,
                detail={
                    "error": "library_asset_in_use",
                    "message": str(e),
                    "asset_type": e.asset_type,
                    "asset_id": e.asset_id,
                    "references": e.references,
                    "hint": "Pass ?force=true to delete anyway.",
                },
            )
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/library/assets/promote")
def promote_asset_to_library(request: PromoteAssetRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Deep-copy an asset from a project or series into the global pool."""
    try:
        asset = pipeline.promote_asset_to_library(
            request.source_kind, request.source_id, request.asset_type, request.asset_id
        )
        return signed_response(asset.model_dump(), runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{script_id}/assets/fork_from_library")
def fork_asset_from_library(script_id: str, request: ForkFromLibraryRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Fork (deep-copy) a global library asset into this project as an
    independent, editable local copy with a fresh id (design Q3, 按需 fork).

    Under live-reference (D1 活引用) semantics a project references shared
    library assets directly; this endpoint materializes a project-owned copy
    so subsequent edits no longer affect the shared original. Returns the new
    project-local asset.
    """
    try:
        asset = pipeline.fork_library_asset_to_project(
            script_id, request.asset_type, request.library_asset_id
        )
        return signed_response(asset.model_dump(), runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================
# File Import & Episode Splitting
# ============================================================

@router.post("/series/import/preview")
async def import_file_preview(
    file: UploadFile = File(...),
    suggested_episodes: int = 3,
    pipeline: Any = Depends(get_pipeline),
):
    """Upload a txt/md file and get LLM episode split preview."""
    if suggested_episodes < 1 or suggested_episodes > 50:
        raise HTTPException(status_code=400, detail="建议集数应在 1-50 之间")
    try:
        content_bytes = await file.read(MAX_IMPORT_TEXT_BYTES + 1)
        if len(content_bytes) > MAX_IMPORT_TEXT_BYTES:
            raise HTTPException(status_code=413, detail="导入文件不能超过 2 MiB")
        text = content_bytes.decode("utf-8")
        if not text.strip():
            raise HTTPException(status_code=400, detail="文件内容为空")

        return await asyncio.to_thread(
            pipeline.preview_series_import, text, file.filename or "", suggested_episodes
        )
    except HTTPException:
        raise
    except ImportPreviewUnavailable as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        logger.exception("File import preview failed")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/series/import/confirm")
async def import_file_confirm(request: ConfirmImportRequest,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Confirm the episode split and create Series + Episodes."""
    user = get_request_user(http_request)
    owner_user_id = user["id"] if user else None
    try:
        result = await asyncio.to_thread(
            pipeline.create_series_from_import,
            request.title,
            "",
            request.episodes,
            request.description,
            import_id=request.import_id,
            owner_user_id=owner_user_id,
        )
        if user:
            platform = getattr(http_request.app.state, "platform_service", None)
            if platform:
                series_data = result.get("series", {})
                if series_data.get("id"):
                    try:
                        platform.record_project_owner(user_id=user["id"], product="studio", project_id=series_data["id"])
                    except Exception as e:
                        logger.warning(f"Failed to record series owner binding: {e}")
                for ep in result.get("episodes", []):
                    if ep.get("id"):
                        try:
                            platform.record_project_owner(user_id=user["id"], product="studio", project_id=ep["id"])
                        except Exception as e:
                            logger.warning(f"Failed to record episode owner binding: {e}")
        return signed_response(result, runtime=pipeline)
    except ImportPreviewUnavailable as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        logger.exception("Import confirm failed")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/series/import/{import_id}")
def import_file_status(import_id: str, pipeline: Any = Depends(get_pipeline)):
    try:
        return signed_response(pipeline.read_series_import(import_id), runtime=pipeline)
    except ImportPreviewUnavailable as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))


class EnvConfig(ProviderRoutingConfig):
    DASHSCOPE_API_KEY: Optional[str] = None
    ALIBABA_CLOUD_ACCESS_KEY_ID: Optional[str] = None
    ALIBABA_CLOUD_ACCESS_KEY_SECRET: Optional[str] = None
    OSS_BUCKET_NAME: Optional[str] = None
    OSS_ENDPOINT: Optional[str] = None
    OSS_BASE_PATH: Optional[str] = None
    OSS_ENABLE: bool = True
    KLING_ACCESS_KEY: Optional[str] = None
    KLING_SECRET_KEY: Optional[str] = None
    VIDU_API_KEY: Optional[str] = None
    MULEROUTER_API_KEY: Optional[str] = None
    MINIMAX_API_KEY: Optional[str] = None
    endpoint_overrides: Dict[str, str] = Field(default_factory=dict)


_MASK_CHAR = "\u2022"


def _normalize_provider_mode(value: Optional[str]) -> str:
    normalized = (value or "").strip().lower()
    if normalized in (ProviderBackend.DASHSCOPE.value, ProviderBackend.VENDOR.value):
        return normalized
    return ProviderBackend.DASHSCOPE.value


def get_user_config_path(user_data_dir: str | os.PathLike[str] | None = None) -> str:
    """
    Returns the path to the user config file.
    - Development mode: Uses .env in project root
    - Packaged app mode: Uses ~/.lumen-x/config.json
    """
    from ...utils import get_user_data_dir
    if user_data_dir is not None:
        return os.path.join(str(Path(user_data_dir).expanduser()), "config.json")
    
    # Check if running in packaged mode (e.g., via environment variable or frozen check)
    is_packaged = os.getenv("LUMEN_X_PACKAGED", "false").lower() == "true" or getattr(sys, 'frozen', False)
    
    if is_packaged:
        # Use user home directory for packaged app
        config_dir = get_user_data_dir()
        os.makedirs(config_dir, exist_ok=True)
        return os.path.join(config_dir, "config.json")
    else:
        # Use .env in project root for development
        # Get absolute path to project root (api.py is in src/apps/comic_gen/)
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        return os.path.join(project_root, ".env")



_CONFIG_SAVE_LOCK = threading.RLock()


def _read_json_config(path: Path) -> dict[str, str]:
    if path.is_symlink():
        raise StorageError("Configuration file cannot be a symlink")
    config = read_json(path, dict)
    if not isinstance(config, dict):
        raise StorageError("Invalid configuration storage; original file preserved")
    return validate_environment(config)


def load_user_config(user_data_dir: str | os.PathLike[str] | None = None):
    """Read owned settings without publishing credentials into process state."""
    path = Path(get_user_config_path(user_data_dir=user_data_dir))
    if path.suffix == ".json":
        with _CONFIG_SAVE_LOCK:
            return _read_json_config(path)
    return validate_environment({key: value for key, value in dotenv_values(path).items() if value is not None})


def save_user_config(config_dict: dict, *, user_data_dir=None, remove_keys=()):
    """Prepare updates/removals together, then replace the configuration once.

    This lock serializes commands in this process, not independent services.
    The caller publishes its own runtime snapshot only after this save succeeds.
    """
    with _CONFIG_SAVE_LOCK:
        path = Path(get_user_config_path(user_data_dir=user_data_dir))
        if path.is_symlink():
            raise StorageError("Configuration file cannot be a symlink")
        if path.suffix == ".json":
            existing = _read_json_config(path)
            existing.update(config_dict)
            for key in remove_keys:
                existing.pop(key, None)
            atomic_write_json(path, existing)
            return

        # Let the existing dotenv implementation preserve quoting, multiline
        # values and comments in a private stage, never in the active file.
        from dotenv import unset_key
        try:
            original = path.read_text(encoding="utf-8") if path.exists() else ""
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=".lumenx-config-", dir=path.parent) as stage_dir:
                stage = Path(stage_dir) / "settings.env"
                stage.write_text(original, encoding="utf-8")
                for key, value in config_dict.items():
                    set_key(str(stage), key, value)
                for key in remove_keys:
                    unset_key(str(stage), key)
                replacement = stage.read_text(encoding="utf-8")
            atomic_write_text(path, replacement)
        except (OSError, UnicodeError) as exc:
            raise StorageError("Cannot prepare configuration replacement") from exc


def remove_user_config_keys(keys: list, *, user_data_dir=None):
    """Removes keys from the persisted config file."""
    if keys:
        save_user_config({}, user_data_dir=user_data_dir, remove_keys=keys)


@router.get("/config/info", dependencies=[Depends(require_platform_config_admin)])
def get_config_info(request: Request):
    user_data_dir = request.app.state.user_data_dir
    """Returns information about the current config storage mode."""
    config_path = get_user_config_path(user_data_dir=user_data_dir)
    is_packaged = os.getenv("LUMEN_X_PACKAGED", "false").lower() == "true" or getattr(sys, 'frozen', False)
    return {
        "mode": "packaged" if user_data_dir is not None or is_packaged else "development",
        "config_path": config_path,
        "config_exists": os.path.exists(config_path)
    }


@router.post("/config/env", dependencies=[Depends(require_platform_config_admin)])
def update_env_config(config: EnvConfig, request: Request):
    user_data_dir = request.app.state.user_data_dir
    """Updates environment configuration and saves to config file."""
    try:
        raw_config = config.model_dump(exclude_unset=True)

        # Extract endpoint_overrides and flatten into config_dict
        endpoint_overrides = raw_config.pop("endpoint_overrides", {})

        # Filter out None values and serialize enum values as plain strings.
        config_dict: Dict[str, str] = {}
        for key, value in raw_config.items():
            if value is None:
                continue
            if isinstance(value, bool):
                # Booleans (e.g. OSS_ENABLE) persist as "true"/"false" strings so
                # they round-trip through os.environ and the .env/config.json store.
                config_dict[key] = "true" if value else "false"
            elif isinstance(value, ProviderBackend):
                config_dict[key] = value.value
            else:
                config_dict[key] = value

        # Secret masking guard: GET /config/env returns secrets masked with the
        # bullet sentinel. If the frontend re-submits an unchanged secret it will
        # still contain bullets — skip it so we don't overwrite the real stored
        # key with the mask. Only genuinely edited (bullet-free) values persist.
        for field in list(config_dict.keys()):
            if field in SECRET_FIELDS and _MASK_CHAR in str(config_dict[field]):
                config_dict.pop(field, None)

        # Process endpoint overrides: validate keys against known providers
        from ...utils.endpoints import PROVIDER_DEFAULTS
        allowed_keys = {f"{p}_BASE_URL" for p in PROVIDER_DEFAULTS}
        keys_to_remove = []
        for env_key, value in endpoint_overrides.items():
            if env_key not in allowed_keys:
                logger.warning(f"Ignoring unknown endpoint key: {env_key}")
                continue
            if value and value.strip():
                config_dict[env_key] = value.strip()
            else:
                keys_to_remove.append(env_key)

        for value in config_dict.values():
            try:
                value.encode("utf-8")
            except UnicodeError as exc:
                raise HTTPException(status_code=422, detail="Configuration must contain valid UTF-8 text") from exc
            if "\0" in value:
                raise HTTPException(status_code=422, detail="Configuration cannot contain null characters")

        with _provider_runtime_lock(request.app):
            request.app.state.runtime_environment.update(
                config_dict, remove_keys=keys_to_remove,
                persist=lambda updates, removals: save_user_config(
                    updates, user_data_dir=user_data_dir, remove_keys=removals,
                ),
            )
            _refresh_managed_provider_recovery_runtime(request.app)

        config_path = get_user_config_path(user_data_dir=user_data_dir)
        return {"status": "success", "message": f"Configuration saved to {config_path}"}
    except (StorageError, HTTPException):
        raise
    except Exception as e:
        logger.exception("Failed to save environment configuration")
        raise HTTPException(status_code=500, detail=str(e))


class TestKeyRequest(BaseModel):
    provider: str = "dashscope"
    api_key: Optional[str] = None
    base_url: Optional[str] = None


@router.post("/config/test-key", dependencies=[Depends(require_platform_config_admin)])
def test_api_key(payload: TestKeyRequest, request: Request):
    """Test validity of a provider API key against the provider's API.

    If api_key is omitted or masked (contains bullet sentinel), resolves the
    currently configured runtime environment key.
    """
    provider = (payload.provider or "dashscope").strip().lower()
    env = request.app.state.runtime_environment.snapshot() if hasattr(request.app.state, "runtime_environment") else os.environ

    if provider == "dashscope":
        candidate_key = (payload.api_key or "").strip()
        if not candidate_key or _MASK_CHAR in candidate_key or "*" in candidate_key:
            candidate_key = (env.get("DASHSCOPE_API_KEY", "") or "").strip()

        if not candidate_key:
            return {
                "success": False,
                "message": "未检测到 API Key，请先输入密钥或保存后再测试",
            }

        base_url = (payload.base_url or "").strip()
        if not base_url:
            base_url = (env.get("DASHSCOPE_BASE_URL", "") or "").strip() or "https://dashscope.aliyuncs.com"

        clean_base = base_url.rstrip("/")
        if clean_base.endswith("/compatible-mode/v1") or clean_base.endswith("/v1"):
            endpoint = clean_base
        else:
            endpoint = f"{clean_base}/compatible-mode/v1"

        try:
            from openai import (
                OpenAI,
                AuthenticationError,
                PermissionDeniedError,
                RateLimitError,
                APIConnectionError,
                APITimeoutError,
                NotFoundError,
            )
        except ImportError:
            return {
                "success": False,
                "message": "openai 依赖库未安装，无法执行测试验证",
            }

        client = OpenAI(api_key=candidate_key, base_url=endpoint, timeout=12.0, max_retries=0)
        start_t = time.time()
        test_model = "qwen-plus"
        try:
            client.chat.completions.create(
                model=test_model,
                messages=[{"role": "user", "content": "ping"}],
                max_tokens=1,
            )
            latency = int((time.time() - start_t) * 1000)
            return {
                "success": True,
                "message": f"连接成功！通义千问模型 ({test_model}) 响应正常",
                "latency_ms": latency,
                "details": {"model": test_model, "endpoint": endpoint},
            }
        except NotFoundError:
            try:
                client.models.list()
                latency = int((time.time() - start_t) * 1000)
                return {
                    "success": True,
                    "message": "密钥有效！已连接端点并获取模型列表",
                    "latency_ms": latency,
                    "details": {"endpoint": endpoint},
                }
            except Exception as e:
                return {
                    "success": False,
                    "message": f"模型 ({test_model}) 不可用且无法列出模型。若使用第三方代理，请确认 Base URL 与支持的模型。\n详情: {str(e)}",
                }
        except AuthenticationError as e:
            err_msg = getattr(e, "message", str(e))
            return {
                "success": False,
                "message": f"密钥认证失败 (401 Unauthorized)：请检查 API Key 是否完整正确，避免混淆 RAM 访问控制的 AccessKey。\n详情: {err_msg}",
            }
        except PermissionDeniedError as e:
            err_msg = getattr(e, "message", str(e))
            return {
                "success": False,
                "message": f"访问受限 (403 Forbidden)：该 Key 没有对应模型的调用权限或已被禁用。\n详情: {err_msg}",
            }
        except RateLimitError as e:
            err_msg = getattr(e, "message", str(e))
            return {
                "success": False,
                "message": f"请求受限或额度不足 (429)：账户 Token 额度可能已耗尽，请前往阿里云百炼控制台查看。\n详情: {err_msg}",
            }
        except (APIConnectionError, APITimeoutError) as e:
            return {
                "success": False,
                "message": f"网络连接超时或无法连接到端点 ({endpoint})。请检查网络连接或确认 Base URL 是否可达。\n详情: {str(e)}",
            }
        except Exception as e:
            detail = str(e)
            lowered = detail.lower()
            if "overdue-payment" in lowered or "access denied" in lowered:
                return {
                    "success": False,
                    "message": (
                        "DashScope 账户欠费或余额不足（Access denied / overdue-payment）："
                        "请为平台阿里云百炼账户充值，或更换有余额且已开通通义千问模型的 DASHSCOPE_API_KEY 后重试。\n"
                        f"详情: {detail}"
                    ),
                }
            return {
                "success": False,
                "message": f"验证异常：{detail}",
            }

    elif provider == "minimax":
        candidate_key = (payload.api_key or "").strip()
        if not candidate_key or _MASK_CHAR in candidate_key or "*" in candidate_key:
            candidate_key = (env.get("MINIMAX_API_KEY", "") or "").strip()

        if not candidate_key:
            return {
                "success": False,
                "message": "未检测到 MiniMax API Key，请先输入密钥或保存后再测试",
            }

        # 判断是否为 M Plan 订阅 Key (sk-cp-)
        is_subscription_key = candidate_key.startswith("sk-cp-")

        # 确定候选 API 端点列表
        user_base = (payload.base_url or "").strip() or (env.get("MINIMAX_BASE_URL", "") or "").strip()
        if user_base:
            candidate_bases = [user_base]
        elif is_subscription_key:
            # M Plan 订阅 Key 优先走国内站点 api.minimaxi.com，备选国际站点 api.minimax.io
            candidate_bases = ["https://api.minimaxi.com", "https://api.minimax.io"]
        else:
            # 普通按量付费 Key 优先 api.minimaxi.chat，备选国内站点与国际站点
            candidate_bases = ["https://api.minimaxi.chat", "https://api.minimaxi.com", "https://api.minimax.io"]

        import requests
        start_t = time.time()
        last_status = None
        last_error = None
        last_endpoint = None

        for base in candidate_bases:
            endpoint = f"{base.rstrip('/')}/v1/models"
            last_endpoint = endpoint
            try:
                resp = requests.get(endpoint, headers={"Authorization": f"Bearer {candidate_key}"}, timeout=10.0)
                last_status = resp.status_code
                if resp.status_code == 200:
                    latency = int((time.time() - start_t) * 1000)
                    model_count = 0
                    try:
                        data = resp.json()
                        model_count = len(data.get("data") or [])
                    except Exception:
                        pass

                    plan_title = "MiniMax M Plan (sk-cp) 订阅套餐" if is_subscription_key else "MiniMax 开放平台"
                    msg = f"连接成功！{plan_title}响应正常"
                    if model_count > 0:
                        msg += f"（已就绪 {model_count} 个模型接口）"

                    return {
                        "success": True,
                        "message": msg,
                        "latency_ms": latency,
                        "details": {
                            "endpoint": endpoint,
                            "plan_type": "M Plan Subscription" if is_subscription_key else "Pay-as-you-go / Standard",
                            "model_count": model_count,
                        },
                    }
                elif resp.status_code in (401, 403):
                    last_error = f"HTTP {resp.status_code}"
                    continue
                else:
                    last_error = f"HTTP {resp.status_code}: {resp.text[:150]}"
                    continue
            except Exception as exc:
                last_error = f"网络请求异常: {str(exc)}"
                continue

        if last_status in (401, 403):
            if is_subscription_key:
                return {
                    "success": False,
                    "message": (
                        f"密钥认证失败 (HTTP {last_status})：已自动适配 MiniMax M Plan 订阅端点 ({', '.join(candidate_bases)})。\n"
                        "请确认：\n"
                        "1. 您的 M Plan Explore 订阅当前处于生效中；\n"
                        "2. 填写的 Key 与官网复制的订阅 Key (以 sk-cp- 开头) 完全一致；\n"
                        "3. 若您的账户属于特定专有集群，可在下方【高级 · API 端点】显式指定 Base URL。"
                    ),
                    "details": {"candidate_bases": candidate_bases, "key_prefix": candidate_key[:8] + "..."},
                }
            else:
                return {
                    "success": False,
                    "message": (
                        f"密钥认证失败 (HTTP {last_status})：请确认 MiniMax API Key 是否正确。\n"
                        "提示：MiniMax 订阅套餐（M Plan）与普通按量付费 API Key 不可互换。若您购买的是 M Plan 订阅套餐，请在控制台复制以 sk-cp- 开头的订阅 Key。"
                    ),
                    "details": {"candidate_bases": candidate_bases},
                }

        return {
            "success": False,
            "message": f"连接 MiniMax 端点失败：{last_error or '未知错误'}",
            "details": {"endpoint": last_endpoint, "candidate_bases": candidate_bases},
        }

    return {
        "success": False,
        "message": f"当前不支持对服务提供商 '{provider}' 进行自动连通性测试",
    }




@router.get("/projects/{script_id}")
def get_project(script_id: str,
    request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Retrieves a project by ID. When the project belongs to a
    Series, the response merges series-shared characters / scenes /
    props on top of the episode-local lists. Each item carries a
    `source` field ("episode" | "series" | "global") so the frontend can
    visually distinguish where the asset lives and route writes
    appropriately (per A2 design decision — shared writes default to
    the series side; local writes stay episode-side; the helper
    `_find_asset_with_source` in pipeline routes mutations correctly).

    Response model dropped from `Script` because the `source` field
    is a presentation-layer concern (never persisted, derived from
    container membership at read time)."""
    script, series, lib = pipeline.read_committed_project_view(script_id)
    if not script:
        raise HTTPException(status_code=404, detail="Project not found")
    user = get_request_user(request)
    platform = getattr(request.app.state, "platform_service", None)
    if platform is not None:
        if user and user.get("role") == "admin":
            pass
        else:
            user_id = user["id"] if user else None
            bound = platform.is_project_bound(user_id=user_id, product="studio", project_id=script_id) if (platform and user_id) else False
            if not user or (script.owner_user_id != user_id and not bound):
                raise HTTPException(status_code=404, detail="Project not found")

    payload = script.model_dump()
    # These versions describe the same detached capture as the merged assets.
    # A missing linked series is distinct from an unbound project or revision 0.
    payload["read_versions"] = {
        "project": script.revision,
        "series": {"id": script.series_id, "revision": series.revision if series else None}
        if script.series_id else None,
        "library": lib.revision,
    }

    # Episode-local entries always carry source="episode".
    for asset_list in (payload.get("characters", []),
                      payload.get("scenes", []),
                      payload.get("props", [])):
        for item in asset_list:
            item["source"] = "episode"

    # Merge series-shared assets on top (any id not already present
    # locally — episode-local overrides series). Without this step
    # the user "loses" characters when switching between episodes of
    # the same series, because the series shared pool isn't
    # reflected on each episode's response.
    if script.series_id:
        if series:
            ep_char_ids = {c.id for c in script.characters}
            ep_scene_ids = {s.id for s in script.scenes}
            ep_prop_ids = {p.id for p in script.props}
            for ch in series.characters:
                if ch.id not in ep_char_ids:
                    d = ch.model_dump()
                    d["source"] = "series"
                    payload["characters"].append(d)
            for sc in series.scenes:
                if sc.id not in ep_scene_ids:
                    d = sc.model_dump()
                    d["source"] = "series"
                    payload["scenes"].append(d)
            for pr in series.props:
                if pr.id not in ep_prop_ids:
                    d = pr.model_dump()
                    d["source"] = "series"
                    payload["props"].append(d)

    # Merge the project-independent global asset library underneath as
    # the lowest layer. Any id not already present from the episode or
    # series layers is appended with source="global" (read-time only —
    # never written back to projects.json). When the library is empty
    # this is a no-op and the response is byte-identical to before.
    if lib.characters or lib.scenes or lib.props:
        seen_char_ids = {c["id"] for c in payload["characters"]}
        seen_scene_ids = {s["id"] for s in payload["scenes"]}
        seen_prop_ids = {p["id"] for p in payload["props"]}
        for ch in lib.characters:
            if ch.id not in seen_char_ids:
                d = ch.model_dump()
                d["source"] = "global"
                payload["characters"].append(d)
        for sc in lib.scenes:
            if sc.id not in seen_scene_ids:
                d = sc.model_dump()
                d["source"] = "global"
                payload["scenes"].append(d)
        for pr in lib.props:
            if pr.id not in seen_prop_ids:
                d = pr.model_dump()
                d["source"] = "global"
                payload["props"].append(d)
    payload["merged_video_freshness"] = pipeline.merge_video_freshness(script)
    return signed_response(payload, pipeline=pipeline, runtime=pipeline)



@router.delete("/projects/{script_id}")
def delete_project(script_id: str,
    request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Deletes a project by ID. WARNING: This permanently removes the project from backend storage."""
    check_project_access(script_id, request, pipeline)
    deleted = pipeline.delete_project(script_id)
    return {"status": "deleted", "id": script_id, "title": deleted.title}


# ─────────────────────────────────────────────────────────────────────
# R2V v2 Phase 4 — Cross-episode asset reconcile
# ─────────────────────────────────────────────────────────────────────
def _name_match_confidence(local_name: str, series_name: str) -> int:
    """0-100 simple confidence score.
    Phase 4 v1: exact match = 100, substring match = 75, none = 0.
    Future: embedding-based semantic similarity on `description`."""
    a, b = (local_name or "").strip().lower(), (series_name or "").strip().lower()
    if not a or not b:
        return 0
    if a == b:
        return 100
    if a in b or b in a:
        return 75
    return 0


@router.get("/projects/{script_id}/reconcile/suggestions")
def reconcile_suggestions(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Compute match suggestions for the current episode's just-extracted
    entities vs the parent series's shared asset library.

    Returned shape:
    {
      "characters": [
        { local_id, local_name, suggested_series_id|null, suggested_series_name|null, confidence }
      ],
      "scenes": [...],
      "props": [...],
    }
    Frontend uses this to render the ReconcileModal after script parse.
    """
    script, series, _ = pipeline.read_committed_project_view(script_id)
    if not script:
        raise HTTPException(status_code=404, detail="Project not found")
    if not script.series_id:
        # Standalone projects have no series library to reconcile against
        return {"characters": [], "scenes": [], "props": []}
    if not series:
        return {"characters": [], "scenes": [], "props": []}

    def best_match(local_name: str, pool: list, key: str = "name"):
        best_id, best_name, best_conf = None, None, 0
        for item in pool:
            sname = getattr(item, key, "") if hasattr(item, key) else item.get(key, "")
            conf = _name_match_confidence(local_name, sname)
            if conf > best_conf:
                best_id, best_name, best_conf = item.id if hasattr(item, "id") else item.get("id"), sname, conf
        return best_id, best_name, best_conf

    def build(local_pool, series_pool):
        result = []
        for local in local_pool:
            sid, sname, conf = best_match(local.name, series_pool)
            result.append({
                "local_id": local.id,
                "local_name": local.name,
                "suggested_series_id": sid if conf > 0 else None,
                "suggested_series_name": sname if conf > 0 else None,
                "confidence": conf,
            })
        return result

    return {
        "characters": build(script.characters, series.characters),
        "scenes": build(script.scenes, series.scenes),
        "props": build(script.props, series.props),
    }


class ReconcileAction(BaseModel):
    local_id: str
    action: str  # "merge_into_series" | "create_new_in_series" | "skip"
    target_series_id: Optional[str] = None


class ApplyReconcileRequest(BaseModel):
    characters: List[ReconcileAction] = Field(default_factory=list)
    scenes: List[ReconcileAction] = Field(default_factory=list)
    props: List[ReconcileAction] = Field(default_factory=list)


@router.post("/projects/{script_id}/reconcile/apply")
def reconcile_apply(script_id: str, request: ApplyReconcileRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Apply user-confirmed reconcile decisions.
    - merge_into_series: drop the local episode entity, replace all
      frame references with target_series_id (the series-shared asset).
    - create_new_in_series: promote the local entity to series scope.
    - skip: no-op (keep local-only).
    """
    script = pipeline.get_script(script_id)
    if not script:
        raise HTTPException(status_code=404, detail="Project not found")
    if not script.series_id:
        raise HTTPException(status_code=400, detail="Project not in a series")
    series = pipeline.get_series(script.series_id)
    if not series:
        raise HTTPException(status_code=404, detail="Series not found")

    script = pipeline.reconcile_project_assets(script_id, request.model_dump())
    return signed_response(script, runtime=pipeline)


# ─────────────────────────────────────────────────────────────────────
# R2V v2 Phase 3 — "Previously on..." (上回书说到)
# ─────────────────────────────────────────────────────────────────────
def _prev_text_revision(prev_text: str) -> str:
    from .pipeline import project_text_revision

    return project_text_revision(prev_text)


@router.get("/projects/{script_id}/previous_episode")
def get_previous_episode_summary(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Return previous-episode raw snippet + AI summary cache state for
    the "Previously on..." right rail in the Script step.

    Response shape:
        {
          "has_previous": bool,
          "previous_episode_id": str | null,
          "previous_episode_title": str | null,
          "raw_snippet": str  (last ~600 chars of previous original_text),
          "ai_summary": str | null  (cached summary if fresh),
          "ai_summary_stale": bool  (true when prev text changed since cache),
        }
    """
    from .pipeline import ProjectContextError

    try:
        script, series, prev = pipeline.read_previous_episode_context(script_id)
    except ProjectContextError as exc:
        raise HTTPException(status_code=404 if exc.not_found else 400, detail=str(exc)) from exc

    if not script.series_id or not series:
        return {
            "has_previous": False,
            "previous_episode_id": None,
            "previous_episode_title": None,
            "raw_snippet": "",
            "ai_summary": None,
            "ai_summary_stale": False,
        }

    try:
        idx = series.episode_ids.index(script_id)
    except ValueError:
        idx = -1
    prev_id = series.episode_ids[idx - 1] if idx > 0 else None
    if idx <= 0 or not prev or not (prev.original_text or "").strip():
        return {
            "has_previous": False,
            "previous_episode_id": prev_id,
            "previous_episode_title": prev.title if prev else None,
            "raw_snippet": "",
            "ai_summary": None,
            "ai_summary_stale": False,
        }

    raw_snippet = (prev.original_text or "")[-800:]
    current_rev = _prev_text_revision(prev.original_text or "")
    is_stale = (
        script.last_episode_summary_cache is not None
        and script.last_episode_summary_revision != current_rev
    )
    # R2V v2 P2-a — last frames of previous episode for Storyboard
    # cross-step reference. We surface the *last 4 frames* with their
    # selected video / T2I image so authors composing this episode's
    # opening shots can see what the previous episode ended on.
    last_frames = []
    for f in (prev.frames or [])[-4:]:
        thumb_url = None
        # Prefer the selected video's poster/url, fall back to T2I image
        if getattr(f, "video_url", None):
            thumb_url = f.video_url
        elif getattr(f, "rendered_image_url", None):
            thumb_url = f.rendered_image_url
        elif getattr(f, "image_url", None):
            thumb_url = f.image_url
        elif getattr(f, "t2i_image_urls", None):
            urls = f.t2i_image_urls
            if urls:
                idx = getattr(f, "t2i_selected_index", 0) or 0
                idx = max(0, min(idx, len(urls) - 1))
                thumb_url = urls[idx]
        last_frames.append({
            "id": f.id,
            "action_description": (f.action_description or "")[:120],
            "thumbnail_url": thumb_url,
            "video_url": getattr(f, "video_url", None),
        })
    return {
        "has_previous": True,
        "previous_episode_id": prev_id,
        "previous_episode_title": prev.title,
        "raw_snippet": raw_snippet,
        "ai_summary": script.last_episode_summary_cache,
        "ai_summary_stale": is_stale,
        "last_frames": last_frames,
    }


@router.post("/projects/{script_id}/previous_episode/summary")
def generate_previous_episode_summary(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """On-demand AI summary of the previous episode (qwen3.6-plus).
    Per Q7-followup design: this is *user-triggered*, not auto, to
    respect LLM quota and user intent. Result is cached on the current
    episode's Script record with a revision marker for invalidation.
    """
    from .pipeline import ProjectContextError, ProjectGenerationError

    try:
        return pipeline.generate_previous_episode_summary(script_id)
    except ProjectContextError as exc:
        raise HTTPException(status_code=404 if exc.not_found else 400, detail=str(exc)) from exc
    except ProjectGenerationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/series/{series_id}/characters/{character_id}/appearances")
def get_character_appearances(series_id: str, character_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """R2V v2 P1-c — Cross-episode character appearance summary.
    Used by Script step's @mention helper popover. Returns chronological
    list of episodes where the character appears + per-episode frame
    count + aggregated 'last seen' info."""
    series, episodes = pipeline.read_committed_series_view(series_id)
    if not series:
        raise HTTPException(status_code=404, detail="Series not found")
    episode_by_id = {episode.id: episode for episode in episodes}
    char = next((c for c in series.characters if c.id == character_id), None)
    if not char:
        # Try as episode-local character — maybe id is from any episode
        for ep_id in series.episode_ids:
            ep = episode_by_id.get(ep_id)
            if ep:
                local = next((c for c in ep.characters if c.id == character_id), None)
                if local:
                    char = local
                    break
    if not char:
        raise HTTPException(status_code=404, detail="Character not found in series scope")
    appearances = []
    total_frames = 0
    for ep_id in series.episode_ids:
        ep = episode_by_id.get(ep_id)
        if not ep:
            continue
        count = sum(1 for f in ep.frames if character_id in (f.character_ids or []))
        if count > 0:
            appearances.append({
                "episode_id": ep_id,
                "episode_number": ep.episode_number,
                "episode_title": ep.title,
                "frame_count": count,
            })
            total_frames += count
    return {
        "character": {
            "id": char.id,
            "name": char.name,
            "persona": char.persona,
            "description": char.description,
        },
        "appearances": appearances,
        "total_frames": total_frames,
    }


# R2V v2 P2-b — "Next episode hook" prediction (forward-looking).
@router.get("/projects/{script_id}/next_hook")
def get_next_episode_hook(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Return cached hook prediction state for the Script step's
    'Hook for next' panel. Always returns the current revision marker
    so the frontend can decide if a refresh is warranted."""
    try:
        script = pipeline.read_committed_script(script_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Project not found")
    current_text = script.original_text or ""
    current_rev = _prev_text_revision(current_text)
    is_stale = (
        script.next_hook_cache is not None
        and script.next_hook_revision != current_rev
    )
    return {
        "has_text": bool(current_text.strip()),
        "hook": script.next_hook_cache,
        "stale": is_stale,
    }


@router.post("/projects/{script_id}/next_hook")
def generate_next_episode_hook(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """On-demand AI prediction of the next-episode opening hook based
    on THIS episode's ending. User-triggered (no auto-generate to
    respect LLM quota)."""
    from .pipeline import ProjectContextError, ProjectGenerationError

    try:
        return pipeline.generate_next_episode_hook(script_id)
    except ProjectContextError as exc:
        raise HTTPException(status_code=404 if exc.not_found else 400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ProjectGenerationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.put("/projects/{script_id}/next_hook")
def update_next_episode_hook(script_id: str, payload: dict,
    pipeline: Any = Depends(get_pipeline),
):
    """Manually edit / clear the next-hook cache."""
    try:
        return pipeline.update_next_episode_hook(script_id, payload.get("hook"))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/projects/{script_id}/sync_descriptions", response_model=Script)
def sync_descriptions(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """
    Syncs entity descriptions from Script module to Assets module.
    
    This endpoint forces a refresh of the project data, ensuring that any
    description changes made in the Script module are reflected in Assets.
    
    Note: This only syncs descriptions; generated images/videos are preserved.
    """
    try:
        updated_script = pipeline.sync_descriptions_from_script_entities(script_id)
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class AddCharacterRequest(BaseModel):
    name: str
    description: str

@router.post("/projects/{script_id}/characters", response_model=Script)
def add_character(script_id: str, request: AddCharacterRequest,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Adds a new character."""
    check_project_access(script_id, http_request, pipeline)
    try:
        updated_script = pipeline.add_character(script_id, request.name, request.description)
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class RenameCharacterRequest(BaseModel):
    name: StrictStr
    expected_revision: StrictInt


@router.patch("/projects/{script_id}/characters/{char_id}", response_model=Script)
def rename_character(script_id: str, char_id: str, request: RenameCharacterRequest,
                     http_request: Request, pipeline: Any = Depends(get_pipeline)):
    check_project_access(script_id, http_request, pipeline)
    try:
        return signed_response(pipeline.rename_character(
            script_id, char_id, request.name, expected_revision=request.expected_revision,
        ), runtime=pipeline)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/projects/{script_id}/characters/{char_id}", response_model=Script)
def delete_character(script_id: str, char_id: str, http_request: Request,
                     pipeline: Any = Depends(get_pipeline)):
    check_project_access(script_id, http_request, pipeline)
    try:
        return signed_response(pipeline.delete_character(script_id, char_id), runtime=pipeline)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

class AddSceneRequest(BaseModel):
    name: str
    description: str

@router.post("/projects/{script_id}/scenes", response_model=Script)
def add_scene(script_id: str, request: AddSceneRequest,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Adds a new scene."""
    check_project_access(script_id, http_request, pipeline)
    try:
        updated_script = pipeline.add_scene(script_id, request.name, request.description)
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/projects/{script_id}/scenes/{scene_id}", response_model=Script)
def delete_scene(script_id: str, scene_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Deletes a scene."""
    try:
        updated_script = pipeline.delete_scene(script_id, scene_id)
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class UpdateStyleRequest(BaseModel):
    style_preset: str
    style_prompt: Optional[str] = None


@router.patch("/projects/{script_id}/style", response_model=Script)
def update_project_style(script_id: str, request: UpdateStyleRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Updates the global style settings for a project."""
    try:
        updated_script = pipeline.update_project_style(
            script_id,
            request.style_preset,
            request.style_prompt
        )
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise _setting_http_error(e) from e
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{script_id}/generate_assets", response_model=Script)
def generate_assets(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Generate the batch and report the command's committed result."""
    from .pipeline import CommandValidationError, ProjectContextError, ProjectGenerationError
    require_legacy_batch_asset_billing(pipeline, script_id)
    try:
        updated_script = pipeline.generate_assets(script_id)
        return signed_response(updated_script, runtime=pipeline)
    except CommandValidationError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ProjectContextError as e:
        raise HTTPException(status_code=404 if e.not_found else 422, detail=str(e))
    except ProjectGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



class GenerateMotionRefRequest(BaseModel):
    """Request model for generating Motion Reference videos."""
    asset_id: str
    asset_type: str  # 'full_body' | 'head_shot' for characters; 'scene' | 'prop' for scenes and props
    prompt: Optional[str] = None
    audio_url: Optional[str] = None  # Driving audio for lip-sync
    duration: int = Field(5, ge=1, strict=True)
    batch_size: int = Field(1, ge=1, strict=True)
    client_request_id: Optional[str] = Field(None, strict=True)


class MotionReferenceRequest(BaseModel):
    """Strict public command; the old compatible entrance remains separate."""

    model_config = {"extra": "forbid"}

    asset_id: str
    asset_type: Literal["full_body", "head_shot", "scene", "prop"]
    prompt: Optional[str] = None
    audio_url: Optional[str] = None
    duration: int = Field(5, ge=1, strict=True)
    batch_size: int = Field(1, ge=1, strict=True)
    client_request_id: StrictStr
    expected_target: StrictStr = Field(..., pattern=r"^[0-9a-f]{64}$")

    @field_validator("client_request_id")
    @classmethod
    def _client_request_id(cls, value: str) -> str:
        return validate_client_request_id(value)


@router.get("/projects/{script_id}/motion_ref_requests")
def read_motion_ref_eligibility(
    script_id: str, asset_id: str, asset_type: Literal["full_body", "head_shot", "scene", "prop"],
    batch_size: int = Query(1, ge=1), has_audio: bool = False,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Read the actual selected owner and one opaque author precondition."""
    from .pipeline import CommandValidationError, ProjectContextError

    try:
        result = active_pipeline.motion_reference_service.preflight(
            script_id, asset_id, asset_type, batch_size=batch_size, has_audio=has_audio,
        )
    except CommandValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ProjectContextError as exc:
        raise HTTPException(status_code=404 if exc.not_found else 422, detail=str(exc)) from exc
    except ValueError as exc:
        if str(exc) == "provider_recovery_runtime_missing":
            return JSONResponse(status_code=409, content={"code": "provider_recovery_unavailable"})
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return JSONResponse(content=result, headers={"Cache-Control": "no-store"})


@router.post("/projects/{script_id}/motion_ref_requests")
def create_motion_ref_request(
    script_id: str, request: MotionReferenceRequest, background_tasks: BackgroundTasks,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Admit a durable original request; ineligibility never invokes legacy."""
    from .pipeline import CommandValidationError, ProjectContextError

    try:
        admitted = active_pipeline.motion_reference_service.admit(
            script_id, request.model_dump(exclude={"client_request_id", "expected_target"}),
            request.client_request_id, expected_target=request.expected_target,
        )
    except MotionReferenceAdmissionRejected as exc:
        content = {
            "code": exc.code, "accepted": False, "client_request_id": exc.client_request_id,
            "detail": "The command was not accepted. Review the current asset before a new action.",
        }
        if exc.reason is not None:
            content["reason"] = exc.reason
        return JSONResponse(status_code=exc.status_code, content=content)
    except CommandValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ProjectContextError as exc:
        raise HTTPException(status_code=404 if exc.not_found else 422, detail=str(exc)) from exc
    except ValueError as exc:
        if str(exc) == "provider_recovery_runtime_missing":
            return JSONResponse(status_code=409, content={"code": "provider_recovery_unavailable"})
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if admitted is None:
        raise RuntimeError("Strict motion admission cannot select the legacy entrance")
    for task_id in admitted.new_task_ids:
        background_tasks.add_task(active_pipeline.process_durable_motion_ref_task, script_id, task_id)
    result = active_pipeline.motion_reference_service.read_request(script_id, request.client_request_id)
    return signed_response({**result, "replayed": admitted.replayed}, runtime=active_pipeline)


@router.post("/projects/{script_id}/assets/generate_motion_ref")
def generate_motion_ref(
    script_id: str,
    request: GenerateMotionRefRequest,
    background_tasks: BackgroundTasks,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Generates a Motion Reference video for an asset (Character Full Body/Headshot, Scene, or Prop)."""
    from .pipeline import CommandValidationError, ProjectContextError

    try:
        admitted = active_pipeline.motion_reference_service.admit(
            script_id, request.model_dump(exclude={"client_request_id"}), request.client_request_id,
        )
        if admitted is not None:
            for task_id in admitted.new_task_ids:
                background_tasks.add_task(active_pipeline.process_durable_motion_ref_task, script_id, task_id)
            return signed_response({
                **admitted.script.model_dump(), "_task_id": admitted.task_id,
                "_client_request_id": admitted.client_request_id, "_replayed": admitted.replayed,
                "_reason": admitted.reason,
            }, runtime=active_pipeline)
        script, task_id = active_pipeline.create_motion_ref_task(
            script_id=script_id,
            asset_id=request.asset_id,
            asset_type=request.asset_type,
            prompt=request.prompt,
            audio_url=request.audio_url,
            duration=request.duration,
            batch_size=request.batch_size
        )
        
        # Add background processing
        background_tasks.add_task(active_pipeline.process_motion_ref_task, script_id, task_id)
        
        # Return script with task_id for frontend polling
        response_data = script.model_dump() if hasattr(script, 'model_dump') else script.dict()
        response_data["_task_id"] = task_id
        return signed_response(response_data, runtime=active_pipeline)

    except CommandValidationError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ProjectContextError as e:
        raise HTTPException(status_code=404 if e.not_found else 422, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageConflictError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/projects/{script_id}/motion_ref_requests/{client_request_id}")
def read_motion_ref_request(script_id: str, client_request_id: str,
                            active_pipeline: Any = Depends(get_pipeline)):
    """Read the original local receipt, never provider query/fetch or dispatch."""
    try:
        result = active_pipeline.motion_reference_service.read_request(script_id, client_request_id)
    except ValueError:
        result = None
    if result is None:
        raise HTTPException(status_code=404, detail="Motion reference request not found")
    return signed_response(result, runtime=active_pipeline)


# === STORYBOARD DRAMATIZATION v2 ===

class AnalyzeToStoryboardRequest(BaseModel):
    """Request to analyze script text into storyboard frames."""
    text: str


@router.post("/projects/{script_id}/storyboard/analyze")
def analyze_to_storyboard(script_id: str, request: AnalyzeToStoryboardRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """
    Analyzes script text and generates storyboard frames using AI (Prompt B).
    Replaces existing frames with newly generated ones.
    """
    from .pipeline import ProjectGenerationError
    from .llm import PolishError

    try:
        updated_script = pipeline.analyze_text_to_frames(script_id, request.text)
        return signed_response(updated_script, runtime=pipeline)
    except PolishError as e:
        raise HTTPException(status_code=502, detail=_polish_error_response(e)) from e
    except ProjectGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        logger.error(f"Error in analyze_to_storyboard: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class RefinePromptRequest(BaseModel):
    """Request to refine a frame's prompt using AI."""
    frame_id: str
    raw_prompt: str
    assets: list = []  # List of asset references
    feedback: str = Field("", max_length=2000)  # User feedback for iterative refinement


@router.post("/projects/{script_id}/storyboard/refine_prompt")
def refine_storyboard_prompt(script_id: str, request: RefinePromptRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """
    Refines a raw prompt into bilingual (CN/EN) prompts using AI (Prompt C).
    Returns the refined prompts and optionally updates the frame.

    SYNC handler — pipeline.refine_frame_prompt() does a blocking LLM call.
    Declared `def` (not `async def`) so FastAPI runs it on the threadpool
    and the event loop stays free for concurrent GETs.
    """
    from .pipeline import ProjectGenerationError
    from .llm import PolishError

    try:
        result = pipeline.refine_frame_prompt(
            script_id,
            request.frame_id,
            request.raw_prompt,
            request.assets,
            request.feedback,
        )
        return result
    except PolishError as e:
        raise HTTPException(status_code=502, detail=_polish_error_response(e)) from e
    except ProjectGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        logger.error(f"Error in refine_storyboard_prompt: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{script_id}/frames/{frame_id}/refine")
def refine_single_frame(script_id: str, frame_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Phase 2: Refine a single coarse frame into a rich frame with structured fields."""
    from .pipeline import ProjectGenerationError
    from .llm import PolishError

    try:
        frame = pipeline.refine_frame(script_id, frame_id)
        if not frame:
            raise HTTPException(status_code=500, detail="Refine returned no result")
        return frame.model_dump() if hasattr(frame, 'model_dump') else frame.dict()
    except PolishError as e:
        raise HTTPException(status_code=502, detail=_polish_error_response(e)) from e
    except ProjectGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        logger.error(f"Error in refine_single_frame: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{script_id}/frames/{frame_id}/compute_route", response_model=RouteDecision)
def preview_compute_route(
    script_id: str,
    frame_id: str,
    request: ShotRoutingRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Return a read-only compute route and cost estimate for one storyboard frame."""

    try:
        script = pipeline.read_committed_script(script_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Script not found") from exc
    if not any(frame.id == frame_id for frame in script.frames):
        raise HTTPException(status_code=404, detail="Storyboard frame not found")
    return default_compute_route_resolver().resolve(request)


class UpdateComputeBudgetRequest(BaseModel):
    """Set or clear the persisted Studio project route-admission ceiling."""

    budget_cny: Optional[float] = Field(default=None, ge=0)
    expected_revision: StrictInt = Field(..., ge=0)


@router.get("/projects/{script_id}/compute_budget")
def get_compute_budget(
    script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    try:
        script = pipeline.read_committed_script(script_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Script not found") from exc
    return {
        "project_id": script_id,
        "budget_cny": getattr(script, "compute_budget_cny", None),
        "revision": script.revision,
    }


@router.put("/projects/{script_id}/compute_budget", response_model=Script)
def update_compute_budget(
    script_id: str,
    request: UpdateComputeBudgetRequest,
    pipeline: Any = Depends(get_pipeline),
):
    try:
        updated_script = pipeline.update_compute_budget(
            script_id,
            request.budget_cny,
            expected_revision=request.expected_revision,
        )
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as exc:
        if str(exc) == "Script not found":
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except StorageConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except StorageError:
        raise


@router.post(
    "/projects/{script_id}/frames/{frame_id}/compute_route/admission",
    response_model=RouteAdmissionDecision,
)
def admit_compute_route(
    script_id: str,
    frame_id: str,
    request: RouteAdmissionRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Run a read-only route/model/budget preflight before generation."""

    try:
        script = pipeline.read_committed_script(script_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Script not found") from exc
    if not any(frame.id == frame_id for frame in script.frames):
        raise HTTPException(status_code=404, detail="Storyboard frame not found")
    try:
        decision = default_compute_route_resolver().admit(request)
        project_budget = getattr(script, "compute_budget_cny", None)
        if project_budget is not None and decision.estimated_total_cny > project_budget:
            raise RouteResolutionError(
                "project_budget_exceeded",
                f"estimated_total_cny={decision.estimated_total_cny:.2f} exceeds project_budget_cny={project_budget:.2f}",
            )
        return decision
    except RouteResolutionError as exc:
        raise HTTPException(status_code=422, detail={"code": exc.code, "message": str(exc)}) from exc


@router.post("/projects/{script_id}/storyboard/refine_batch")
def refine_storyboard_batch(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Phase 2: Batch refine all coarse frames. Streams SSE events."""
    from fastapi.responses import StreamingResponse

    try:
        pipeline.read_committed_script(script_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Script not found") from exc

    def event_stream():
        for event_type, data in pipeline.refine_batch_generator(script_id):
            yield f"event: {event_type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/projects/{script_id}/generate_storyboard", response_model=Script)
def generate_storyboard(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Triggers storyboard generation."""
    from .pipeline import CommandValidationError, ProjectContextError, ProjectGenerationError

    try:
        updated_script = pipeline.generate_storyboard(script_id)
        return signed_response(updated_script, runtime=pipeline)
    except CommandValidationError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ProjectContextError as e:
        raise HTTPException(status_code=404 if e.not_found else 422, detail=str(e))
    except ProjectGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



@router.post("/projects/{script_id}/generate_video", response_model=Script)
def generate_video(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Legacy script-wide video generation is unsupported; use video tasks."""
    try:
        updated_script = pipeline.generate_video(script_id)
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except NotImplementedError as e:
        raise HTTPException(status_code=501, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



@router.post("/projects/{script_id}/generate_audio", response_model=Script)
def generate_audio(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Legacy compatibility route for dialogue audio batch generation."""
    from .pipeline import ProjectContextError
    try:
        updated_script = pipeline.generate_audio(script_id)
        return signed_response(updated_script, runtime=pipeline)
    except ProjectContextError as e:
        raise HTTPException(status_code=404 if e.not_found else 422, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



StrictFiniteFloat = Annotated[float, Field(strict=True, allow_inf_nan=False)]
VideoTaskBatchSize = Annotated[StrictInt, Field(ge=1, le=6)]


class CreateVideoTaskRequest(BaseModel):
    image_url: StrictStr
    prompt: StrictStr
    frame_id: Optional[StrictStr] = None
    duration: StrictInt = 5
    seed: Optional[StrictInt] = None
    resolution: StrictStr = "720p"
    generate_audio: StrictBool = False
    audio_url: Optional[StrictStr] = None
    prompt_extend: StrictBool = True
    negative_prompt: Optional[StrictStr] = None
    batch_size: VideoTaskBatchSize = 1
    model: StrictStr = "wan2.6-i2v"
    shot_type: StrictStr = "single"  # 'single' or 'multi' (only for wan2.6-i2v)
    generation_mode: Literal["i2v", "r2v"] = "i2v"  # 'i2v' (image-to-video) or 'r2v' (reference-to-video)
    reference_video_urls: List[StrictStr] = Field(default_factory=list)  # Reference video URLs for R2V (max 3)
    # Kling params
    mode: Optional[StrictStr] = None
    sound: Optional[StrictStr] = None
    cfg_scale: Optional[StrictFiniteFloat] = None
    # Vidu params
    vidu_audio: Optional[StrictBool] = None
    movement_amplitude: Optional[StrictStr] = None
    # HappyHorse params
    reference_image_urls: List[StrictStr] = Field(default_factory=list)  # Reference URLs for HH R2V (max 9)
    ratio: Optional[StrictStr] = None  # Aspect ratio for HH T2V/R2V
    # Watermark toggle (wan / kling / vidu / pixverse / happyhorse video).
    # None = leave to provider default; True/False = explicit user choice.
    watermark: Optional[StrictBool] = None
    # Source tab in the Storyboard R2V workbench. Distinct from
    # generation_mode (backend dispatcher hint) — used by the candidates
    # panel to group takes per UI tab on refresh.
    workbench_tab: Optional[Literal["t2i_i2v", "direct_r2v"]] = None


def process_video_task(active_pipeline: Any, script_id: str, task_id: str, endpoint: Optional[str] = None, access_token: Optional[str] = None, *, require_managed_endpoint: bool = False):
    """Background task to generate video.

    The pipeline method has its own try/except that flips status to
    "failed" on errors during generation. This outer wrapper is a
    belt-and-suspenders writeback for exceptions that escape *before*
    that inner handler armed (e.g. `get_script` raising, persistence
    layer crashing). Without it the task would stay forever-`pending`
    and the UI would show an eternal spinner.
    """
    try:
        kwargs = {}
        if endpoint is not None:
            kwargs["endpoint"] = endpoint
        if access_token is not None:
            kwargs["access_token"] = access_token
        if require_managed_endpoint:
            kwargs["require_managed_endpoint"] = True
        active_pipeline.process_video_task(script_id, task_id, **kwargs)
    except StorageError:
        raise
    except Exception as e:
        logger.exception(f"Error processing video task {task_id}")
        try:
            active_pipeline.mark_video_task_failed(
                script_id, task_id, f"Background error: {e}"
            )
        except StorageError:
            raise
        except Exception:
            logger.exception(
                f"Could not mark video task {task_id} as failed after wrapper exception"
            )


class AnnotateVideoTaskRequest(BaseModel):
    """User-review annotations on a video task ("抽卡 review").
    Both fields optional so the same endpoint covers star-only,
    label-only, or both. `clear_label=True` explicitly removes
    the label (None on its own means "don't change")."""
    is_starred: Optional[bool] = None
    label: Optional[str] = None
    clear_label: bool = False


@router.patch("/projects/{script_id}/video_tasks/{task_id}/annotate", response_model=VideoTask)
def annotate_video_task(script_id: str, task_id: str, request: AnnotateVideoTaskRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Set the user's star + label on a video task. Used by Storyboard's
    candidates panel for shortlist marking (multi-select) and short
    free-text notes (≤20 chars, truncated server-side)."""
    task = pipeline.annotate_video_task(
        script_id,
        task_id,
        is_starred=request.is_starred,
        label=request.label,
        clear_label=request.clear_label,
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Video task not found")
    return signed_response(task, runtime=pipeline)


class UpdateFrameWorkbenchRequest(BaseModel):
    """Storyboard R2V workbench state writeback. Every field optional;
    only what the caller passes gets updated. The server clamps lists
    and indices to safe ranges; rejects unknown enum values."""
    workbench_tab_mode: Optional[str] = None  # 't2i_i2v' | 'direct_r2v'
    t2i_image_urls: Optional[List[str]] = None  # full ordered history, server caps at 10 FIFO
    t2i_selected_index: Optional[int] = None  # active首帧 index, clamped to range
    workbench_generate_count: Optional[int] = None  # batch size, clamped to [1, 6]
    last_frame_url: Optional[StrictStr] = None  # managed local closing-frame image; null/blank clears


@router.patch("/projects/{script_id}/frames/{frame_id}/workbench", response_model=StoryboardFrame)
def update_frame_workbench(
    script_id: str, frame_id: str, request: UpdateFrameWorkbenchRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Persist Storyboard R2V workbench state onto a frame so it
    survives refresh and cross-device opens. Previously this state
    lived only in React component state and got lost on reload."""
    try:
        update_kwargs = {
            "workbench_tab_mode": request.workbench_tab_mode,
            "t2i_image_urls": request.t2i_image_urls,
            "t2i_selected_index": request.t2i_selected_index,
            "workbench_generate_count": request.workbench_generate_count,
        }
        if "last_frame_url" in request.model_fields_set:
            update_kwargs["last_frame_url"] = request.last_frame_url
        frame = pipeline.update_frame_workbench(
            script_id,
            frame_id,
            **update_kwargs,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if frame is None:
        raise HTTPException(status_code=404, detail="Script or frame not found")
    return signed_response(frame, runtime=pipeline)


@router.post("/projects/{script_id}/video_tasks/{task_id}/cancel", response_model=VideoTask)
def cancel_video_task(script_id: str, task_id: str,
    request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Cancel locally only when provider work is proven unsubmitted."""
    try:
        current = pipeline.read_committed_script(script_id)
    except ValueError:
        current = None
    task = next((item for item in current.video_tasks if item.id == task_id), None) if current else None
    queues = (getattr(request.app.state, name, None) for name in ("h3_queue", "h3_staging_queue"))
    if any(queue is not None and task_id in queue.task_ids() for queue in queues):
        check_project_access(script_id, request, pipeline)
        raise HTTPException(status_code=409, detail="此镜头由 H3 批次管理，不能通过旧入口单独取消")
    if task is not None and task.provider_execution is not None:
        try:
            cancelled = pipeline.cancel_provider_video_task(script_id, task_id)
        except StorageConflictError as exc:
            if str(exc) != "provider_cancel_unconfirmed":
                raise
            return JSONResponse(status_code=409, content={
                "code": "provider_cancel_unconfirmed",
                "detail": "Provider work may already be submitted; local cancellation cannot be confirmed.",
            })
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return signed_response(cancelled, runtime=pipeline)
    ok = pipeline.mark_video_task_failed(script_id, task_id, "Canceled by user")
    if not ok:
        try:
            current = pipeline.read_committed_script(script_id)
        except ValueError:
            current = None
        task = next((item for item in current.video_tasks if item.id == task_id), None) if current else None
        if task is not None and task.status == "needs_confirmation":
            raise HTTPException(status_code=409, detail="Video result is unconfirmed; local cancellation cannot confirm provider failure")
        raise HTTPException(
            status_code=404,
            detail="Video task not found or already completed",
        )
    try:
        script = pipeline.read_committed_script(script_id)
    except ValueError:
        script = None
    task = next(
        (t for t in (script.video_tasks if script else []) if t.id == task_id),
        None,
    )
    if not task:
        raise HTTPException(status_code=404, detail="Video task not found")
    return signed_response(task, runtime=pipeline)


class ProviderVideoTaskRequest(BaseModel):
    """Preserve raw generation field presence until receipt lookup completes."""

    model_config = {"extra": "allow"}

    client_request_id: StrictStr
    batch_size: StrictInt = Field(1, ge=1, le=6)
    compute_route: RouteAdmissionRequest | None = None

    @field_validator("client_request_id")
    @classmethod
    def _client_request_id(cls, value: str) -> str:
        return validate_client_request_id(value)


class ProviderVideoAdmissionResponse(BaseModel):
    client_request_id: str
    replayed: bool
    task_ids: List[str]
    tasks: List[VideoTask]
    reason: Optional[str] = None


class ProviderVideoContinueRequest(BaseModel):
    model_config = {"extra": "forbid"}

    expected_attempt_id: StrictStr = Field(..., min_length=1, max_length=128)
    expected_fingerprint: StrictStr = Field(..., pattern=r"^[0-9a-f]{64}$")


def _validate_provider_route_admission(
    pipeline: Any,
    script_id: str,
    raw: dict[str, Any],
    admission: RouteAdmissionRequest,
    batch_size: int,
) -> None:
    """Bind an optional canonical route admission to the persisted Studio frame."""

    try:
        script = pipeline.read_committed_script(script_id)
    except ValueError as exc:
        raise RouteResolutionError("script_not_found", "Script not found") from exc
    frame_id = raw.get("frame_id")
    frame = next((candidate for candidate in script.frames if candidate.id == frame_id), None)
    if frame is None:
        raise RouteResolutionError("route_frame_owner_required", "Storyboard frame not found")

    routing = admission.routing
    if admission.batch_size != batch_size:
        raise RouteResolutionError(
            "route_batch_size_mismatch",
            f"route batch_size={admission.batch_size} expected request batch_size={batch_size}",
        )
    frame_tags = {
        "stage": getattr(frame.stage, "value", frame.stage),
        "shot_type": getattr(frame.shot_type, "value", frame.shot_type),
        "urgency": getattr(frame.urgency, "value", frame.urgency),
    }
    requested_tags = {
        "stage": routing.stage.value,
        "shot_type": routing.shot_type.value,
        "urgency": routing.urgency.value,
    }
    mismatches = [
        f"{field}={requested_tags[field]!r} expected {frame_tags[field]!r}"
        for field in frame_tags
        if requested_tags[field] != frame_tags[field]
    ]
    if mismatches:
        raise RouteResolutionError("route_frame_tag_mismatch", "; ".join(mismatches))

    duration = raw.get("duration")
    if duration is not None:
        try:
            duration_matches = float(duration) == routing.duration_sec
        except (TypeError, ValueError):
            duration_matches = False
        if not duration_matches:
            raise RouteResolutionError(
                "route_duration_mismatch",
                f"duration_sec={routing.duration_sec!r} expected request duration={duration!r}",
            )

    dialogue_structured = getattr(frame, "dialogue_structured", None)
    structured_line = (
        dialogue_structured.get("line") if isinstance(dialogue_structured, dict)
        else getattr(dialogue_structured, "line", None)
    )
    expected_has_dialogue = bool(structured_line or getattr(frame, "dialogue", None))
    expected_has_audio = bool(getattr(frame, "audio_url", None))
    expected_closeup_or_hero = routing.shot_type.value in {"emotion_closeup", "hero_cover"}
    if routing.has_dialogue != expected_has_dialogue or routing.has_audio != expected_has_audio:
        raise RouteResolutionError(
            "route_frame_media_mismatch",
            "route dialogue/audio flags do not match the persisted frame",
        )
    if routing.closeup_or_hero != expected_closeup_or_hero:
        raise RouteResolutionError(
            "route_shot_shape_mismatch",
            "route closeup_or_hero flag does not match shot_type",
        )

    runtime_model = raw.get("model") or raw.get("model_id")
    if not isinstance(runtime_model, str) or not runtime_model:
        raise RouteResolutionError("provider_model_required", "Provider model is required")
    request_with_runtime = admission.model_copy(update={"requested_runtime_model": runtime_model})
    decision = default_compute_route_resolver().admit(request_with_runtime)
    project_budget = getattr(script, "compute_budget_cny", None)
    if project_budget is not None and decision.estimated_total_cny > project_budget:
        raise RouteResolutionError(
            "project_budget_exceeded",
            f"estimated_total_cny={decision.estimated_total_cny:.2f} exceeds project_budget_cny={project_budget:.2f}",
        )
    request_resolution = raw.get("resolution")
    route_resolution = decision.route.resolution
    if request_resolution is not None and route_resolution is not None:
        if str(request_resolution).lower() != route_resolution.lower():
            raise RouteResolutionError(
                "route_runtime_resolution_mismatch",
                f"runtime_resolution={request_resolution!r} expected {route_resolution!r}",
            )


@router.post("/projects/{script_id}/motion_ref_requests/{client_request_id}/recover")
def recover_motion_ref_request(
    script_id: str, client_request_id: str, request: ProviderVideoContinueRequest,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Explicit query/fetch/local repair of an original paid motion attempt."""
    try:
        result = active_pipeline.motion_reference_service.recover(
            script_id, client_request_id, **request.model_dump(),
        )
    except StorageConflictError as exc:
        for code in ("motion_reference_recover_not_allowed", "provider_operation_running"):
            if str(exc) == code:
                return JSONResponse(status_code=409, content={"code": code, "detail": code})
        raise
    except ValueError as exc:
        if str(exc) in {"Script not found", "Video task not found", "Motion reference request not found"}:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        code = "provider_recovery_unavailable" if str(exc) == "provider_recovery_runtime_missing" else "motion_reference_recover_not_allowed"
        return JSONResponse(status_code=409, content={"code": code, "detail": "The original motion operation is unavailable."})
    return signed_response(result, runtime=active_pipeline)


@router.post("/projects/{script_id}/provider_video_tasks/{task_id}/continue", response_model=VideoTask)
def continue_provider_video_task(
    script_id: str, task_id: str, request: ProviderVideoContinueRequest,
    active_pipeline: Any = Depends(get_pipeline),
):
    try:
        task = active_pipeline.continue_accepted_provider_video_task(
            script_id, task_id, **request.model_dump(),
        )
    except StorageConflictError as exc:
        for code in ("provider_continue_not_allowed", "provider_operation_running"):
            if str(exc) == code:
                return JSONResponse(status_code=409, content={"code": code, "detail": code})
        raise
    except ValueError as exc:
        if str(exc) in {"Script not found", "Video task not found"}:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if str(exc) == "provider_recovery_runtime_missing":
            return JSONResponse(status_code=409, content={
                "code": "provider_recovery_unavailable", "detail": "The original provider runtime is unavailable.",
            })
        return JSONResponse(status_code=409, content={
            "code": "provider_continue_not_allowed", "detail": "The original submission can no longer be confirmed.",
        })
    return signed_response(task, runtime=active_pipeline)


@router.post("/projects/{script_id}/provider_video_tasks", response_model=ProviderVideoAdmissionResponse)
def create_provider_video_tasks(
    script_id: str,
    request: ProviderVideoTaskRequest,
    background_tasks: BackgroundTasks,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Admit one durable paid action; replays never authorize another submit."""
    raw = request.model_dump(exclude_unset=True)
    raw.pop("client_request_id")
    raw.pop("batch_size", None)
    route_admission = request.compute_route
    raw.pop("compute_route", None)
    if route_admission is not None:
        try:
            _validate_provider_route_admission(active_pipeline, script_id, raw, route_admission, request.batch_size)
        except RouteResolutionError as exc:
            return JSONResponse(status_code=422, content={"code": exc.code, "detail": str(exc)})
    try:
        result = active_pipeline.admit_provider_video_tasks_with_receipt(
            script_id, raw,
            client_request_id=request.client_request_id,
            batch_size=request.batch_size,
        )
    except StorageConflictError as exc:
        for code in ("provider_request_conflict", "provider_request_receipt_invalid"):
            if str(exc) == code:
                return JSONResponse(status_code=409, content={"code": code, "detail": code})
        raise
    except ValueError as exc:
        if str(exc) == "Script not found":
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if str(exc) == "provider_recovery_runtime_missing":
            return JSONResponse(status_code=409, content={
                "code": "provider_recovery_unavailable",
                "detail": "The current provider configuration does not support this generation entry.",
            })
        return JSONResponse(status_code=422, content={
            "code": "provider_request_invalid",
            "detail": _public_exception_detail(
                exc, (
                    "provider_batch_size_invalid", "provider_request_batch_size_transport_field",
                    "provider_secret_unavailable", "Invalid credential",
                    "seedance_http_key_required", "seedance_cli_submission_unsafe",
                ),
                "Invalid provider video request; check the model, mode, parameters and references.",
            ),
        })

    tasks_by_id = {task.id: task for task in result.script.video_tasks}
    response = ProviderVideoAdmissionResponse(
        client_request_id=result.client_request_id,
        replayed=result.replayed,
        task_ids=list(result.task_ids),
        tasks=[tasks_by_id[task_id] for task_id in result.task_ids if task_id in tasks_by_id],
        reason=result.reason,
    )
    for task_id in result.new_task_ids:
        background_tasks.add_task(active_pipeline.submit_provider_video_task, script_id, task_id)
    return signed_response(response, runtime=active_pipeline)


def _xiangongyun_env(request: Request):
    runtime = getattr(request.app.state, "runtime_environment", None)
    return runtime.snapshot() if runtime is not None else os.environ


def _xiangongyun_token(request: Request) -> Optional[str]:
    platform = getattr(request.app.state, "platform_service", None)
    if platform is not None:
        actor = get_request_user(request)
        return platform.resolve_xiangongyun_token(actor) if actor else None
    env = _xiangongyun_env(request)
    return env.get("XIANGONGYUN_ACCESS_TOKEN") or env.get("XIANGONG_ACCESS_TOKEN")


def _xiangongyun_route(request, project_id, env):
    from ...models.xiangongyun_comfyui import batch_contract, pilot_instance, pilot_scope
    from ...models.xiangongyun_manager import XiangongyunManagerError

    if getattr(request.app.state, "platform_service", None) is None:
        return (*batch_contract(env), None)
    actor = get_request_user(request)
    actor_id = actor["id"] if actor else None
    instance = pilot_instance(env, actor_id, project_id)
    if not instance and pilot_scope(env, actor_id, project_id):
        raise XiangongyunManagerError("该测试项目的 H3 灰度已停用")
    return (*batch_contract(env, selected="comfyui" if instance else "legacy"), instance)


def _h3_actor_can_execute(platform, project, project_id, actor_id):
    return bool(actor_id and project and (project.owner_user_id == actor_id or platform.is_project_bound(
        user_id=actor_id, product="studio", project_id=project_id)))


def _configure_h3_queue(app, pipeline):
    from .xiangongyun_scheduler import H3Queue
    queue = H3Queue(Path(pipeline.data_dir) / ".h3-scheduler.sqlite3")
    app.state.h3_queue = queue

    def resolve(row):
        env = app.state.runtime_environment.snapshot()
        platform = getattr(app.state, "platform_service", None)
        if platform is None:
            if row.get("formal_48g"):
                return None, env
            return (env.get("XIANGONGYUN_ACCESS_TOKEN") or env.get("XIANGONG_ACCESS_TOKEN"), env)
        actor = row["actor"]
        cleanup = row.get("formal_48g") and (
            row["phase"] in {"checking", "releasing", "observing_release"}
            or row.get("release_status") in {"warm", "release_pending", "release_requested", "release_unconfirmed"}
        )
        if not cleanup:
            project = pipeline.read_committed_script(row["project_id"])
            if not _h3_actor_can_execute(platform, project, row["project_id"], actor):
                return None, env
        return platform.resolve_xiangongyun_token({"id": actor}), env

    queue.start(pipeline, resolve)


def _configure_offline_h3(app, pipeline, adapters):
    from .xiangongyun_scheduler import H3Queue

    root = Path(pipeline.data_dir).resolve()
    platform = getattr(app.state, "platform_service", None)
    if (root != app.state.data_dir or (root / ".h3-scheduler.sqlite3").exists() or platform is None or
            not all(callable(adapter) for adapter in (adapters.readonly, adapters.provider, adapters.comfy))):
        raise ValueError("Offline H3 requires isolated project storage, platform bindings and explicit adapters")
    queue = H3Queue(root / ".h3-staging.sqlite3", admission_only=True)
    app.state.offline_h3 = True
    app.state.h3_staging_queue = queue
    app.state.h3_staging_readonly = adapters.readonly

    def resolve(row):
        env = app.state.runtime_environment.snapshot()
        actor = row["actor"]
        project = pipeline.read_committed_script(row["project_id"])
        if not project or (project.owner_user_id != actor and not platform.is_project_bound(
                user_id=actor, product="studio", project_id=row["project_id"])):
            return None, env
        return platform.resolve_xiangongyun_token({"id": actor}), env

    queue.start_staging(pipeline, resolve, provider_factory=adapters.provider, comfy_factory=adapters.comfy)


def _h3_staging_scope(request, script_id, pipeline, *, env=None):
    from ...models.xiangongyun_comfyui import PREFIX

    if env is None:
        env = _xiangongyun_env(request)
    prefix = PREFIX + "STAGING_"
    actor = get_request_user(request)
    if not actor or actor.get("id") != env.get(prefix + "ACTOR") or script_id != env.get(prefix + "PROJECT"):
        raise HTTPException(status_code=404, detail="H3 预发布项目不可用")
    check_project_access(script_id, request, pipeline)
    return actor, env, prefix


@router.post("/projects/{script_id}/video_tasks", response_model=List[VideoTask])
def create_video_task(
    script_id: str,
    request: CreateVideoTaskRequest,
    background_tasks: BackgroundTasks,
    http_request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Creates new video generation tasks."""
    if getattr(http_request.app.state, "platform_service", None) is not None:
        check_project_access(script_id, http_request, active_pipeline)
    try:
        from ...models.xiangongyun import is_xiangongyun_model
        is_xiangongyun = is_xiangongyun_model(request.model)
        managed = is_xiangongyun and getattr(http_request.app.state, "platform_service", None) is not None
        xiangongyun_token: Optional[str] = None
        if managed or (is_xiangongyun and (getattr(http_request.app.state, "offline_h3", False)
                                         or not _xiangongyun_env(http_request).get("XIANGONGYUN_H3_ENDPOINT"))):
            raise HTTPException(status_code=422, detail="托管 H3 请从分镜的仙宫云批次入口加入算力队列")
        if is_xiangongyun:
            from ...models.xiangongyun_manager import (
                H3NativeContract, XiangongyunClient, XiangongyunManagerError, STARTING_STATES, STOPPED_STATES,
            )
            xiangongyun_token = _xiangongyun_token(http_request)
            env = _xiangongyun_env(http_request)
            platform = getattr(http_request.app.state, "platform_service", None)
            if platform is not None or not env.get("XIANGONGYUN_H3_ENDPOINT"):
                if not xiangongyun_token:
                    raise HTTPException(status_code=422, detail="未绑定仙宫云账号")
                try:
                    contract = H3NativeContract.from_env(env)
                except XiangongyunManagerError as exc:
                    raise HTTPException(status_code=422, detail=str(exc)) from exc
                base = env.get("XIANGONGYUN_OPEN_API_BASE")
                client = XiangongyunClient(xiangongyun_token, **({"open_api_base": base} if base else {}))
                try:
                    matches = any(contract.accepts(instance) and instance.get("status") in
                                  STARTING_STATES | STOPPED_STATES | {"running"} for instance in client.list_instances())
                except XiangongyunManagerError as exc:
                    raise HTTPException(status_code=502, detail="无法读取仙宫云实例") from exc
                if not matches:
                    raise HTTPException(status_code=422, detail="未找到匹配已验证原生 H3 合同的可用实例")

        tasks = []
        for _ in range(request.batch_size):
            script, task_id = active_pipeline.create_video_task(
                script_id=script_id,
                image_url=request.image_url,
                prompt=request.prompt,
                frame_id=request.frame_id,
                duration=request.duration,
                seed=request.seed,
                resolution=request.resolution,
                generate_audio=request.generate_audio,
                audio_url=request.audio_url,
                prompt_extend=request.prompt_extend,
                negative_prompt=request.negative_prompt,
                model=request.model,
                shot_type=request.shot_type,
                generation_mode=request.generation_mode,
                reference_video_urls=request.reference_video_urls,
                reference_image_urls=request.reference_image_urls,
                ratio=request.ratio,
                watermark=request.watermark,
                mode=request.mode,
                sound=request.sound,
                cfg_scale=request.cfg_scale,
                vidu_audio=request.vidu_audio,
                movement_amplitude=request.movement_amplitude,
                workbench_tab=request.workbench_tab,
            )

            # Find the created task object
            created_task = next((t for t in script.video_tasks if t.id == task_id), None)
            if created_task:
                tasks.append(created_task)

            # Add background processing
            process_kwargs = {}
            if xiangongyun_token is not None:
                process_kwargs["access_token"] = xiangongyun_token
            if managed:
                process_kwargs["require_managed_endpoint"] = True
            background_tasks.add_task(
                process_video_task,
                active_pipeline,
                script_id,
                task_id,
                **process_kwargs,
            )

        return signed_response(tasks, runtime=active_pipeline)

    except HTTPException:
        raise
    except ValueError as e:
        # Validation failures from pipeline.create_video_task (model⇄
        # mode⇄refs mismatch, missing references for R2V, etc.) are
        # the user's responsibility to fix — surface as 400 so the
        # frontend can show an inline error instead of treating it
        # as a server error.
        raise HTTPException(status_code=400, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        logger.exception("An error occurred")
        raise HTTPException(status_code=500, detail=str(e))


class XiangongyunBatchFrameItem(BaseModel):
    frame_id: StrictStr
    prompt: Optional[StrictStr] = None
    image_url: Optional[StrictStr] = None
    duration: int = 5
    resolution: str = "768p"
    generation_mode: str = "r2v"
    reference_image_urls: List[StrictStr] = Field(default_factory=list)


class XiangongyunBatchGenerateRequest(BaseModel):
    items: List[XiangongyunBatchFrameItem]
    instance_id: Optional[StrictStr] = None
    auto_shutdown: bool = True
    model: str = "xiangongyun-h3-r2v"
    client_request_id: Optional[StrictStr] = Field(default=None, min_length=1, max_length=128)
    formal_mode: Literal["personal"] | None = None
    auto_provision: bool = False

    def request_fingerprint(self):
        from .xiangongyun_scheduler import digest
        exclude = {"client_request_id"}
        if self.formal_mode is None:
            exclude.add("formal_mode")
        return digest(self.model_dump(exclude=exclude))


class XiangongyunBatchPreviewRequest(BaseModel):
    items: List[XiangongyunBatchFrameItem]
    instance_id: Optional[StrictStr] = None
    auto_shutdown: bool = True
    model: str = "xiangongyun-h3-r2v"
    formal_mode: Literal["personal"] | None = None
    auto_provision: bool = False
    regenerate_frame_ids: List[StrictStr] = Field(default_factory=list)


class XiangongyunShutdownRequest(BaseModel):
    instance_id: Optional[StrictStr] = None
    batch_id: Optional[StrictStr] = None


def _personal_h3_provision_offer(client, env, contract):
    """Build the explicit cost/stock offer shown before creating a personal H3 instance."""
    from ...models.xiangongyun_comfyui import personal_formal_48g_datacenters
    offer = {"available": False, "gpu_model": "NVIDIA GeForce RTX 4090 D 48G",
             "image_id": contract.image_id, "auto_shutdown": True}
    try:
        option = client.formal_48g_provision_offer(personal_formal_48g_datacenters(env))
    except Exception:
        offer["reason"] = "无法读取仙宫云 GPU 库存，暂时无法确认自动创建条件"
        return offer
    if not option:
        offer["reason"] = "开放机房暂无 RTX 4090 D 48G 库存，暂时无法自动创建实例"
        return offer
    try:
        from decimal import Decimal, InvalidOperation
        gpu_price = Decimal(str(option["price_per_hour"]))
        image_price = Decimal(str(client.get_image_price_per_hour(contract.image_id)))
        if (not gpu_price.is_finite() or gpu_price < 0
                or not image_price.is_finite() or image_price < 0):
            raise InvalidOperation
        total_price = gpu_price + image_price
    except Exception:
        offer["reason"] = "无法读取仙宫云镜像费用，暂时无法确认自动创建条件"
        return offer
    offer.update(option)
    offer["gpu_price_per_hour"] = float(gpu_price)
    offer["image_price_per_hour"] = float(image_price)
    offer["price_per_hour"] = float(total_price)
    try:
        balance = float(client.get_balance())
    except Exception:
        offer["reason"] = "无法读取仙宫云余额，暂时无法确认自动创建条件"
        return offer
    offer["balance"] = balance
    if balance <= 0 or Decimal(str(balance)) < total_price:
        offer["reason"] = (
            f"仙宫云余额不足以覆盖 1 小时实例费用（GPU ¥{float(gpu_price):.2f} + "
            f"镜像 ¥{float(image_price):.2f} = ¥{float(total_price):.2f}/小时，"
            f"当前 ¥{balance:.2f}），请先充值"
        )
        return offer
    offer["available"] = True
    return offer


def _provision_personal_h3_instance(queue, client, env, actor_id, script_id, batch_req, contract, fingerprint):
    """Create the confirmed personal instance once; never replay an uncertain provider write."""
    from ...models.xiangongyun_comfyui import personal_formal_48g_datacenters, personal_formal_48g_instance_allowed
    from ...models.xiangongyun_manager import H3ProvisionUncertain, XiangongyunManagerError
    from .xiangongyun_scheduler import H3QueueConflict, digest

    datacenters = personal_formal_48g_datacenters(env)

    def summarize(item, dc):
        return {
            "instance_id": item["id"],
            "datacenter_id": dc,
            "data_center_name": str(item.get("data_center_name") or ("浙江一区" if dc == 1 else f"机房 {dc}")),
            "price_per_hour": item.get("price_per_hour"),
            "gpu_model": str(item.get("gpu_model") or "NVIDIA GeForce RTX 4090 D 48G"),
        }

    def eligible(item):
        dc = client.formal_datacenter_id(item)
        if (dc not in datacenters or not personal_formal_48g_instance_allowed(env, item.get("id"))
                or not contract.accepts(item)):
            return None
        if not (client.is_formal_48g_instance(item, datacenter_id=dc)
                or client.is_formal_48g_stopped_instance(item, datacenter_id=dc)
                or client.is_formal_48g_starting_instance(item, datacenter_id=dc)):
            return None
        return dc

    try:
        instances = client.list_instances()
    except XiangongyunManagerError as exc:
        raise HTTPException(status_code=502, detail="无法读取仙宫云实例") from exc
    for item in instances:
        dc = eligible(item)
        if dc is not None:
            return summarize(item, dc)

    offer = _personal_h3_provision_offer(client, env, contract)
    if not offer.get("available"):
        raise HTTPException(status_code=422, detail=offer.get("reason") or "当前无法自动创建 H3 实例")

    key = digest({"actor": actor_id, "project": script_id, "key": batch_req.client_request_id})
    name = f"LumenX-H3-P-{key[:12]}"
    try:
        record, fresh = queue.provision_claim(key, fingerprint, name)
    except H3QueueConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    def observe_existing():
        try:
            items = client.list_instances()
        except Exception:
            return None
        for item in items:
            if str(item.get("name") or "") == record["name"]:
                dc = eligible(item)
                if dc is not None:
                    return item, dc
        return None

    def finish(record_fields, item, dc):
        updated = queue.provision_update(key, **record_fields)
        return summarize(item, dc) if item is not None else {
            "instance_id": updated["instance_id"], "datacenter_id": updated.get("datacenter_id", 1),
            "data_center_name": updated.get("data_center_name"), "price_per_hour": updated.get("price_per_hour"),
            "gpu_model": updated.get("gpu_model"),
        }

    if not fresh:
        if record.get("status") == "created" and record.get("instance_id"):
            return {
                "instance_id": record["instance_id"], "datacenter_id": record.get("datacenter_id", 1),
                "data_center_name": record.get("data_center_name"),
                "price_per_hour": record.get("price_per_hour"), "gpu_model": record.get("gpu_model"),
            }
        if record.get("status") == "failed":
            raise HTTPException(status_code=422, detail=record.get("error") or "上次创建 H3 实例失败，请重新提交")
        observed = observe_existing()
        if observed:
            item, dc = observed
            return finish({"status": "created", "instance_id": item["id"], "datacenter_id": dc}, item, dc)
        raise HTTPException(status_code=503, detail="H3 实例创建结果待确认，请刷新页面核对；不会重复创建实例")

    try:
        instance_id = client.deploy_instance(
            gpu_model=offer["gpu_model"], data_center_id=offer["data_center_id"],
            image_id=contract.image_id, name=name)
    except H3ProvisionUncertain as exc:
        observed = observe_existing()
        if observed:
            item, dc = observed
            return finish({"status": "created", "instance_id": item["id"], "datacenter_id": dc}, item, dc)
        queue.provision_update(key, status="uncertain", error=str(exc))
        raise HTTPException(status_code=503, detail="H3 实例创建结果待确认，请稍后刷新核对；不会重复创建实例") from exc
    except XiangongyunManagerError as exc:
        queue.provision_update(key, status="failed", error=str(exc))
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    updated = queue.provision_update(
        key, status="created", instance_id=instance_id,
        datacenter_id=offer["data_center_id"], data_center_name=offer["data_center_name"],
        price_per_hour=offer["price_per_hour"], gpu_model=offer["gpu_model"])
    return {
        "instance_id": instance_id, "datacenter_id": offer["data_center_id"],
        "data_center_name": offer["data_center_name"], "price_per_hour": offer["price_per_hour"],
        "gpu_model": offer["gpu_model"],
    }


def _formal_h3_status(request, script_id, pipeline, env, actor, *, personal=False, status=None):
    from ...models.xiangongyun_comfyui import (
        batch_contract, formal_48g_concurrency_limit, formal_48g_instances, personal_formal_48g_datacenters,
        personal_formal_48g_enabled, personal_formal_48g_instance_allowed,
    )
    from ...models.xiangongyun_manager import XiangongyunClient, XiangongyunManagerError
    from .xiangongyun_scheduler import digest, warm_idle_sec

    queue = request.app.state.h3_queue
    if status is None:
        active, blocked, active_batches = queue.formal_snapshot(script_id, actor, personal_only=personal)
    elif len(status) == 3:
        active, blocked, active_batches = status
    else:
        active, blocked = status
        active_batches = [active] if active else []
    capability = dict(formal_48g=True, protocol="comfyui", admission_open=False,
                      reservation_blocked=blocked, account_bound=False, contract_configured=False,
                      matching_instance=False, inference_ready=None, standalone=False,
                      warm_idle_sec=warm_idle_sec(env))
    verified = False
    instances = []
    if personal:
        capability["personal_formal_48g"] = True
    try:
        if personal:
            platform = request.app.state.platform_service
            project = pipeline.read_committed_script(script_id)
            if not personal_formal_48g_enabled(env, script_id) or not _h3_actor_can_execute(
                    platform, project, script_id, actor):
                raise XiangongyunManagerError("H3 48G 正式入口已停接或当前账号未获授权")
            pool = None
            limit = formal_48g_concurrency_limit(env, personal=True)
        else:
            pool = formal_48g_instances(env, actor, script_id)
            limit = formal_48g_concurrency_limit(env, instances=pool)
        capability["concurrency_limit"] = limit
        _, contract = batch_contract(env, selected="comfyui")
        capability["contract_configured"] = True
        token = _xiangongyun_token(request)
        capability["account_bound"] = bool(token)
        if not token:
            capability["formal_blocker_code"] = "credential_required"
            raise XiangongyunManagerError("未绑定仙宫云凭证")
        credential = digest(token)
        capacity_blocker = queue.formal_admission_blocker(
            actor=actor, credential=credential, personal=personal,
            instances=pool if not personal else None, limit=limit)
        capability["reservation_blocked"] = capacity_blocker is not None
        if capacity_blocker:
            capability["pilot_blocker"] = capacity_blocker
            verified = True
        else:
            base = env.get("XIANGONGYUN_OPEN_API_BASE")
            client = XiangongyunClient(token, **({"open_api_base": base} if base else {}))
            if personal:
                datacenters = personal_formal_48g_datacenters(env)
                candidates = []
                reserved_matches = 0
                image_mismatches = 0
                for item in client.list_instances():
                    dc = client.formal_datacenter_id(item)
                    if dc not in datacenters:
                        continue
                    running = client.is_formal_48g_instance(item, datacenter_id=dc)
                    stopped = client.is_formal_48g_stopped_instance(item, datacenter_id=dc)
                    if not (running or stopped):
                        continue
                    if not contract.accepts(item):
                        if item.get("image_id") != contract.image_id:
                            image_mismatches += 1
                        continue
                    if not personal_formal_48g_instance_allowed(env, item.get("id")):
                        reserved_matches += 1
                        continue
                    candidates.append((item, dc, running))
                stocked = (client.formal_48g_stocked_datacenters()
                           if any(not running for _, _, running in candidates) else {})
                instances = []
                for item, dc, running in sorted(candidates, key=lambda value: not value[2]):
                    if running:
                        name = str(item.get("data_center_name") or stocked.get(dc) or f"机房 {dc}")
                        instances.append({
                            "id": item["id"], "name": str(item.get("name") or item["id"]),
                            "gpu_model": str(item["gpu_model"]), "status": "running",
                            "data_center_id": dc, "data_center_name": name,
                            "available": queue.formal_instance_available(actor, credential, item["id"]),
                        })
                    elif dc in stocked:
                        instances.append({
                            "id": item["id"], "name": str(item.get("name") or item["id"]),
                            "gpu_model": str(item["gpu_model"]), "status": "shutdown",
                            "data_center_id": dc, "data_center_name": stocked[dc],
                            "available": queue.formal_instance_available(actor, credential, item["id"]),
                        })
                stopped_candidates = any(not running for _, _, running in candidates)
                if instances:
                    blocker = None
                elif stopped_candidates:
                    blocker = "兼容实例所在机房的 RTX 4090 D 48G 无可核实库存"
                elif reserved_matches and image_mismatches:
                    blocker = (f"账号下有 {reserved_matches} 台镜像匹配的实例已被 H3 正式/灰度入口保留，"
                               f"另有 {image_mismatches} 台实例镜像不匹配；请准备一台使用 H3 预装镜像的关机实例")
                elif reserved_matches:
                    blocker = (f"账号下有 {reserved_matches} 台镜像匹配的实例已被 H3 正式/灰度入口保留；"
                               "请另准备一台使用 H3 预装镜像的关机实例")
                elif image_mismatches:
                    blocker = "个人仙宫云账号的关机实例镜像不符合 H3 预装镜像要求；请使用相同预装镜像准备实例"
                else:
                    blocker = "个人仙宫云账号没有符合机房、镜像和硬件要求的已关机实例"
                if instances:
                    capability["personal_provisioning"] = {"available": False, "reason": "已有可用实例"}
                else:
                    provisioning = _personal_h3_provision_offer(client, env, contract)
                    capability["personal_provisioning"] = provisioning
                    if provisioning.get("available"):
                        blocker = "未检测到可用的 H3 48G 实例；确认费用后可创建实例并提交"
                    elif (blocker == "个人仙宫云账号没有符合机房、镜像和硬件要求的已关机实例"
                          and provisioning.get("reason")):
                        blocker = provisioning["reason"]
            else:
                available = queue.formal_available_instances(actor, credential, pool)
                if not available:
                    blocker = "H3 48G 实例池已满"
                else:
                    blocker = None
                    for instance_id in available:
                        blocker = queue.formal_blocker(client, contract, instance_id)
                        if blocker is None:
                            break
            capability.update(pilot_blocker=blocker, matching_instance=not blocker, admission_open=not blocker)
            verified = True
    except XiangongyunManagerError as exc:
        capability["pilot_blocker"] = str(exc)
    except Exception:
        capability["pilot_blocker"] = "无法只读核验 H3 48G 算力"
    return signed_response(dict(verified=verified, balance=None, instances=instances,
                                active_batch=active, active_batches=active_batches,
                                capability=capability), runtime=pipeline)


@router.get("/projects/{script_id}/xiangongyun/status")
def get_xiangongyun_server_status(
    script_id: str,
    request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    from ...models.xiangongyun_manager import XiangongyunClient, XiangongyunManagerError
    from ...models.xiangongyun_comfyui import ComfyH3Client
    from .xiangongyun_scheduler import digest
    if getattr(request.app.state, "offline_h3", False):
        actor, env, prefix = _h3_staging_scope(request, script_id, active_pipeline)
        from ...models.xiangongyun_comfyui import batch_contract

        bound = bool(_xiangongyun_token(request))
        try:
            batch_contract(env, selected="comfyui")
            configured = True
        except XiangongyunManagerError:
            configured = False
        active, blocked = request.app.state.h3_staging_queue.staging_status(script_id, actor["id"])
        return JSONResponse({
            "verified": bound, "balance": None, "instances": [], "active_batch": active,
            "active_batches": [active] if active else [],
            "capability": {
                "staging": True, "account_bound": bound, "contract_configured": configured,
                "matching_instance": False, "inference_ready": None, "standalone": False,
                "admission_open": env.get(prefix + "ENABLED") == "1", "reservation_blocked": blocked,
            },
        })
    check_project_access(script_id, request, active_pipeline)
    from ...models.xiangongyun_comfyui import PREFIX, formal_48g_scope, personal_formal_48g_enabled, personal_formal_48g_scope
    env = _xiangongyun_env(request)
    actor = get_request_user(request)
    actor_id = actor["id"] if actor else None
    if getattr(request.app.state, "platform_service", None) is not None:
        if formal_48g_scope(env, script_id):
            return _formal_h3_status(request, script_id, active_pipeline, env, actor_id)
        if actor_id and personal_formal_48g_scope(env, script_id):
            snapshot = request.app.state.h3_queue.formal_snapshot(script_id, actor_id, personal_only=True)
            if snapshot[0] or personal_formal_48g_enabled(env, script_id):
                return _formal_h3_status(request, script_id, active_pipeline, env, actor_id, personal=True, status=snapshot)
    token = _xiangongyun_token(request)
    standalone = getattr(request.app.state, "platform_service", None) is None and bool(env.get("XIANGONGYUN_H3_ENDPOINT"))
    try:
        protocol, contract, pilot = _xiangongyun_route(request, script_id, env)
    except XiangongyunManagerError:
        protocol = contract = pilot = None
    capability = {
        "account_bound": bool(token), "contract_configured": contract is not None,
        "matching_instance": False, "inference_ready": None, "standalone": standalone,
    }

    capability["protocol"] = protocol
    if protocol == "comfyui":
        capability["workflow_digest"] = digest(contract.profile["workflow"])
    if pilot:
        capability["pilot_instance"] = pilot
    active_batch = request.app.state.h3_queue.active(script_id, actor_id)
    active_batches = [active_batch] if active_batch else []
    if not token:
        return signed_response({
            "verified": False,
            "balance": None,
            "instances": [],
            "active_batch": active_batch, "active_batches": active_batches, "capability": capability,
        }, runtime=active_pipeline)

    try:
        base = _xiangongyun_env(request).get("XIANGONGYUN_OPEN_API_BASE")
        client = XiangongyunClient(token, **({"open_api_base": base} if base else {}))
        balance = client.get_balance()
        raw_instances = client.list_instances()
        from ...models.xiangongyun_manager import STARTING_STATES, STOPPED_STATES
        matching = [item for item in raw_instances if contract and contract.accepts(item)
                    and (not pilot or item["id"] == pilot)
                    and str(item.get("status") or "").lower() in STARTING_STATES | STOPPED_STATES | {"running"}]
        capability["matching_instance"] = bool(matching)
        if pilot:
            instance = matching[0] if matching else {}
            from ...models.xiangongyun_comfyui import PREFIX
            trial_48g = all(env.get(PREFIX + key) == "1" for key in ("PILOT_15S_ENABLED", "PILOT_48G_ENABLED"))
            capability["pilot_blocker"] = request.app.state.h3_queue.pilot_blocker(
                client, contract, pilot, instance, trial_48g=trial_48g)
        running = next((item for item in matching if str(item.get("status") or "").lower() == "running"), None)
        if running and contract:
            endpoint = contract.endpoint(running["id"])
            capability["inference_ready"] = (ComfyH3Client(endpoint, contract).ready() if protocol == "comfyui"
                                             else client.probe_native(endpoint, contract)[0])
        safe_instances = [
            {
                "id": str(item.get("id")),
                "name": str(item.get("name") or "H3 算力实例"),
                "gpu_model": str(item.get("gpu_model") or ""),
                "status": str(item.get("status") or "stopped"),
                "price_per_hour": item.get("price_per_hour"),
                "ip": item.get("public_ip") or item.get("ip"),
                "port": item.get("port"),
            }
            for item in matching
        ]
        return signed_response({
            "verified": True,
            "balance": balance,
            "instances": safe_instances,
            "active_batch": active_batch, "active_batches": active_batches, "capability": capability,
        }, runtime=active_pipeline)
    except Exception as exc:
        logger.warning(f"Failed to fetch Xiangongyun status: {exc}")
        return signed_response({
            "verified": False,
            "error": "Unable to read Xiangongyun management status",
            "balance": None,
            "instances": [],
            "active_batch": active_batch, "active_batches": active_batches, "capability": capability,
        }, runtime=active_pipeline)


@router.get("/projects/{script_id}/xiangongyun/batch/{batch_id}")
def get_xiangongyun_batch_status(
    script_id: str,
    batch_id: str,
    request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    if getattr(request.app.state, "offline_h3", False):
        actor, _, _ = _h3_staging_scope(request, script_id, active_pipeline)
        queue = request.app.state.h3_staging_queue
        row = queue.get(batch_id)
        if (not row or not row.get("admission_only") or row["phase"] == "admitting" or
                (row["project_id"], row["actor"]) != (script_id, actor["id"])):
            raise HTTPException(status_code=404, detail="Batch not found")
        return JSONResponse(queue.public(row))
    check_project_access(script_id, request, active_pipeline)
    queue = request.app.state.h3_queue
    row = queue.get(batch_id)
    actor = get_request_user(request)
    if (not row or row["project_id"] != script_id or
            (row.get("formal_48g") and (not actor or row["actor"] != actor["id"] or row["phase"] == "admitting"))):
        raise HTTPException(status_code=404, detail="Batch not found")
    batch = queue.public(row)
    if row.get("formal_48g"):
        batch["client_request_id"] = row["key"]
    return signed_response(batch, runtime=active_pipeline)


@router.post("/projects/{script_id}/xiangongyun/batch_generate")
def create_xiangongyun_batch(
    script_id: str,
    request: Request,
    batch_req: XiangongyunBatchGenerateRequest,
    active_pipeline: Any = Depends(get_pipeline),
):
    if getattr(request.app.state, "offline_h3", False):
        raise HTTPException(status_code=409, detail="H3 预发布仅使用隔离接纳入口")
    from ...models.xiangongyun_manager import MAX_BATCH_SIZE
    if not batch_req.items:
        raise HTTPException(status_code=400, detail="至少需要选择 1 个分镜进行生成")
    if len(batch_req.items) > MAX_BATCH_SIZE:
        raise HTTPException(status_code=400, detail=f"仙宫云单批次最多支持 {MAX_BATCH_SIZE} 个分镜视频，请分批提交")

    check_project_access(script_id, request, active_pipeline)
    script = active_pipeline.read_committed_script(script_id)
    from ...models.xiangongyun_comfyui import (
        PREFIX, batch_contract, formal_48g_instances,
        personal_formal_48g_enabled, personal_formal_48g_instance_allowed,
    )
    from ...models.xiangongyun_manager import XiangongyunManagerError
    from .xiangongyun_scheduler import H3QueueConflict

    env = _xiangongyun_env(request)
    actor = get_request_user(request)
    formal_instance = None
    formal_instances = None
    auto_provision = False
    personal = batch_req.formal_mode == "personal"
    platform = getattr(request.app.state, "platform_service", None)
    actor_id = actor["id"] if actor else None
    if platform is not None:
        queue = request.app.state.h3_queue
        try:
            replay = queue.formal_replay(script_id, actor_id, batch_req.client_request_id,
                                         batch_req.request_fingerprint())
            if replay:
                return _h3_admission_response(active_pipeline, queue, replay)
            if not personal:
                formal_instances = formal_48g_instances(env, actor_id, script_id)
                if formal_instances:
                    formal_instance = batch_req.instance_id or (
                        formal_instances[0] if len(formal_instances) == 1 else None)
        except (H3QueueConflict, XiangongyunManagerError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    if personal:
        if (platform is None or not personal_formal_48g_enabled(env, script_id)
                or not _h3_actor_can_execute(platform, script, script_id, actor_id)):
            raise HTTPException(status_code=409, detail="H3 48G 正式入口已停接或当前账号未获授权")
        if batch_req.instance_id:
            if not personal_formal_48g_instance_allowed(env, batch_req.instance_id):
                raise HTTPException(status_code=422, detail="请选择本人账号下可用的 H3 48G 实例")
            formal_instance = batch_req.instance_id
        elif batch_req.auto_provision:
            if not (batch_req.client_request_id or "").strip():
                raise HTTPException(status_code=422, detail="自动创建 H3 实例需要幂等键")
            auto_provision = True
        else:
            raise HTTPException(status_code=422, detail="请选择本人账号下可用的 H3 48G 实例，或确认自动创建实例")
    token = _xiangongyun_token(request)

    if not token:
        raise HTTPException(status_code=400, detail="未检测到仙宫云凭证，请先在平台设置中绑定仙宫云账号")

    if batch_req.model not in {"xiangongyun-h3-i2v", "xiangongyun-h3-r2v"}:
        raise HTTPException(status_code=422, detail="此批次仅支持仙宫云 H3 模型")
    try:
        if formal_instance or formal_instances or auto_provision:
            protocol, contract = batch_contract(env, selected="comfyui")
            return _admit_xiangongyun_batch(script_id, request, batch_req, active_pipeline, script, token,
                                           env, protocol, contract, formal_instance, formal_48g=True,
                                           formal_instances=formal_instances, auto_provision=auto_provision)
        protocol, contract, pilot = _xiangongyun_route(request, script_id, env)
    except XiangongyunManagerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if (env.get(PREFIX + "PILOT_15S_ENABLED") == "1" and
            script_id == env.get(PREFIX + "PILOT_PROJECT") and not pilot):
        raise HTTPException(status_code=409, detail="H3 15 秒测试项目不允许回退到旧入口")
    return _admit_xiangongyun_batch(script_id, request, batch_req, active_pipeline, script, token,
                                   env, protocol, contract, pilot)


def _h3_preview_normalize_image(active_pipeline, value):
    """Mirror admission's saved-media validation without persisting or uploading."""
    value = value.strip()
    if not value:
        return ""
    try:
        parsed = urlsplit(value)
    except ValueError as exc:
        raise ValueError("H3 参考图地址无效") from exc
    if parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username and not getattr(parsed, "pass" + "word"):
        return value
    if not parsed.scheme and not parsed.netloc and not parsed.query and not parsed.fragment:
        try:
            path = Path(active_pipeline._output_ref_path(value))
            if path.is_file():
                return path.relative_to(Path(active_pipeline.data_dir)).as_posix()
        except (ValueError, OSError):
            pass
    raise ValueError("H3 参考图不是可用的项目媒体或 HTTP 图片地址")


def _h3_preview_resolve_references(active_pipeline, script, frame, item, prompt):
    """Resolve the same explicit/tagged/selected references admission accepts."""
    ref_images = list(item.reference_image_urls)
    if ref_images:
        return ref_images

    def _selected_asset_url(asset_obj: Any, *container_names: str, fallback_attrs: tuple[str, ...] = ("image_url",)) -> Optional[str]:
        for cname in container_names:
            container = getattr(asset_obj, cname, None)
            if not container:
                continue
            variants = getattr(container, "variants", None) or getattr(container, "image_variants", None) or []
            sel_id = getattr(container, "selected_id", None) or getattr(container, "selected_image_id", None)
            if sel_id and variants:
                match_v = next((v for v in variants if getattr(v, "id", None) == sel_id and getattr(v, "url", None)), None)
                if match_v:
                    return match_v.url
            if variants and getattr(variants[0], "url", None):
                return variants[0].url
        for attr in fallback_attrs:
            val = getattr(asset_obj, attr, None)
            if val:
                return val
        return None

    def _lookup_entity_url(entity_name: str, kind: str = "") -> Optional[str]:
        for char in getattr(script, "characters", []) or []:
            if kind in {"", "character"} and getattr(char, "name", None) == entity_name:
                url = _selected_asset_url(
                    char,
                    "reference_sheet", "full_body", "full_body_asset", "head_shot", "headshot_asset",
                    fallback_attrs=("full_body_image_url", "image_url", "avatar_url"),
                )
                if url:
                    return url
        for scene in getattr(script, "scenes", []) or []:
            if kind in {"", "scene"} and getattr(scene, "name", None) == entity_name:
                url = _selected_asset_url(scene, "image_asset", fallback_attrs=("image_url",))
                if url:
                    return url
        for prop in getattr(script, "props", []) or []:
            if kind in {"", "prop"} and getattr(prop, "name", None) == entity_name:
                url = _selected_asset_url(prop, "image_asset", fallback_attrs=("image_url",))
                if url:
                    return url
        return None

    import re
    for m in re.finditer(r"\[(character\d+|scene|prop):([^\]]+)\]", prompt):
        slot, ename = m.groups()
        kind = "character" if slot.startswith("character") else slot
        url = _lookup_entity_url(ename, kind)
        if url and url not in ref_images:
            ref_images.append(url)
    if not ref_images:
        for char in getattr(script, "characters", []) or []:
            if char.name and f"[{char.name}]" in prompt:
                url = _lookup_entity_url(char.name)
                if url:
                    ref_images.append(url)
        for scene in getattr(script, "scenes", []) or []:
            if scene.name and f"[{scene.name}]" in prompt:
                url = _lookup_entity_url(scene.name)
                if url:
                    ref_images.append(url)
    if not ref_images:
        image_history = getattr(frame, "t2i_image_urls", None) or []
        selected_index = getattr(frame, "t2i_selected_index", 0)
        if image_history:
            try:
                selected_index = max(0, min(int(selected_index), len(image_history) - 1))
            except (TypeError, ValueError):
                selected_index = 0
            selected_image = image_history[selected_index]
        else:
            selected_image = None
        for candidate in (selected_image, getattr(frame, "rendered_image_url", None), frame.image_url):
            if candidate:
                ref_images.append(candidate)
                break
    return ref_images


@router.post("/projects/{script_id}/xiangongyun/batch_preview")
def preview_xiangongyun_batch(
    script_id: str,
    request: Request,
    batch_req: XiangongyunBatchPreviewRequest,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Read-only Studio H3 48G plan preview. Never reserves, boots or submits work."""
    if getattr(request.app.state, "offline_h3", False):
        raise HTTPException(status_code=409, detail="H3 预发布不支持此预检入口")
    check_project_access(script_id, request, active_pipeline)
    script = active_pipeline.read_committed_script(script_id)
    env = _xiangongyun_env(request)
    actor = get_request_user(request)
    actor_id = actor["id"] if actor else None
    platform = getattr(request.app.state, "platform_service", None)
    personal = batch_req.formal_mode == "personal"
    from ...models.xiangongyun_comfyui import (
        batch_contract, formal_48g_concurrency_limit, formal_48g_instances,
        personal_formal_48g_enabled, personal_formal_48g_instance_allowed,
        reference_bytes, reference_digest,
    )
    from ...models.xiangongyun_manager import XiangongyunManagerError
    from .prompt_assembly import enrich_prompt_with_dialogue
    from .xiangongyun_scheduler import digest

    blocking_reasons = []

    def add_reason(code, message):
        reason = {"code": code, "message": message}
        if reason not in blocking_reasons:
            blocking_reasons.append(reason)

    token = _xiangongyun_token(request)
    if not token:
        add_reason("credential_required", "未绑定仙宫云凭证")

    formal_pool = None
    limit = 1
    instance_id = batch_req.instance_id
    if personal:
        if platform is not None and not (
                personal_formal_48g_enabled(env, script_id)
                and _h3_actor_can_execute(platform, script, script_id, actor_id)):
            add_reason("personal_formal_not_enabled", "H3 48G 正式入口已停接或当前账号未获授权")
        try:
            limit = formal_48g_concurrency_limit(env, personal=True)
        except XiangongyunManagerError as exc:
            add_reason("invalid_concurrency", str(exc))
        if not instance_id and not batch_req.auto_provision:
            add_reason("instance_required", "请选择本人账号下可用的 H3 48G 实例")
        elif instance_id and not personal_formal_48g_instance_allowed(env, instance_id):
            add_reason("instance_not_allowed", "请选择本人账号下可用的 H3 48G 实例")
    else:
        if platform is None:
            add_reason("platform_required", "H3 48G 正式批次预检需要平台账号")
        else:
            try:
                formal_pool = formal_48g_instances(env, actor_id, script_id)
            except XiangongyunManagerError as exc:
                add_reason("formal_not_enabled", str(exc))
            if not formal_pool:
                add_reason("formal_not_configured", "H3 48G 正式批次未配置实例池")
            else:
                try:
                    limit = formal_48g_concurrency_limit(env, instances=formal_pool)
                except XiangongyunManagerError as exc:
                    add_reason("invalid_concurrency", str(exc))
                if instance_id and instance_id not in formal_pool:
                    add_reason("instance_not_allowed", "所选实例不在 H3 48G 实例池中")

    contract = None
    try:
        _, contract = batch_contract(env, selected="comfyui")
        if contract.profile.get("dimensions", {}).get("768p") != [1344, 768]:
            raise XiangongyunManagerError("H3 48G 合同规格必须为 1344×768")
    except XiangongyunManagerError as exc:
        add_reason("contract_not_configured", str(exc))

    if batch_req.model != "xiangongyun-h3-r2v":
        add_reason("model_not_r2v", "H3 48G 正式入口仅支持 R2V 模型")
    if not batch_req.auto_shutdown:
        add_reason("auto_shutdown_required", "H3 48G 正式入口需要自动释放")
    if not batch_req.items:
        add_reason("items_required", "至少需要选择 1 个分镜进行生成")
    elif len(batch_req.items) > 10:
        add_reason("too_many_items", "H3 48G 单批次最多支持 10 个分镜")

    frames = {frame.id: frame for frame in script.frames}
    queue = getattr(request.app.state, "h3_queue", None)
    active_batches = []
    if queue is not None and actor_id:
        try:
            _, _, active_batches = queue.formal_snapshot(script_id, actor_id, personal_only=personal)
        except Exception:
            active_batches = []

    def batch_in_flight(batch):
        if batch.get("status") not in {"completed", "failed", "cancelled"}:
            return True
        return batch.get("release_status") not in {"released", "not_started", "warm", "warm_reused"}

    occupied_frames = set()
    for batch in active_batches:
        if batch_in_flight(batch):
            occupied_frames.update(batch.get("frame_ids") or [])

    seen_frames = set()
    regenerate_frames = set(batch_req.regenerate_frame_ids)
    item_rows = []
    for item in batch_req.items:
        reasons = []
        frame = frames.get(item.frame_id)
        if frame is None:
            reasons.append({"code": "frame_not_found", "message": "分镜不存在"})
        if item.frame_id in seen_frames:
            reasons.append({"code": "duplicate_frame", "message": "批次包含重复分镜"})
        seen_frames.add(item.frame_id)
        if item.duration not in (5, 15):
            reasons.append({"code": "invalid_duration", "message": "H3 48G 仅支持单镜 5 或 15 秒"})
        if item.resolution.lower() != "768p":
            reasons.append({"code": "invalid_resolution", "message": "H3 48G 正式入口仅支持 768p（1344×768）"})
        if item.generation_mode != "r2v":
            reasons.append({"code": "invalid_generation_mode", "message": "H3 48G 正式入口仅支持 R2V"})
        if frame is not None and item.frame_id in occupied_frames:
            reasons.append({"code": "frame_in_flight", "message": "该分镜已在其他在途 H3 批次中"})

        prompt = (item.prompt or frame.video_prompt or frame.assembled_prompt or frame.action_description or "").strip() if frame is not None else (item.prompt or "").strip()
        if not prompt:
            reasons.append({"code": "prompt_missing", "message": "分镜缺少生成提示词"})

        refs = []
        if frame is not None:
            try:
                refs = _h3_preview_resolve_references(active_pipeline, script, frame, item, prompt)
            except Exception:
                reasons.append({"code": "reference_invalid", "message": "无法解析分镜参考图"})
                refs = []
            normalized_refs = []
            for ref in refs:
                try:
                    normalized_refs.append(_h3_preview_normalize_image(active_pipeline, ref))
                except ValueError as exc:
                    reasons.append({"code": "reference_invalid", "message": str(exc)})
            refs = normalized_refs
            if len(refs) != 1:
                if len(refs) == 0:
                    reasons.append({"code": "reference_required", "message": "H3 48G 需要为每个镜头保存一张参考图，请在分镜卡片中添加并保存参考图"})
                else:
                    reasons.append({"code": "reference_multiple", "message": "H3 48G 每个镜头只能使用一张参考图"})
            else:
                ref = refs[0]
                if urlsplit(ref).scheme in {"http", "https"}:
                    reasons.append({"code": "reference_not_saved", "message": "ComfyUI 仅接受当前分镜或项目资产已保存的本地参考图"})
                else:
                    saved = set()
                    def collect(value):
                        if isinstance(value, dict):
                            for key, child in value.items():
                                if key in {"url", "image_url", "rendered_image_url", "full_body_image_url",
                                           "three_view_image_url", "avatar_url", "headshot_image_url", "t2i_image_urls"}:
                                    for item_ref in child if isinstance(child, list) else [child]:
                                        if isinstance(item_ref, str):
                                            try:
                                                saved.add(_h3_preview_normalize_image(active_pipeline, item_ref))
                                            except ValueError:
                                                pass
                                elif isinstance(child, (list, dict)):
                                    collect(child)
                        elif isinstance(value, list):
                            for child in value:
                                collect(child)
                    for source in [frame, *(getattr(script, "characters", None) or ()),
                                   *(getattr(script, "scenes", None) or ()), *(getattr(script, "props", None) or ())]:
                        if hasattr(source, "model_dump"):
                            collect(source.model_dump())
                    if ref not in saved:
                        reasons.append({"code": "reference_not_saved", "message": "ComfyUI 仅接受当前分镜或项目资产已保存的本地参考图"})

        reusable_task = None
        reuse_candidate_task = None
        reuse_evidence = "none"
        if frame is not None and not reasons:
            try:
                current_digests = [reference_digest(reference_bytes(active_pipeline.data_dir, ref)) for ref in refs]
            except (OSError, ValueError):
                current_digests = []
            task_prompt = enrich_prompt_with_dialogue(prompt, frame)
            matching = [
                task for task in script.video_tasks
                if task.frame_id == item.frame_id and task.project_id == script_id
                and task.status == "completed" and bool(task.video_url)
                and getattr(task, "imported_video", None) is None
                and (task.model or "") == batch_req.model
                and int(task.duration) == item.duration
                and (task.resolution or "").lower() == item.resolution.lower()
                and (task.generation_mode or "") == "r2v"
                and (task.prompt or "") == task_prompt
                and list(task.reference_image_urls or []) == refs
            ]
            verified = [task for task in matching
                        if bool(getattr(task, "reference_media_digests", None))
                        and list(task.reference_media_digests) == current_digests]
            missing_evidence = [task for task in matching
                                if not getattr(task, "reference_media_digests", None)]
            selected_task = next(
                (task for task in verified if task.id == getattr(frame, "selected_video_id", None)), None)
            reusable_task = selected_task or (
                max(verified, key=lambda task: getattr(task, "created_at", 0) or 0) if verified else None)
            if reusable_task is not None:
                reuse_evidence = "verified"
            elif missing_evidence:
                reuse_evidence = "missing"
                selected_missing = next(
                    (task for task in missing_evidence if task.id == getattr(frame, "selected_video_id", None)), None)
                reuse_candidate_task = selected_missing or max(
                    missing_evidence, key=lambda task: getattr(task, "created_at", 0) or 0)
        regenerate = item.frame_id in regenerate_frames
        reusable = reusable_task is not None
        will_generate = not reusable or regenerate
        warnings = []
        if reuse_evidence == "missing":
            warnings.append({
                "code": "reuse_evidence_missing",
                "message": "旧结果缺少素材版本证据，未自动复用；保留旧版本请取消选择该镜头，重拍请保持选中",
            })
        item_rows.append({
            "frame_id": item.frame_id,
            "status": "blocked" if reasons else ("reused" if reusable and not regenerate else "ready"),
            "duration": item.duration,
            "resolution": item.resolution.lower(),
            "prompt": prompt,
            "reference_count": len(refs),
            "reference_urls": refs,
            "reasons": reasons,
            "warnings": warnings,
            "reusable": reusable,
            "regenerate": regenerate,
            "will_generate": will_generate,
            "reuse_evidence": reuse_evidence,
            "reuse_task_id": reusable_task.id if reusable_task is not None else None,
            "reuse_video_url": reusable_task.video_url if reusable_task is not None else None,
            "reuse_candidate_task_id": reuse_candidate_task.id if reuse_candidate_task is not None else None,
            "reuse_candidate_video_url": reuse_candidate_task.video_url if reuse_candidate_task is not None else None,
        })

    if queue is not None and actor_id and token:
        try:
            blocker = queue.formal_admission_blocker(
                actor=actor_id,
                credential=digest(token),
                personal=personal,
                instances=formal_pool if not personal else None,
                requested_instance=instance_id if (instance_id and (personal or instance_id in (formal_pool or ()))) else None,
                limit=limit,
            )
            if blocker:
                add_reason("capacity_blocked", blocker)
        except Exception:
            add_reason("capacity_unavailable", "无法核验当前 H3 48G 接纳容量")

    generate_count = sum(1 for row in item_rows if row["will_generate"])
    reuse_count = sum(1 for row in item_rows if row["reusable"] and not row["regenerate"])
    if (item_rows and generate_count == 0
            and all(row["reusable"] and not row["regenerate"] for row in item_rows)):
        add_reason("all_items_reused", "所选镜头均有可复用的已完成结果，无需重新生成；如需重拍请标记重拍")
    can_submit = (bool(item_rows) and not blocking_reasons
                  and all(row["status"] in {"ready", "reused"} for row in item_rows)
                  and generate_count > 0)
    selected_duration = sum(item.duration for item in batch_req.items if item.duration in (5, 15))
    all_shots_duration = 0
    for frame in script.frames:
        try:
            all_shots_duration += 15 if int(frame.duration) == 15 else 5
        except (TypeError, ValueError):
            all_shots_duration += 5
    return signed_response({
        "project_id": script_id,
        "definition": "H3 48G formal batch preview v1",
        "formal_48g": True,
        "formal_mode": "personal" if personal else "pool",
        "auto_provision": bool(personal and batch_req.auto_provision and not instance_id),
        "model": batch_req.model,
        "can_submit": can_submit,
        "selected_shot_count": len(batch_req.items),
        "selected_generate_count": generate_count,
        "selected_reuse_count": reuse_count,
        "all_shots_count": len(script.frames),
        "selected_duration_sec": selected_duration,
        "all_shots_duration_sec": all_shots_duration,
        "items": item_rows,
        "blocking_reasons": blocking_reasons,
        "capacity": {"limit": limit, "active_batches": len(active_batches)},
        "billing": {
            "platform_credits": None,
            "gpu_billing": "separate",
            "note": ("H3 48G 由仙宫云按实例实际使用计费；确认后将使用你的仙宫云凭证创建一台新实例，"
                     "完成后自动释放 GPU，关机实例可能产生存储费用。"
                     if (personal and batch_req.auto_provision and not instance_id)
                     else "H3 48G 由仙宫云按实例实际使用计费；本预览不将平台积分或 GPU 费用估算为确定金额。"),
        },
    }, runtime=active_pipeline)


@router.post("/projects/{script_id}/xiangongyun/staging_admission")
def create_xiangongyun_staging_admission(
    script_id: str,
    request: Request,
    batch_req: XiangongyunBatchGenerateRequest,
    active_pipeline: Any = Depends(get_pipeline),
):
    from ...models.xiangongyun_comfyui import PREFIX, batch_contract
    from ...models.xiangongyun_manager import XiangongyunManagerError
    from .xiangongyun_scheduler import H3Queue
    import re

    env = _xiangongyun_env(request)
    prefix = PREFIX + "STAGING_"
    state = request.app.state
    platform = getattr(state, "platform_service", None)
    queue = getattr(state, "h3_staging_queue", None)
    readonly = getattr(state, "h3_staging_readonly", None)
    live_queue = getattr(state, "h3_queue", None)
    if (env.get(prefix + "ENABLED") != "1" or platform is None or
            not isinstance(queue, H3Queue) or not queue.admission_only or not callable(readonly) or
            (live_queue is not None and Path(queue.path).resolve() == Path(live_queue.path).resolve()) or
            Path(queue.path).resolve() == (Path(active_pipeline.data_dir) / ".h3-scheduler.sqlite3").resolve()):
        raise HTTPException(status_code=404, detail="H3 预发布接纳未启用")
    actor, _, _ = _h3_staging_scope(request, script_id, active_pipeline, env=env)
    instance = env.get(prefix + "INSTANCE", "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,49}", instance):
        raise HTTPException(status_code=422, detail="H3 预发布实例未配置")
    if (batch_req.formal_mode is not None or batch_req.model != "xiangongyun-h3-r2v"
            or not (batch_req.client_request_id or "").strip()):
        raise HTTPException(status_code=422, detail="H3 预发布仅支持带幂等键的 R2V")
    token = platform.resolve_xiangongyun_token(actor)
    if not token:
        raise HTTPException(status_code=400, detail="未检测到账号绑定的仙宫云凭证")
    try:
        protocol, contract = batch_contract(env, selected="comfyui")
    except XiangongyunManagerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    from decimal import Decimal, InvalidOperation
    def money(name):
        try:
            value = Decimal(str(env[prefix + name]))
        except (KeyError, InvalidOperation, TypeError, ValueError):
            raise HTTPException(status_code=503, detail="H3 预发布预算未配置")
        if not value.is_finite() or value <= 0:
            raise HTTPException(status_code=503, detail="H3 预发布预算未配置")
        return value
    estimate = money("ESTIMATE_CNY")
    batch_budget = money("BATCH_BUDGET_CNY")
    daily_budget = money("DAILY_BUDGET_CNY")
    script = active_pipeline.read_committed_script(script_id)
    return _admit_xiangongyun_batch(script_id, request, batch_req, active_pipeline, script, token,
                                   env, protocol, contract, instance, staging_queue=queue, readonly=readonly,
                                   budget_limits=(estimate, batch_budget, daily_budget))


def _admit_xiangongyun_batch(script_id, request, batch_req, active_pipeline, script, token,
                            env, protocol, contract, pilot, *, staging_queue=None, readonly=None,
                            budget_limits=None, formal_48g=False, formal_instances=None,
                            auto_provision=False):
    from decimal import Decimal
    from ...models.xiangongyun_manager import XiangongyunClient, XiangongyunManagerError
    from ...models.xiangongyun_comfyui import (
        PREFIX, formal_48g_concurrency_limit, personal_formal_48g_datacenters, reference_bytes, reference_digest,
    )
    from .xiangongyun_scheduler import H3QueueConflict, contract_key, digest
    from .prompt_assembly import enrich_prompt_with_dialogue

    formal_pool = tuple(formal_instances) if formal_instances else None

    trial = not formal_48g and staging_queue is None and pilot and env.get(PREFIX + "PILOT_15S_ENABLED") == "1"
    if formal_48g and (batch_req.model != "xiangongyun-h3-r2v" or not (batch_req.client_request_id or "").strip()):
        raise HTTPException(status_code=422, detail="H3 48G 正式入口需要 R2V 和幂等键")
    trial_48g = bool(trial and env.get(PREFIX + "PILOT_48G_ENABLED") == "1")
    if trial and (protocol != "comfyui" or batch_req.model != "xiangongyun-h3-r2v" or
                  not (batch_req.client_request_id or "").strip() or len(batch_req.items) != 1 or
                  not env.get(PREFIX + "PILOT_15S_FRAME") or
                  batch_req.items[0].frame_id != env.get(PREFIX + "PILOT_15S_FRAME")):
        raise HTTPException(status_code=422, detail="H3 15 秒测试仅允许已绑定的 R2V 分镜及幂等键")
    allowed_durations = (15,) if trial else (5, 15) if staging_queue is not None else (5,)
    if formal_48g:
        if (not batch_req.auto_shutdown or not batch_req.client_request_id
                or batch_req.instance_id not in ((None, *formal_pool) if formal_pool else (None, pilot))
                or not 1 <= len(batch_req.items) <= 10
                or any(item.duration not in (5, 15) or item.resolution.lower() != "768p"
                       for item in batch_req.items)
                or contract.profile.get("dimensions", {}).get("768p") != [1344, 768]):
            raise HTTPException(status_code=422, detail="H3 48G 正式入口仅允许 1-10 镜、5 或 15 秒 1344×768、指定实例及自动释放")
    elif pilot and (len(batch_req.items) != 1 or not batch_req.auto_shutdown
                    or not batch_req.client_request_id or batch_req.instance_id not in (None, pilot)
                    or batch_req.items[0].duration not in allowed_durations
                    or batch_req.items[0].resolution.lower() != "768p"
                    or contract.profile.get("dimensions", {}).get("768p") != [1344, 768]):
        if trial:
            raise HTTPException(status_code=422, detail="H3 15 秒测试仅允许单镜 15 秒 1344×768、指定实例及自动释放")
        if staging_queue is not None:
            raise HTTPException(status_code=422, detail="H3 预发布仅允许指定实例、单镜 5 或 15 秒 1344×768、幂等键及自动释放")
        raise HTTPException(status_code=422, detail="H3 灰度仅允许指定实例、单镜 5 秒 1344×768、幂等键及自动释放")
    frames = {frame.id: frame for frame in script.frames}
    frame_ids = [item.frame_id for item in batch_req.items]
    if len(set(frame_ids)) != len(frame_ids) or any(fid not in frames for fid in frame_ids):
        raise HTTPException(status_code=400, detail="批次包含重复或不存在的分镜")
    actor = get_request_user(request)
    credential = digest(token)
    native_key = contract_key(contract, env.get("XIANGONGYUN_OPEN_API_BASE"))
    fingerprint = batch_req.request_fingerprint()
    batch_id = str(uuid.uuid4())
    def normalize_image(value):
        value = value.strip()
        if not value:
            return ""
        try:
            parsed = urlsplit(value)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="H3 参考图地址无效") from exc
        if parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username and not getattr(parsed, "pass" + "word"):
            return value
        if not parsed.scheme and not parsed.netloc and not parsed.query and not parsed.fragment:
            try:
                path = Path(active_pipeline._output_ref_path(value))
                if path.is_file():
                    return path.relative_to(Path(active_pipeline.data_dir)).as_posix()
            except (ValueError, OSError):
                pass
        raise HTTPException(status_code=422, detail="H3 参考图不是可用的项目媒体或 HTTP 图片地址")

    created_tasks: List[VideoTask] = []
    references = {}
    for item in batch_req.items:
        frame = frames[item.frame_id]
        prompt = item.prompt or frame.video_prompt or frame.assembled_prompt or frame.action_description or ""
        image_url = item.image_url or frame.image_url or ""
        ref_images = list(item.reference_image_urls)
        if batch_req.model.endswith("-r2v") and not ref_images:
            def _selected_asset_url(asset_obj: Any, *container_names: str, fallback_attrs: tuple[str, ...] = ("image_url",)) -> Optional[str]:
                for cname in container_names:
                    container = getattr(asset_obj, cname, None)
                    if not container:
                        continue
                    variants = getattr(container, "variants", None) or getattr(container, "image_variants", None) or []
                    sel_id = getattr(container, "selected_id", None) or getattr(container, "selected_image_id", None)
                    if sel_id and variants:
                        match_v = next((v for v in variants if getattr(v, "id", None) == sel_id and getattr(v, "url", None)), None)
                        if match_v:
                            return match_v.url
                    if variants and getattr(variants[0], "url", None):
                        return variants[0].url
                for attr in fallback_attrs:
                    val = getattr(asset_obj, attr, None)
                    if val:
                        return val
                return None

            def _lookup_entity_url(entity_name: str, kind: str = "") -> Optional[str]:
                for char in getattr(script, "characters", []) or []:
                    if kind in {"", "character"} and getattr(char, "name", None) == entity_name:
                        url = _selected_asset_url(
                            char,
                            "reference_sheet", "full_body", "full_body_asset", "head_shot", "headshot_asset",
                            fallback_attrs=("full_body_image_url", "image_url", "avatar_url"),
                        )
                        if url:
                            return url
                for scene in getattr(script, "scenes", []) or []:
                    if kind in {"", "scene"} and getattr(scene, "name", None) == entity_name:
                        url = _selected_asset_url(scene, "image_asset", fallback_attrs=("image_url",))
                        if url:
                            return url
                for prop in getattr(script, "props", []) or []:
                    if kind in {"", "prop"} and getattr(prop, "name", None) == entity_name:
                        url = _selected_asset_url(prop, "image_asset", fallback_attrs=("image_url",))
                        if url:
                            return url
                return None

            import re
            for m in re.finditer(r"\[(character\d+|scene|prop):([^\]]+)\]", prompt):
                slot, ename = m.groups()
                kind = "character" if slot.startswith("character") else slot
                url = _lookup_entity_url(ename, kind)
                if not url:
                    raise HTTPException(status_code=422, detail="分镜包含无法解析的参考图")
                if url not in ref_images:
                    ref_images.append(url)
            if not ref_images:
                for char in getattr(script, "characters", []) or []:
                    if char.name and f"[{char.name}]" in prompt:
                        url = _lookup_entity_url(char.name)
                        if url:
                            ref_images.append(url)
                for scene in getattr(script, "scenes", []) or []:
                    if scene.name and f"[{scene.name}]" in prompt:
                        url = _lookup_entity_url(scene.name)
                        if url:
                            ref_images.append(url)
            if not ref_images:
                image_history = getattr(frame, "t2i_image_urls", None) or []
                selected_index = getattr(frame, "t2i_selected_index", 0)
                if image_history:
                    try:
                        selected_index = max(0, min(int(selected_index), len(image_history) - 1))
                    except (TypeError, ValueError):
                        selected_index = 0
                    selected_image = image_history[selected_index]
                else:
                    selected_image = None
                for candidate in (selected_image, getattr(frame, "rendered_image_url", None), frame.image_url):
                    if candidate:
                        ref_images.append(candidate)
                        break

        expected_mode = "r2v" if batch_req.model.endswith("-r2v") else "i2v"
        spec = item.resolution.lower()
        comfy = protocol == "comfyui"
        if comfy and (expected_mode != "r2v" or not batch_req.auto_shutdown or
                      item.duration not in contract.profile["durations"] or spec not in contract.profile["resolutions"] or
                      not contract.accepts_reference_count(len(ref_images)) or
                      ((trial or formal_48g or staging_queue is not None) and len(ref_images) != 1)):
            raise HTTPException(status_code=422, detail="ComfyUI 路线需要兼容的参考图数量、规格及自动释放")
        if (item.generation_mode != expected_mode or not 3 <= item.duration <= 15 or
                (not comfy and spec != "768p") or not prompt.strip() or
                (expected_mode == "r2v" and (not ref_images or len(ref_images) > 9 or not all(url.strip() for url in ref_images))) or
                (expected_mode == "i2v" and (not image_url or ref_images))):
            raise HTTPException(status_code=422, detail="H3 镜头模式、时长、768p 或参考图无效")
        image_url = normalize_image(image_url) if expected_mode == "i2v" else ""
        ref_images = [normalize_image(url) for url in ref_images]
        task = VideoTask(
            id=str(uuid.uuid4()), project_id=script_id, frame_id=item.frame_id,
            image_url=image_url, prompt=enrich_prompt_with_dialogue(prompt, frame),
            duration=item.duration, resolution=spec, generation_mode=expected_mode,
            model=batch_req.model, reference_image_urls=ref_images,
        )
        if comfy:
            saved = set()
            def collect(value):
                if isinstance(value, dict):
                    for key, child in value.items():
                        if key in {"url", "image_url", "rendered_image_url", "full_body_image_url",
                                   "three_view_image_url", "avatar_url", "headshot_image_url", "t2i_image_urls"}:
                            for item_ref in child if isinstance(child, list) else [child]:
                                if isinstance(item_ref, str):
                                    try:
                                        saved.add(normalize_image(item_ref))
                                    except HTTPException:
                                        pass
                        elif isinstance(child, (list, dict)):
                            collect(child)
                elif isinstance(value, list):
                    for child in value:
                        collect(child)
            for source in [frame, *script.characters, *script.scenes, *script.props]:
                collect(source.model_dump())
            try:
                if any(ref not in saved or urlsplit(ref).scheme for ref in ref_images):
                    raise ValueError
                digests = [reference_digest(reference_bytes(active_pipeline.data_dir, ref)) for ref in ref_images]
                if trial and digests != [env.get(PREFIX + "PILOT_15S_REFERENCE_SHA256")]:
                    raise ValueError("参考图与试验预检不一致")
                task.reference_media_digests = digests
                references[task.id] = digests
            except (OSError, ValueError) as exc:
                raise HTTPException(status_code=422, detail="ComfyUI 仅接受当前分镜或项目资产已保存的本地参考图") from exc
        created_tasks.append(task)

    queue = staging_queue if staging_queue is not None else request.app.state.h3_queue
    provision = None
    if formal_48g and batch_req.formal_mode == "personal" and auto_provision and not pilot:
        base = env.get("XIANGONGYUN_OPEN_API_BASE")
        client = XiangongyunClient(token, **({"open_api_base": base} if base else {}))
        provision = _provision_personal_h3_instance(
            queue, client, env, actor["id"] if actor else None, script_id,
            batch_req, contract, fingerprint)
        pilot = provision["instance_id"]
    row = dict(batch_id=batch_id, project_id=script_id, instance_id=None, frame_ids=frame_ids,
               task_ids=[t.id for t in created_tasks], auto_shutdown=batch_req.auto_shutdown,
               actor=actor["id"] if actor else None, credential=credential, contract=native_key,
               fingerprint=fingerprint, key=batch_req.client_request_id or batch_id,
               requested_instance=pilot or batch_req.instance_id, phase="admitting", status="queued",
               current_step="等待兼容的 H3 算力", total_count=len(created_tasks), completed_count=0)
    if provision:
        row["datacenter_id"] = provision["datacenter_id"]
    if protocol == "comfyui":
        from .xiangongyun_scheduler import inference_timeout_sec
        row.update(protocol=protocol, references=references, fingerprint=digest([fingerprint, native_key]),
                   inference_timeout_sec=inference_timeout_sec(env))
    if getattr(request.app.state, "platform_service", None) is not None:
        row["platform_scoped"] = True
    if formal_48g:
        from .xiangongyun_scheduler import warm_idle_sec
        try:
            limit = formal_48g_concurrency_limit(
                env, instances=formal_pool, personal=(batch_req.formal_mode == "personal"))
        except XiangongyunManagerError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        row.update(formal_48g=True, fingerprint=fingerprint, management_base=env.get("XIANGONGYUN_OPEN_API_BASE"),
                   warm_idle_sec=warm_idle_sec(env), formal_concurrency_limit=limit)
        if formal_pool:
            row["formal_pool"] = list(formal_pool)
        if limit > 1:
            row["formal_concurrent"] = True
        if batch_req.formal_mode == "personal":
            row["personal_formal_48g"] = True
    elif pilot:
        row["fingerprint"] = digest([row["fingerprint"], pilot])
        if staging_queue is None:
            row["pilot"] = True
            if trial_48g:
                row["pilot_48g"] = True
                row["fingerprint"] = digest([row["fingerprint"], "48g"])
        else:
            row.update(admission_only=True, status="admission_held", current_step="已接纳，等待预发布调度")
            estimate, batch_budget, daily_budget = budget_limits or (None, None, None)
            row.update(estimated_cost_cny=str(estimate), cost_date=__import__('datetime').date.today().isoformat())

    def preflight():
        base = env.get("XIANGONGYUN_OPEN_API_BASE")
        try:
            client = (readonly(token) if staging_queue is not None else
                      XiangongyunClient(token, **({"open_api_base": base} if base else {})))
            if row.get("personal_formal_48g"):
                instance = client.get_instance(pilot) or {}
                dc = client.formal_datacenter_id(instance)
                if dc not in personal_formal_48g_datacenters(env):
                    blocker = "无法确认 H3 48G 实例位于已开放机房"
                else:
                    blocker = queue.formal_blocker(client, contract, pilot, instance, datacenter_id=dc)
                    if (blocker and provision and instance.get("id") == pilot
                            and contract.accepts(instance)
                            and client.is_formal_48g_starting_instance(instance, datacenter_id=dc)):
                        blocker = None
                    if not blocker:
                        row["datacenter_id"] = dc
            elif formal_48g:
                blocker = queue.formal_blocker(client, contract, pilot)
            else:
                instance = client.get_instance(pilot) or {}
                blocker = queue.pilot_blocker(client, contract, pilot, instance, trial_48g=trial_48g)
                if not blocker and client.get_balance() <= 0:
                    blocker = "仙宫云余额不足"
        except Exception as exc:
            raise HTTPException(status_code=503, detail="无法只读核验 H3 算力") from exc
        if blocker:
            raise HTTPException(status_code=422, detail=blocker)

    def budget_check(candidate, rows):
        if staging_queue is None:
            return
        estimate, batch_budget, daily_budget = budget_limits
        reserved = sum((queue._money(item.get("estimated_cost_cny")) or Decimal("0"))
                       for item in rows if item.get("phase") != "done")
        spent = Decimal("0")
        for item in rows:
            if item.get("phase") != "done" or item.get("cost_date") != candidate.get("cost_date"):
                continue
            actual = queue._money(item.get("actual_cost_cny"))
            if actual is None:
                actual = queue._money(item.get("estimated_cost_cny"))
            spent += actual if actual is not None else Decimal("0")
        if estimate > batch_budget or reserved + estimate > batch_budget:
            raise HTTPException(status_code=422, detail="H3 预发布单批预算不足")
        if spent + reserved + estimate > daily_budget:
            raise HTTPException(status_code=422, detail="H3 预发布日预算不足")

    def commit_members():
        current = active_pipeline.read_committed_script(script_id)
        if current.revision != script.revision:
            # A concurrent same-project H3 batch only appends tasks; allow that
            # revision bump, but still reject any other intervening edit.
            ignore = {"revision", "video_tasks"}
            if (current.model_dump(exclude=ignore) != script.model_dump(exclude=ignore)):
                raise StorageConflictError("Project changed while preparing H3 batch")
        active_pipeline.commit_h3_batch_members(script_id, current.revision, created_tasks)

    try:
        row = queue.admit(row, commit_members,
                          preflight=preflight if pilot else None,
                          budget_check=budget_check if staging_queue is not None else None)
    except H3QueueConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _h3_admission_response(active_pipeline, queue, row)


def _h3_admission_response(active_pipeline, queue, row):
    committed = active_pipeline.read_committed_script(row["project_id"])
    return signed_response({**queue.public(row), "tasks": [
        task.model_dump(mode="json") for task in committed.video_tasks if task.id in row["task_ids"]
    ]}, runtime=active_pipeline)


@router.post("/projects/{script_id}/xiangongyun/server/shutdown")
def shutdown_xiangongyun_server(
    script_id: str,
    request: Request,
    body: Optional[XiangongyunShutdownRequest] = None,
    active_pipeline: Any = Depends(get_pipeline),
):
    if getattr(request.app.state, "offline_h3", False):
        raise HTTPException(status_code=409, detail="H3 预发布仅使用隔离接纳入口")
    from ...models.xiangongyun_manager import XiangongyunClient
    check_project_access(script_id, request, active_pipeline)
    token = _xiangongyun_token(request)

    if not token:
        raise HTTPException(status_code=400, detail="未配置仙宫云 Access Token")

    env = _xiangongyun_env(request)
    base = env.get("XIANGONGYUN_OPEN_API_BASE")
    client = XiangongyunClient(token, **({"open_api_base": base} if base else {}))
    from .xiangongyun_scheduler import H3QueueConflict, digest
    queue = request.app.state.h3_queue
    actor = get_request_user(request)
    actor_id = actor["id"] if actor else None
    credential = digest(token)
    body = body or XiangongyunShutdownRequest()
    batch_id = body.batch_id or None
    instance_id = body.instance_id or None
    batch = queue.get(batch_id) if batch_id else None
    if batch_id:
        if (not batch or batch.get("project_id") != script_id
                or (batch.get("formal_48g") and (not actor_id or batch.get("actor") != actor_id))):
            raise HTTPException(status_code=404, detail="批次不存在或不属于当前项目")
        if not instance_id:
            instance_id = batch.get("instance_id")
        elif batch.get("instance_id") != instance_id:
            raise HTTPException(status_code=409, detail="批次与实例不匹配")
    if not instance_id:
        active = queue.active(script_id, actor_id)
        instance_id = active.get("instance_id") if active else None
    if not instance_id or not client.get_instance(instance_id):
        raise HTTPException(status_code=422, detail="请指定当前仙宫云账号下要释放的实例")
    formal_release = queue.formal_release_required(
        instance_id, project_id=script_id, actor=actor_id, credential=credential, batch_id=batch_id)

    def release():
        if formal_release:
            return client.shutdown_release_gpu(instance_id, formal_48g=True)
        return client.shutdown_release_gpu(instance_id)

    try:
        res = queue.manual_release(
            instance_id, release, allow_unsettled=True, project_id=script_id,
            actor=actor_id, credential=credential, batch_id=batch_id)
    except H3QueueConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        logger.warning("Xiangongyun manual GPU release failed: %s", exc)
        raise HTTPException(status_code=502, detail="仙宫云 GPU 释放请求结果未确认，请刷新状态后重试") from exc
    if not isinstance(res, dict) or res.get("success") is not True:
        raise HTTPException(status_code=502, detail="仙宫云未确认受理 GPU 释放请求")
    return signed_response({"status": "shutdown_requested", "instance_id": instance_id}, runtime=active_pipeline)



_IMAGE_REQUEST_VALIDATION_DETAILS = (
    "studio_image_byok_model_unsupported", "studio_image_byok_mulerouter_required",
    "studio_gpt_image_runtime_not_supported",
    "studio_image_channel_not_supported", "studio_image_reference_variant_not_supported",
    "studio_image_reference_source_not_supported", "studio_storyboard_image_request_not_supported",
    "studio_image_frame_fields_not_supported", "studio_image_prepared_channel_not_supported",
    "studio_image_contract_not_supported", "studio_image_success_observation_required",
    "studio_image_preview_stale", "studio_image_pricing_changed",
    "studio_image_recovery_action_invalid", "studio_storyboard_project_required",
    "studio_storyboard_image_inputs_not_supported", "studio_image_reference_not_supported",
    "studio_image_aspect_ratio_invalid", "studio_image_negative_prompt_not_supported",
    "studio_gpt_image_negative_prompt_not_supported", "studio_full_body_base_character_not_supported",
    "studio_headshot_selected_reference_ambiguous", "studio_image_base_prompt_required",
    "studio_three_view_selected_reference_ambiguous", "studio_full_body_uploaded_reference_ambiguous",
    "Invalid asset image inputs", "Invalid storyboard image inputs",
    "Invalid MuleRun profile",
    "Invalid provider credential", "Invalid credential", "conflicting_mulerun_routes",
    "Unsupported MuleRun login site", "Unsupported MuleRun studio site",
    "Invalid MuleRun login site", "Invalid MuleRun studio site",
    "Invalid MuleRun login base URL", "Invalid MuleRun studio base URL",
    "studio_image_negative_prompt_exceeds_500_characters", "studio_gpt_image_channel_not_supported",
    "studio_gpt_image_parameter_not_supported", "studio_image_model_not_supported",
    "studio_image_request_root_invalid", "seed must be omitted or an integer from 0 to 2147483647",
) + tuple(
    f"studio_{channel}_{problem}"
    for channel in ("reference_sheet", "full_body", "three_view", "headshot", "scene", "prop")
    for problem in (
        "model_not_supported", "parameter_not_supported", "selected_local_reference_required",
        "fallback_reference_not_supported", "fallback_reference_changed", "fallback_local_reference_required",
    )
)


def _asset_image_request_error(exc: ValueError) -> JSONResponse:
    from .pipeline import ProjectContextError

    if isinstance(exc, AssetImageRequestNotFound):
        return JSONResponse(status_code=404, content={
            "code": "studio_image_request_not_found",
            "detail": "No retained receipt is available for this request.",
        })
    if isinstance(exc, ProjectContextError):
        return JSONResponse(status_code=404 if exc.not_found else 422, content={
            "detail": _public_exception_detail(
                exc, ("Script not found", "Project not found", "Asset request root not found", "Asset not found", "Frame not found"),
                "Image request target not found" if exc.not_found else "Invalid image request target context",
            ),
        })
    return JSONResponse(status_code=422, content={
        "code": "studio_image_request_invalid",
        "detail": _public_exception_detail(
            exc, _IMAGE_REQUEST_VALIDATION_DETAILS,
            "Invalid image request; check the model, parameters and references.",
        ),
    })


def _admit_asset_image_request(root_kind, root_id, request, background_tasks, active_pipeline):
    service = active_pipeline.asset_image_service
    try:
        result = service.admit(root_kind, root_id, request)
    except PlatformError as exc:
        return JSONResponse(status_code=exc.status, content={
            "code": exc.code,
            "detail": {"code": exc.code, "message": exc.message},
        })
    except ValueError as exc:
        return _asset_image_request_error(exc)
    scheduled = False
    try:
        response = JSONResponse(content=asset_image_request_wire(result, service.request_state(result.request)))
        if not result.replayed:
            background_tasks.add_task(service.run_original_request, result.request.id)
            scheduled = True
        return response
    except AssetImageRequestNotFound as exc:
        return _asset_image_request_error(exc)
    finally:
        if not result.replayed and not scheduled:
            service.abandon_pending_original_claim(result.request.id)


def _preview_asset_image_request(root_kind, root_id, request, active_pipeline):
    service = active_pipeline.asset_image_service
    try:
        result = service.preview(root_kind, root_id, request)
    except PlatformError as exc:
        return JSONResponse(status_code=exc.status, content={
            "code": exc.code,
            "detail": {"code": exc.code, "message": exc.message},
        })
    except ValueError as exc:
        return _asset_image_request_error(exc)
    return JSONResponse(content=result)


def _read_asset_image_request(root_kind, root_id, client_request_id, active_pipeline):
    service = active_pipeline.asset_image_service
    try:
        result = service.read_request(root_kind, root_id, client_request_id)
    except ValueError as exc:
        return _asset_image_request_error(exc)
    try:
        response = asset_image_request_wire(result, service.request_state(result.request))
    except AssetImageRequestNotFound as exc:
        return _asset_image_request_error(exc)
    return JSONResponse(content=response)


@router.post("/projects/{script_id}/asset_image_requests/preview")
def preview_project_asset_image_request(
    script_id: str, request: AssetImageRequestCommand, http_request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    if getattr(http_request.app.state, "platform_service", None) is not None:
        check_project_access(script_id, http_request, active_pipeline)
    return _preview_asset_image_request("project", script_id, request, active_pipeline)


@router.post("/series/{series_id}/asset_image_requests/preview")
def preview_series_asset_image_request(
    series_id: str, request: AssetImageRequestCommand, http_request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    if getattr(http_request.app.state, "platform_service", None) is not None:
        check_series_access(series_id, http_request, active_pipeline)
    return _preview_asset_image_request("series", series_id, request, active_pipeline)


@router.post("/projects/{script_id}/asset_image_requests")
def create_project_asset_image_request(
    script_id: str, request: AssetImageRequestCommand, background_tasks: BackgroundTasks,
    http_request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    if getattr(http_request.app.state, "platform_service", None) is not None:
        check_project_access(script_id, http_request, active_pipeline)
    return _admit_asset_image_request("project", script_id, request, background_tasks, active_pipeline)


@router.post("/series/{series_id}/asset_image_requests")
def create_series_asset_image_request(
    series_id: str, request: AssetImageRequestCommand, background_tasks: BackgroundTasks,
    http_request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    if getattr(http_request.app.state, "platform_service", None) is not None:
        check_series_access(series_id, http_request, active_pipeline)
    return _admit_asset_image_request("series", series_id, request, background_tasks, active_pipeline)


@router.get("/projects/{script_id}/asset_image_requests/{client_request_id}")
def read_project_asset_image_request(
    script_id: str, client_request_id: str, http_request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    if getattr(http_request.app.state, "platform_service", None) is not None:
        check_project_access(script_id, http_request, active_pipeline)
    return _read_asset_image_request("project", script_id, client_request_id, active_pipeline)


@router.get("/series/{series_id}/asset_image_requests/{client_request_id}")
def read_series_asset_image_request(
    series_id: str, client_request_id: str, http_request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    if getattr(http_request.app.state, "platform_service", None) is not None:
        check_series_access(series_id, http_request, active_pipeline)
    return _read_asset_image_request("series", series_id, client_request_id, active_pipeline)


@router.get("/projects/{script_id}/task_center")
def get_project_task_center(
    script_id: str,
    http_request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Read recent project image requests and H3 batches; no execution rights."""
    from .xiangongyun_scheduler import batch_task_view

    check_project_access(script_id, http_request, active_pipeline)
    platform = getattr(http_request.app.state, "platform_service", None)
    actor = get_request_user(http_request)
    actor_id = actor.get("id") if actor else None
    try:
        image_requests = active_pipeline.asset_image_service.list_request_tasks("project", script_id)
    except ValueError as exc:
        return _asset_image_request_error(exc)
    active_receipts, recent_rows = [], []
    queue = getattr(http_request.app.state, "h3_queue", None)
    if queue is not None:
        if platform is not None:
            if actor_id:
                _, _, active_receipts = queue.formal_snapshot(script_id, actor_id)
                recent_rows = queue.project_batch_rows(script_id, actor_id, limit=50)
        else:
            active_receipts = queue.active_batches(script_id, None)
            recent_rows = queue.project_batch_rows(script_id, None, limit=50)
    active_rows = [row for row in (queue.get(item.get("batch_id")) for item in active_receipts)
                   if row is not None] if queue is not None else []
    active_ids = {row.get("batch_id") for row in active_rows}
    merged, seen = [], set()
    for row in [*recent_rows, *active_rows]:
        batch_id = row.get("batch_id")
        if not batch_id or batch_id in seen:
            continue
        seen.add(batch_id)
        merged.append(row)
    batches = [batch_task_view(row, listed_in_active=row.get("batch_id") in active_ids)
               for row in merged]
    active_batches = [batch_task_view(row, listed_in_active=True) for row in active_rows]
    return JSONResponse(content={
        "schema_version": 1,
        "project_id": script_id,
        "generated_at": time.time(),
        "image_requests": image_requests,
        "h3_batches": batches,
        "active_batches": active_batches,
    })


@router.post("/projects/{script_id}/assets/generate")
def generate_single_asset(
    script_id: str,
    request: GenerateAssetRequest,
    background_tasks: BackgroundTasks,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Generates a single asset with specific options (async).
    Returns immediately with task_id for polling progress."""
    from .pipeline import CommandValidationError, ProjectContextError

    require_legacy_asset_generation_billing(active_pipeline, "project", script_id, request)
    try:
        script, task_id = active_pipeline.create_asset_generation_task(
            script_id,
            request.asset_id,
            request.asset_type,
            request.style_preset,
            request.reference_image_url,
            request.style_prompt,
            request.generation_type,
            request.prompt,
            request.apply_style,
            request.negative_prompt,
            request.batch_size,
            request.model_name,
            request.aspect_ratio,
        )
        
        # Add background processing
        background_tasks.add_task(active_pipeline.process_asset_generation_task, task_id)
        
        # Return script with task_id for frontend polling
        response_data = script.model_dump() if hasattr(script, 'model_dump') else script.dict()
        response_data["_task_id"] = task_id
        return signed_response(response_data, runtime=active_pipeline)

    except CommandValidationError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ProjectContextError as e:
        raise HTTPException(status_code=404 if e.not_found else 422, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/tasks/{task_id}")
def get_task_status(
    task_id: str,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Returns the status of an asset generation task for polling."""
    status = active_pipeline.get_asset_generation_task_status(task_id)
    if not status:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # If completed, return the updated committed script as well
    if status["status"] == "completed":
        try:
            script = active_pipeline.read_committed_script(status["script_id"])
        except ValueError:
            script = None
        if script:
            status["script"] = signed_response(script, runtime=active_pipeline).body.decode('utf-8')
    
    return status


class GenerateAssetVideoRequest(BaseModel):
    prompt: Optional[str] = None
    duration: int = 5
    aspect_ratio: Optional[str] = None


@router.post("/projects/{script_id}/assets/{asset_type}/{asset_id}/generate_video", response_model=Script)
def generate_asset_video(
    script_id: str,
    asset_type: str,
    asset_id: str,
    request: GenerateAssetVideoRequest,
    background_tasks: BackgroundTasks,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Generates a video for a specific asset (I2V)."""
    try:
        script, task_id = active_pipeline.create_asset_video_task(
            script_id,
            asset_id,
            asset_type,
            request.prompt,
            request.duration,
            request.aspect_ratio
        )
        
        # Add background processing
        background_tasks.add_task(process_video_task, active_pipeline, script_id, task_id)
        
        return signed_response(script, runtime=active_pipeline)

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/projects/{script_id}/assets/{asset_type}/{asset_id}/videos/{video_id}", response_model=Script)
def delete_asset_video(script_id: str, asset_type: str, asset_id: str, video_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Deletes a video from an asset."""
    try:
        updated_script = pipeline.delete_asset_video(
            script_id,
            asset_id,
            asset_type,
            video_id
        )
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



@router.post("/projects/{script_id}/assets/toggle_lock", response_model=Script)
def toggle_asset_lock(script_id: str, request: ToggleLockRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Toggles the locked status of an asset."""
    try:
        updated_script = pipeline.toggle_asset_lock(
            script_id,
            request.asset_id,
            request.asset_type
        )
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{script_id}/assets/toggle_starred", response_model=Script)
def toggle_asset_starred(script_id: str, request: ToggleLockRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Toggles the starred (library shortlist) status of an asset."""
    try:
        updated_script = pipeline.toggle_asset_starred(
            script_id,
            request.asset_id,
            request.asset_type
        )
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



@router.post("/projects/{script_id}/assets/update_image", response_model=Script)
def update_asset_image(script_id: str, request: UpdateAssetImageRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Updates an asset's image URL manually."""
    try:
        updated_script = pipeline.update_asset_image(
            script_id,
            request.asset_id,
            request.asset_type,
            request.image_url
        )
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



@router.post("/projects/{script_id}/assets/update_attributes", response_model=Script)
def update_asset_attributes(script_id: str, request: UpdateAssetAttributesRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Updates arbitrary attributes of an asset."""
    try:
        updated_script = pipeline.update_asset_attributes(
            script_id,
            request.asset_id,
            request.asset_type,
            request.attributes
        )
        return signed_response(updated_script, runtime=pipeline)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=e.errors(include_context=False, include_url=False))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



class UpdateAssetDescriptionRequest(BaseModel):
    asset_id: str
    asset_type: str
    description: str


@router.post("/projects/{script_id}/assets/update_description", response_model=Script)
def update_asset_description(script_id: str, request: UpdateAssetDescriptionRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Updates an asset's description."""
    try:
        updated_script = pipeline.update_asset_description(
            script_id,
            request.asset_id,
            request.asset_type,
            request.description
        )
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



class SelectVariantRequest(BaseModel):
    asset_id: str
    asset_type: str
    variant_id: str
    generation_type: Optional[str] = None  # reference_sheet or a legacy character channel

@router.post("/projects/{script_id}/assets/variant/select", response_model=Script)
def select_asset_variant(script_id: str, request: SelectVariantRequest,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Selects a specific variant for an asset."""
    check_project_access(script_id, http_request, pipeline)
    try:
        pipeline.select_asset_variant(
            script_id,
            request.asset_id,
            request.asset_type,
            request.variant_id,
            request.generation_type
        )
        return get_project(script_id, request=http_request, pipeline=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class DeleteVariantRequest(BaseModel):
    asset_id: str
    asset_type: str
    variant_id: str

@router.post("/projects/{script_id}/assets/variant/delete", response_model=Script)
def delete_asset_variant(script_id: str, request: DeleteVariantRequest,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Deletes a specific variant from an asset."""
    check_project_access(script_id, http_request, pipeline)
    try:
        pipeline.delete_asset_variant(
            script_id,
            request.asset_id,
            request.asset_type,
            request.variant_id
        )
        return get_project(script_id, request=http_request, pipeline=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class FavoriteVariantRequest(BaseModel):
    asset_id: str
    asset_type: str
    variant_id: str
    generation_type: Optional[str] = None  # For character: 'full_body', 'three_view', 'headshot'
    is_favorited: bool

@router.post("/projects/{script_id}/assets/variant/favorite", response_model=Script)
def toggle_variant_favorite(script_id: str, request: FavoriteVariantRequest,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Toggles the favorite status of a variant. Favorited variants won't be auto-deleted when limit is reached."""
    check_project_access(script_id, http_request, pipeline)
    try:
        pipeline.toggle_variant_favorite(
            script_id,
            request.asset_id,
            request.asset_type,
            request.variant_id,
            request.is_favorited,
            request.generation_type
        )
        return get_project(script_id, request=http_request, pipeline=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/projects/{script_id}/model_settings", response_model=Script)
def update_model_settings(script_id: str, request: UpdateModelSettingsRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Updates project's model settings for T2I/I2I/I2V and aspect ratios."""
    try:
        updated_script = pipeline.update_model_settings(
            script_id,
            request.t2i_model,
            request.i2i_model,
            request.i2v_model,
            r2v_model=request.r2v_model,
            character_aspect_ratio=request.character_aspect_ratio,
            scene_aspect_ratio=request.scene_aspect_ratio,
            prop_aspect_ratio=request.prop_aspect_ratio,
            storyboard_aspect_ratio=request.storyboard_aspect_ratio,
            image_model=request.image_model,
        )
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise _setting_http_error(e) from e
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class UpdatePromptConfigRequest(BaseModel):
    storyboard_polish: str = ""
    video_polish: str = ""
    r2v_polish: str = ""
    entity_extraction: str = ""
    style_analysis: str = ""
    storyboard_extraction: str = ""
    polish_model: Optional[str] = Field(None, max_length=128)
    analysis_model: Optional[str] = Field(None, max_length=128)
    style_model: Optional[str] = Field(None, max_length=128)
    storyboard_model: Optional[str] = Field(None, max_length=128)


@router.get("/projects/{script_id}/prompt_config")
def get_prompt_config(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Returns project prompt_config and system default prompts for reference."""
    try:
        try:
            script = pipeline.read_committed_script(script_id)
        except ValueError:
            raise HTTPException(status_code=404, detail="Project not found")
        config = script.prompt_config if hasattr(script, 'prompt_config') else PromptConfig()
        return {
            "prompt_config": config.model_dump(),
            "revision": script.revision,
            "defaults": {
                key: _default_prompts()[key]
                for key in ("storyboard_polish", "video_polish", "r2v_polish", "storyboard_extraction")
            },
        }
    except HTTPException:
        raise
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/projects/{script_id}/prompt_config")
def update_prompt_config(script_id: str, request: UpdatePromptConfigRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Updates project custom prompt configuration. Empty string = use system default."""
    try:
        script = pipeline.update_prompt_config(script_id, request.model_dump(exclude_none=True))
        return {"prompt_config": script.prompt_config.model_dump(), "revision": script.revision}
    except ValueError as exc:
        raise _setting_http_error(exc) from exc
    except HTTPException:
        raise
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/prompt_defaults")
def get_prompt_defaults():
    """Return the built-in default system prompts for all configurable prompt keys.

    The frontend uses this to pre-fill the prompt fields and to compute the
    "delta" on save (a field equal to its default is stored as "" so the
    built-in default is used instead of pinning a snapshot).
    """
    return _default_prompts()


class BindVoiceRequest(BaseModel):
    voice_id: str
    voice_name: str


@router.post("/projects/{script_id}/characters/{char_id}/voice", response_model=Script)
def bind_voice(script_id: str, char_id: str, request: BindVoiceRequest,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Binds a voice to a character."""
    check_project_access(script_id, http_request, pipeline)
    try:
        pipeline.bind_voice(script_id, char_id, request.voice_id, request.voice_name)
        return get_project(script_id, request=http_request, pipeline=pipeline)
    except ValueError as exc:
        raise _setting_http_error(exc) from exc
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class UpdateVoiceParamsRequest(BaseModel):
    speed: float = 1.0
    pitch: float = 1.0
    volume: int = 50


@router.put("/projects/{script_id}/characters/{char_id}/voice_params", response_model=Script)
def update_voice_params(script_id: str, char_id: str, request: UpdateVoiceParamsRequest,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Updates voice parameters for a character."""
    check_project_access(script_id, http_request, pipeline)
    try:
        pipeline.update_voice_params(script_id, char_id, **request.model_dump())
        return get_project(script_id, request=http_request, pipeline=pipeline)
    except ValueError as exc:
        raise _setting_http_error(exc) from exc


@router.get("/voices")
def get_voices(
    pipeline: Any = Depends(get_pipeline),
):
    """Returns list of available voices."""
    return pipeline.audio_generator.get_available_voices()


class VoicePreviewRequest(BaseModel):
    """PR-3g #3 · request shape for /voice/preview endpoint.

    Backs the Voice picker modal's inline ▶ button. Frontend hits this
    when user previews a voice card; backend either returns a cached
    URL or generates fresh audio via TTSProcessor.
    """
    voice_id: str
    text: str
    speed: float = 1.0
    pitch: float = 1.0
    volume: int = 50
    instructions: Optional[str] = None


@router.post("/voice/preview")
def voice_preview(
    request: VoicePreviewRequest,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Generate or fetch cached preview audio for a voice.

    Cache key = md5(voice_id|text|speed|pitch|volume|instructions). First
    call triggers TTSProcessor.synthesize() and writes to
    output/cache/voice_preview/{key}.mp3. Subsequent identical calls
    return the cached URL instantly.

    PR-3h #2: handles CUSTOM voices (clones/designs) by looking up
    series.custom_voices[] for target_model + family overrides — required
    because cloned voice_ids aren't in static TTS_VOICE_REGISTRY.

    Spec: r2v-workflow-v3-unified.md §4.2.3 (cache strategy) + Q5 b/c.
    """
    import hashlib
    if not active_pipeline.audio_generator.tts:
        raise HTTPException(
            status_code=503,
            detail="TTS service unavailable. Check DASHSCOPE_API_KEY configuration.",
        )

    # PR-3h #2: resolve custom voice → target_model/family override
    custom = active_pipeline.find_custom_voice(request.voice_id)
    model_override = custom.target_model if custom else None
    family_override = custom.family if custom else None

    cache_dir = Path(active_pipeline.data_dir) / "cache" / "voice_preview"
    os.makedirs(cache_dir, exist_ok=True)
    cache_key = hashlib.md5(
        f"{request.voice_id}|{request.text}|{request.speed}|{request.pitch}|{request.volume}|{request.instructions or ''}".encode("utf-8")
    ).hexdigest()
    cache_path = str(cache_dir / f"{cache_key}.mp3")
    cached = os.path.exists(cache_path)

    if not cached:
        try:
            active_pipeline.audio_generator.tts.synthesize(
                text=request.text,
                output_path=cache_path,
                voice=request.voice_id,
                speech_rate=request.speed,
                pitch_rate=request.pitch,
                volume=request.volume,
                instructions=request.instructions,
                model_override=model_override,
                family_override=family_override,
            )
        except Exception as e:
            from ...audio.tts import describe_tts_error
            logger.error(f"[/voice/preview] TTS error voice={request.voice_id}: {e}")
            raise HTTPException(status_code=500, detail=f"TTS generation failed: {describe_tts_error(e)}")

    # Static mount /files maps to output/, so the relative path under output/
    # becomes the URL path frontend can hit. Use a stable cache-busting query
    # so browsers that cached an earlier 404 for the unversioned path fetch the
    # now-present audio instead of replaying the old media error.
    url = f"cache/voice_preview/{cache_key}.mp3?v=2"
    return signed_response({"url": url, "cached": cached}, runtime=active_pipeline)


# ─────────────────────────────────────────────────────────────
# PR-3h · Voice clone endpoints
# Per Q16: series-level scope for custom voices. Frontend uploads audio
# via existing /upload (gets URL), then calls /voice/clone with that URL.
# ─────────────────────────────────────────────────────────────

class VoiceCloneRequest(BaseModel):
    """PR-3h request: clone a voice from a reference audio URL.

    Frontend pre-validates: ≤10MB, MP3/WAV/M4A, ≥16kHz, 10-20s recommended.
    """
    series_id: str
    audio_url: str
    label: str
    target_model: str = "cosyvoice-v3.5-plus"


@router.post("/voice/clone")
def voice_clone(request: VoiceCloneRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Create a custom voice by cloning a reference audio sample.

    Per Q15.2: stored at series level so any character in the series can
    pick from the clone via the VoicePickerModal '我的复刻' tab.
    """
    from .pipeline import CommandValidationError

    try:
        custom = pipeline.create_voice_clone(
            series_id=request.series_id,
            audio_url=request.audio_url,
            label=request.label,
            target_model=request.target_model,
        )
        return signed_response(custom, runtime=pipeline)
    except CommandValidationError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except StorageConflictError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/series/{series_id}/custom_voices")
def list_series_custom_voices(series_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Return all custom voices (clones + designs) in a series."""
    voices = pipeline.list_custom_voices(series_id)
    return signed_response(voices, runtime=pipeline)


@router.delete("/series/{series_id}/custom_voices/{voice_id}")
def delete_series_custom_voice(series_id: str, voice_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Remove a custom voice from a series.

    Note: does NOT delete on dashscope side (24h retention is best-effort).
    If a character has this voice_id bound, the binding becomes orphaned
    (frontend should warn before delete in v2).
    """
    removed = pipeline.delete_custom_voice(series_id, voice_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Custom voice not found")
    return signed_response({"removed": True}, runtime=pipeline)


# ─────────────────────────────────────────────────────────────
# PR-3i · Voice design endpoints
# Iterative pattern: preview → (tweak prompt) → preview → accept.
# Each preview mints a NEW voice on dashscope; only accept persists.
# ─────────────────────────────────────────────────────────────

class VoiceDesignPreviewRequest(BaseModel):
    voice_prompt: str
    preview_text: str = "你好，这是一段音色测试。请仔细听一听是否符合预期。"
    target_model: str = "cosyvoice-v3.5-plus"


@router.post("/voice/design/preview")
def voice_design_preview(request: VoiceDesignPreviewRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Mint a fresh design voice and return a preview audio URL.

    The user re-calls this with a tweaked voice_prompt to iterate.
    Returns: {voice_id, preview_url, target_model}.
    """
    try:
        result = pipeline.voice_design_preview(
            voice_prompt=request.voice_prompt,
            preview_text=request.preview_text,
            target_model=request.target_model,
        )
        return signed_response(result, runtime=pipeline)
    except StorageError:
        raise
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))


class VoiceDesignSaveRequest(BaseModel):
    series_id: str
    voice_id: str
    voice_prompt: str
    label: str
    target_model: str = "cosyvoice-v3.5-plus"


@router.post("/voice/design/accept")
def voice_design_accept(request: VoiceDesignSaveRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Persist a previewed design voice into series.custom_voices[]."""
    try:
        custom = pipeline.voice_design_save(
            series_id=request.series_id,
            voice_id=request.voice_id,
            voice_prompt=request.voice_prompt,
            label=request.label,
            target_model=request.target_model,
        )
        return signed_response(custom, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))


class VoiceDesignTranslateRequest(BaseModel):
    description: str


@router.post("/voice/design/translate")
def voice_design_translate(request: VoiceDesignTranslateRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """LLM helper: character.description → CosyVoice voice_prompt."""
    if not request.description.strip():
        raise HTTPException(status_code=400, detail="description is empty")
    try:
        voice_prompt = pipeline.translate_character_to_voice_prompt(request.description)
        return {"voice_prompt": voice_prompt}
    except StorageError:
        raise
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/projects/{script_id}/frames/{frame_id}/audio/state")
def get_dialogue_audio_state(script_id: str, frame_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Read current audio parameters without generating or migrating history."""
    from .pipeline import ProjectContextError

    try:
        payload = pipeline.read_dialogue_audio_state(script_id, frame_id)
        # Prepared text/options are synthesis inputs, even if they resemble an
        # object key. Only the declared media field may receive a display URL.
        signed_media = sign_media_refs_in_response({"audio_url": payload.get("audio_url")}, _runtime_uploader(pipeline))
        payload["audio_url"] = signed_media.get("audio_url")
        if signed_media.get("media_refs"):
            payload["media_refs"] = signed_media["media_refs"]
        return JSONResponse(payload, headers={"Cache-Control": "no-store"})
    except ProjectContextError as exc:
        raise HTTPException(status_code=404 if exc.not_found else 422, detail=str(exc))


class GenerateLineAudioRequest(DialogueAudioOptions):
    """Only supplied fields patch desired options; null resets inheritance."""


@router.post("/projects/{script_id}/frames/{frame_id}/audio", response_model=Script)
def generate_line_audio(script_id: str, frame_id: str, request: GenerateLineAudioRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Generates audio for a specific frame with parameters."""
    from .pipeline import ProjectContextError, ProjectGenerationError
    from .audio import UnsupportedAudioParameters

    try:
        updated_script = pipeline.generate_dialogue_line(
            script_id, frame_id,
            **request.model_dump(exclude_unset=True),
        )
        return signed_response(updated_script, runtime=pipeline)
    except UnsupportedAudioParameters as e:
        raise HTTPException(status_code=422, detail=e.detail)
    except ProjectContextError as e:
        raise HTTPException(status_code=404 if e.not_found else 422, detail=str(e))
    except ProjectGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─────────────────────────────────────────────────────────────
# PR-3k · Audio mix endpoints (BGM presets + per-script mix settings)
# Backs the Assembly Mix phase.
# ─────────────────────────────────────────────────────────────

@router.get("/bgm/presets")
def list_bgm_presets():
    """Return the BGM preset catalog. UI populates the Mix phase picker."""
    from .audio import get_bgm_presets
    return get_bgm_presets()


class AudioMixRequest(BaseModel):
    bgm_url: Optional[str] = None  # null clears bgm
    dialogue_volume: Optional[int] = None  # 0-100
    bgm_volume: Optional[int] = None
    sfx_volume: Optional[int] = None


@router.put("/projects/{script_id}/audio_mix", response_model=Script)
def update_audio_mix(script_id: str, request: AudioMixRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Patch explicitly supplied BGM and per-track mix fields for the final merge."""
    try:
        script = pipeline.update_audio_mix(script_id, request.model_dump(exclude_unset=True))
        return signed_response(script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


class DubPreviewRequest(BaseModel):
    video_task_id: str
    offset_ms: int = Field(0, ge=0, strict=True)


@router.post("/projects/{script_id}/frames/{frame_id}/dub/preview")
def preview_dub(script_id: str, frame_id: str, request: DubPreviewRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Generate a preview dub (cached Demucs + fast adelay+amix+mux)."""
    try:
        updated_script = pipeline.preview_dub(
            script_id, frame_id,
            video_task_id=request.video_task_id,
            offset_ms=request.offset_ms,
        )
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{script_id}/frames/{frame_id}/dub/apply")
def apply_dub(script_id: str, frame_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Promote current preview to official dubbed video."""
    try:
        updated_script = pipeline.apply_dub(script_id, frame_id)
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/projects/{script_id}/frames/{frame_id}/dub")
def revert_frame_dub(script_id: str, frame_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Revert dubbing — remove dubbed+preview, keep bg cache."""
    try:
        updated_script = pipeline.revert_dub(script_id, frame_id)
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/projects/{script_id}/dialogue_audio/batch")
def generate_dialogue_audio_batch(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Generate saved dialogue results and report generated/skipped/failed/no_voice."""
    from .pipeline import ProjectContextError

    try:
        script, stats, errors = pipeline.generate_dialogue_audio_batch(script_id)
        response_data = script.model_dump()
        response_data["_batch_stats"] = stats
        response_data["_batch_errors"] = errors
        return signed_response(response_data, runtime=pipeline)
    except ProjectContextError as e:
        raise HTTPException(status_code=404 if e.not_found else 422, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{script_id}/mix/generate_sfx", response_model=Script)
def generate_mix_sfx(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """SFX generation is not wired to a real provider/task boundary."""
    raise HTTPException(
        status_code=501,
        detail="SFX generation is not supported; no provider/task boundary is wired",
    )


@router.post("/projects/{script_id}/mix/generate_bgm", response_model=Script)
def generate_mix_bgm(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Generative BGM is unsupported; use BGM presets/uploads via audio_mix."""
    raise HTTPException(
        status_code=501,
        detail="Generative BGM is not supported; use BGM presets or upload audio via audio_mix",
    )


class ToggleFrameLockRequest(BaseModel):
    frame_id: str


@router.post("/projects/{script_id}/frames/toggle_lock", response_model=Script)
def toggle_frame_lock(script_id: str, request: ToggleFrameLockRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Toggles the locked status of a frame."""
    try:
        updated_script = pipeline.toggle_frame_lock(
            script_id,
            request.frame_id
        )
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class UpdateFrameRequest(BaseModel):
    frame_id: str
    expected_revision: int = Field(..., ge=0, strict=True)
    image_prompt: Optional[str] = None
    action_description: Optional[str] = None
    visual_description: Optional[str] = None
    dialogue: Optional[str] = None
    camera_angle: Optional[str] = None
    scene_id: Optional[str] = None
    character_ids: Optional[List[str]] = None
    reference_image_urls: Optional[List[str]] = Field(None, max_length=STORYBOARD_FRAME_MAX_REFERENCE_IMAGES)
    duration: Optional[int] = None
    shot_size: Optional[str] = None
    camera_movement_description: Optional[str] = None
    transition_hint: Optional[str] = None
    shot_type: Optional[Literal[
        "consistency_long", "action_hard", "emotion_closeup", "dialogue_av", "hero_cover", "filler"
    ]] = None
    urgency: Optional[Literal["high", "low"]] = None
    stage: Optional[Literal["draft", "final", "post"]] = None

@router.post("/projects/{script_id}/frames/update", response_model=Script)
def update_frame(script_id: str, request: UpdateFrameRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Updates frame data (prompt, scene, characters, etc.)."""
    try:
        updated_script = pipeline.update_frame(
            script_id,
            request.frame_id,
            expected_revision=request.expected_revision,
            image_prompt=request.image_prompt,
            action_description=request.action_description,
            visual_description=request.visual_description,
            dialogue=request.dialogue,
            camera_angle=request.camera_angle,
            scene_id=request.scene_id,
            character_ids=request.character_ids,
            reference_image_urls=request.reference_image_urls,
            duration=request.duration,
            shot_size=request.shot_size,
            camera_movement_description=request.camera_movement_description,
            transition_hint=request.transition_hint,
            shot_type=request.shot_type,
            urgency=request.urgency,
            stage=request.stage,
        )
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class AddFrameRequest(BaseModel):
    scene_id: Optional[str] = None
    action_description: str = ""
    camera_angle: str = "medium_shot"
    insert_at: Optional[int] = None

@router.post("/projects/{script_id}/frames", response_model=Script)
def add_frame(script_id: str, request: AddFrameRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Adds a new storyboard frame."""
    try:
        updated_script = pipeline.add_frame(
            script_id, 
            request.scene_id, 
            request.action_description, 
            request.camera_angle,
            request.insert_at
        )
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/projects/{script_id}/frames/{frame_id}", response_model=Script)
def delete_frame(script_id: str, frame_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Deletes a storyboard frame."""
    try:
        updated_script = pipeline.delete_frame(script_id, frame_id)
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class CopyFrameRequest(BaseModel):
    frame_id: str
    insert_at: Optional[int] = None

@router.post("/projects/{script_id}/frames/copy", response_model=Script)
def copy_frame(script_id: str, request: CopyFrameRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Copies a storyboard frame."""
    try:
        updated_script = pipeline.copy_frame(script_id, request.frame_id, request.insert_at)
        return signed_response(updated_script, runtime=pipeline)
    except StoryboardReferenceLimitError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class ReorderFramesRequest(BaseModel):
    frame_ids: List[str]

@router.put("/projects/{script_id}/frames/reorder", response_model=Script)
def reorder_frames(script_id: str, request: ReorderFramesRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Reorders storyboard frames."""
    try:
        updated_script = pipeline.reorder_frames(script_id, request.frame_ids)
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class UpsertContinuityLinkRequest(BaseModel):
    expected_revision: int = Field(..., ge=0, strict=True)
    from_frame_id: str = Field(..., min_length=1, max_length=128)
    to_frame_id: str = Field(..., min_length=1, max_length=128)
    ending_action: Optional[str] = Field(None, max_length=500)
    opening_action: Optional[str] = Field(None, max_length=500)
    shared_features: List[str] = Field(default_factory=list, max_length=12)
    inherit_ending_action: bool = False


class RemoveContinuityLinkRequest(BaseModel):
    expected_revision: int = Field(..., ge=0, strict=True)


@router.get("/projects/{script_id}/continuity")
def get_project_continuity(
    script_id: str,
    request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Read adjacent-shot continuity links with stale/scene/version warnings."""
    from .continuity import build_continuity_view

    check_project_access(script_id, request, active_pipeline)
    try:
        script = active_pipeline.read_committed_script(script_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JSONResponse(content=build_continuity_view(script))


@router.get("/projects/{script_id}/continuity/review")
def get_project_continuity_review(
    script_id: str,
    request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Read-only continuity review and local selected-video spec check."""
    from .continuity import build_continuity_review

    check_project_access(script_id, request, active_pipeline)
    try:
        script = active_pipeline.read_committed_script(script_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JSONResponse(content=build_continuity_review(script, active_pipeline))


@router.get("/projects/{script_id}/continuity/evidence")
def get_project_continuity_evidence(
    script_id: str,
    request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Extract read-only evidence frames from selected local shot videos."""
    from .continuity import build_continuity_evidence

    check_project_access(script_id, request, active_pipeline)
    try:
        script = active_pipeline.read_committed_script(script_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JSONResponse(content=build_continuity_evidence(script, active_pipeline))


@router.post("/projects/{script_id}/continuity/links", response_model=Script)
def upsert_continuity_link(
    script_id: str,
    payload: UpsertContinuityLinkRequest,
    request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Create or update a continuity link between adjacent shots."""
    from .continuity import ContinuityValidationError

    check_project_access(script_id, request, active_pipeline)
    try:
        updated_script = active_pipeline.upsert_continuity_link(
            script_id,
            payload.from_frame_id,
            payload.to_frame_id,
            expected_revision=payload.expected_revision,
            ending_action=payload.ending_action,
            opening_action=payload.opening_action,
            shared_features=payload.shared_features,
            inherit_ending_action=payload.inherit_ending_action,
        )
        return signed_response(updated_script, runtime=active_pipeline)
    except ContinuityValidationError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.code, "detail": str(exc)},
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except StorageError:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.delete(
    "/projects/{script_id}/continuity/links/{from_frame_id}/{to_frame_id}",
    response_model=Script,
)
def remove_continuity_link(
    script_id: str,
    from_frame_id: str,
    to_frame_id: str,
    payload: RemoveContinuityLinkRequest,
    request: Request,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Release a continuity link without changing shot media or tasks."""
    check_project_access(script_id, request, active_pipeline)
    try:
        updated_script = active_pipeline.remove_continuity_link(
            script_id,
            from_frame_id,
            to_frame_id,
            expected_revision=payload.expected_revision,
        )
        return signed_response(updated_script, runtime=active_pipeline)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except StorageError:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

class RenderFrameRequest(BaseModel):
    frame_id: str
    composition_data: Optional[Dict[str, Any]] = None
    prompt: str
    batch_size: int = Field(1, ge=1, strict=True)


@router.post("/projects/{script_id}/storyboard/render", response_model=Script)
def render_frame(script_id: str, request: RenderFrameRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Renders a specific frame using composition data (I2I)."""
    from .pipeline import CommandValidationError, ProjectContextError, ProjectGenerationError

    require_legacy_storyboard_render_billing(pipeline, script_id)
    try:
        logger.info(f"Rendering frame {request.frame_id}")
        
        updated_script = pipeline.generate_storyboard_render(
            script_id,
            request.frame_id,
            request.composition_data,
            request.prompt,
            request.batch_size
        )
        return signed_response(updated_script, runtime=pipeline)
    except CommandValidationError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ProjectContextError as e:
        raise HTTPException(status_code=404 if e.not_found else 422, detail=str(e))
    except ProjectGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        logger.exception(f"Error rendering frame {request.frame_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


class SelectVideoRequest(BaseModel):
    video_id: str


@router.post("/projects/{script_id}/frames/{frame_id}/import_video", status_code=201)
def import_shot_video(
    script_id: str, frame_id: str, request: Request, file: UploadFile = File(...),
    active_pipeline: Any = Depends(get_pipeline),
):
    from ...utils.media_probe import MediaProbeError

    check_project_access(script_id, request, active_pipeline)
    try:
        task = active_pipeline.import_shot_video(script_id, frame_id, file.file, max_bytes=100 * 1024 * 1024)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except MediaProbeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    response = signed_response(task.model_dump(mode="json"), runtime=active_pipeline)
    response.status_code = 201
    return response


@router.post("/projects/{script_id}/frames/{frame_id}/select_video", response_model=Script)
def select_video(script_id: str, frame_id: str, request: SelectVideoRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Selects a video variant for a specific frame."""
    try:
        updated_script = pipeline.select_video_for_frame(script_id, frame_id, request.video_id)
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{script_id}/frames/{frame_id}/auto_select_latest_video", response_model=Script)
def auto_select_latest_video(script_id: str, frame_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Auto-pick the latest completed video as this frame's active take.

    Idempotent; skipped when the frame is pinned (is_video_pinned=True).
    Frontend calls this on every task-completion poll so the freshly
    generated take surfaces on the hero — unless the user has explicitly
    pinned a different take.
    """
    try:
        updated_script = pipeline.auto_select_latest_video(script_id, frame_id)
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{script_id}/frames/{frame_id}/unpin_video", response_model=Script)
def unpin_video(script_id: str, frame_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Clear the manual pin; auto_select_latest_video resumes on next poll.

    Leaves selected_video_id / video_url untouched — the user keeps seeing
    the current take until a new generation produces a newer completed
    task.
    """
    try:
        updated_script = pipeline.unpin_video(script_id, frame_id)
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class ExtractLastFrameRequest(BaseModel):
    video_task_id: str


@router.post("/projects/{script_id}/frames/{frame_id}/extract_last_frame")
def extract_last_frame(script_id: str, frame_id: str, request: ExtractLastFrameRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Extract the last frame from a completed video and add it as a variant to the frame's rendered_image_asset."""
    try:
        updated_script = pipeline.extract_last_frame(script_id, frame_id, request.video_task_id)
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        logger.exception(f"Error extracting last frame: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{script_id}/frames/{frame_id}/upload_image")
def upload_frame_image(
    script_id: str,
    frame_id: str,
    file: UploadFile = File(...),
    active_pipeline: Any = Depends(get_pipeline),
):
    """Upload an image as a variant for a frame's rendered_image_asset."""
    file_path = None

    def cleanup_local_upload() -> None:
        if file_path and os.path.exists(file_path):
            try:
                os.unlink(file_path)
            except OSError:
                logger.warning("Could not remove rejected frame upload %s", file_path)

    try:
        # Save file locally first
        file_ext = _safe_upload_ext(file.filename)
        filename = f"{uuid.uuid4()}{file_ext}"
        upload_dir = Path(active_pipeline.data_dir) / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        file_path = str(upload_dir / filename)

        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        updated_script = active_pipeline.upload_frame_image(script_id, frame_id, file_path)
    except ValueError as e:
        cleanup_local_upload()
        raise HTTPException(status_code=404, detail=str(e))
    except StorageError:
        raise
    except Exception as e:
        logger.exception(f"Error uploading frame image: {e}")
        raise HTTPException(status_code=500, detail=str(e))

    return signed_response(updated_script, runtime=active_pipeline)


# Issue 10: T2I 首帧 upload — uploaded image is appended to the frame's
# t2i_image_urls history and becomes the active首帧 immediately, unlocking
# Step 2 (I2V generation). Whitelisted formats + 8 MB cap reflect that this
# is a user-facing creator upload, not an arbitrary file store.
_T2I_UPLOAD_MAX_BYTES = 8 * 1024 * 1024
_T2I_UPLOAD_ALLOWED_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


@router.post("/projects/{script_id}/frames/{frame_id}/upload_t2i")
async def upload_t2i_frame(
    script_id: str,
    frame_id: str,
    file: UploadFile = File(...),
    active_pipeline: Any = Depends(get_pipeline),
):
    """Upload an external image as a T2I首帧 candidate for an I2V flow.

    Validation:
      - ≤ 8 MB (rejected with 413 to differentiate from validation 400)
      - jpg/jpeg/png/webp only (rejected with 415)

    On success, returns the updated StoryboardFrame so the client can read
    back `t2i_image_urls` and `t2i_selected_index` without an extra round-
    trip. The uploaded image becomes the active首帧 (auto-selected).
    """
    try:
        original_name = (file.filename or "").strip()
        if not original_name:
            raise HTTPException(status_code=400, detail="No filename provided")
        ext = os.path.splitext(original_name)[1].lower()
        if ext not in _T2I_UPLOAD_ALLOWED_EXTS:
            raise HTTPException(
                status_code=415,
                detail=f"Unsupported file type {ext!r}. Allowed: {sorted(_T2I_UPLOAD_ALLOWED_EXTS)}",
            )

        # Stream-to-disk with explicit byte cap so we never load >8 MB
        # into memory if a client lies about Content-Length.
        filename = f"t2i_{uuid.uuid4().hex}{ext}"
        rel_path = os.path.join("uploads", filename)
        abs_path = str(Path(active_pipeline.data_dir) / rel_path)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        size = 0
        try:
            with open(abs_path, "wb") as buffer:
                while chunk := await file.read(64 * 1024):
                    size += len(chunk)
                    if size > _T2I_UPLOAD_MAX_BYTES:
                        buffer.close()
                        os.unlink(abs_path)
                        raise HTTPException(
                            status_code=413,
                            detail=f"File exceeds {_T2I_UPLOAD_MAX_BYTES // (1024 * 1024)} MB limit",
                        )
                    buffer.write(chunk)
        except HTTPException:
            raise
        except Exception as e:
            # Clean up partial file on any unexpected error
            if os.path.exists(abs_path):
                try:
                    os.unlink(abs_path)
                except OSError:
                    pass
            raise HTTPException(status_code=500, detail=f"Upload write failed: {e}")

        # `pipeline.upload_t2i_frame` synchronously serializes + writes the
        # whole projects.json (~50-500KB) — wrap in to_thread so we don't
        # block the event loop for the ~50ms write. Matches the pattern
        # used by create_project / reparse_project / analyze_script_for_styles.
        frame = await asyncio.to_thread(
            active_pipeline.upload_t2i_frame, script_id, frame_id, rel_path,
        )
        if frame is None:
            # Roll back the file — frame/script gone, no reference will exist
            if os.path.exists(abs_path):
                try:
                    os.unlink(abs_path)
                except OSError:
                    pass
            raise HTTPException(status_code=404, detail="Script or frame not found")
        return signed_response(frame, runtime=active_pipeline)
    except HTTPException:
        raise
    except StorageError:
        raise
    except Exception as e:
        logger.exception("upload_t2i_frame unexpected error")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{script_id}/merge", response_model=Script)
def merge_videos(script_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Merge all selected frame videos into final output"""
    try:
        merged_script = pipeline.merge_videos(script_id)
        return signed_response(merged_script, pipeline=pipeline, runtime=pipeline)
    except ValueError as e:
        # Known validation errors (no videos, etc.)
        logger.error(f"[MERGE ERROR] Validation failed: {e}")
        logger.exception("An error occurred")
        raise HTTPException(status_code=400, detail=str(e))
    except StorageError:
        raise
    except RuntimeError as e:
        # FFmpeg or processing errors
        logger.error(f"[MERGE ERROR] Runtime error: {e}")
        logger.exception("An error occurred")
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        logger.error(f"[MERGE ERROR] Unexpected error: {e}")
        logger.exception("An error occurred")
        raise HTTPException(status_code=500, detail=f"Merge failed: {str(e)}")


# ===== Export Endpoint =====

class ExportRequest(BaseModel):
    resolution: str = "1080p"
    format: str = "mp4"
    subtitles: str = "none"

@router.post("/projects/{script_id}/export")
def export_project(script_id: str, request: ExportRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Export project video by merging all selected frame videos.

    Currently delegates to the existing merge_videos pipeline.
    resolution/format/subtitles parameters are accepted but not yet applied
    (requires FFmpeg pipeline iteration).
    """
    try:
        script = pipeline.get_script(script_id)
        if not script:
            raise HTTPException(status_code=404, detail="Project not found")

        # Always run the guarded merge path. Existing merged URLs may have
        # been produced from older selected takes or mix settings, so they
        # are retained as files but not accepted as proof of current export.
        merged_script = pipeline.merge_videos(script_id)
        return signed_response({"url": merged_script.merged_video_url}, media_fields={"url"}, runtime=pipeline)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except StorageError:
        raise
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        logger.error(f"[EXPORT ERROR] {e}")
        logger.exception("An error occurred")
        raise HTTPException(status_code=500, detail=f"Export failed: {str(e)}")


# ===== Art Direction Endpoints =====

class AnalyzeStyleRequest(BaseModel):
    script_text: str


class SaveArtDirectionRequest(BaseModel):
    expected_revision: int = Field(..., ge=0, strict=True)
    selected_style_id: str
    style_config: Dict[str, Any]
    custom_styles: List[Dict[str, Any]] = []
    ai_recommendations: List[Dict[str, Any]] = []


class ClearArtDirectionRequest(BaseModel):
    expected_revision: int = Field(..., ge=0, strict=True)


@router.post("/projects/{script_id}/art_direction/analyze")
async def analyze_script_for_styles(script_id: str, request: AnalyzeStyleRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Analyze script content and recommend visual styles using LLM"""
    try:
        # Get the committed project view to ensure it exists and freeze prompt/model config.
        try:
            script, series, _ = pipeline.read_committed_project_view(script_id)
        except ValueError:
            raise HTTPException(status_code=404, detail="Script not found")
        if script is None:
            raise HTTPException(status_code=404, detail="Script not found")

        # Use LLM to analyze and recommend styles; to_thread keeps the loop free and
        # preserves the caller's credential and billing context.
        custom_style = getattr(getattr(script, "prompt_config", None), "style_analysis", "")
        style_model = _prompt_model_from_view(script, series, "style_model")
        call_kwargs = {"model": style_model} if style_model else {}
        recommendations = await asyncio.to_thread(
            pipeline.script_processor.analyze_script_for_styles, request.script_text, custom_style, **call_kwargs
        )

        return {"recommendations": recommendations}
    except HTTPException:
        raise
    except StorageError:
        raise
    except Exception as e:
        logger.exception("An error occurred")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{script_id}/art_direction/clear")
def clear_project_art_direction(script_id: str, request: ClearArtDirectionRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """R2V v2 Phase 2 — clear project-level art_direction so the
    episode falls back to series baseline (inherit). Used by the
    Style step '重置为系列' button."""
    try:
        return signed_response(
            pipeline.clear_art_direction(script_id, expected_revision=request.expected_revision),
            runtime=pipeline,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/projects/{script_id}/last_episode_summary")
def update_last_episode_summary(script_id: str, payload: dict,
    pipeline: Any = Depends(get_pipeline),
):
    """R2V v2 Phase P1-b — manually edit the cached AI summary.
    Body: {"ai_summary": "user-edited text"} or null to clear."""
    try:
        return signed_response(pipeline.update_last_episode_summary(script_id, payload.get("ai_summary")), runtime=pipeline)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/projects/{script_id}/art_direction/save", response_model=Script)
def save_art_direction(script_id: str, request: SaveArtDirectionRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Save Art Direction configuration to the project"""
    try:
        updated_script = pipeline.save_art_direction(
            script_id,
            request.selected_style_id,
            request.style_config,
            request.custom_styles,
            request.ai_recommendations,
            expected_revision=request.expected_revision,
        )
        return signed_response(updated_script, runtime=pipeline)
    except ValueError as e:
        raise _setting_http_error(e) from e
    except StorageError:
        raise
    except Exception as e:
        logger.exception("An error occurred")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/art_direction/presets")
def get_style_presets():
    """Get built-in style presets (v2: categories + presets)"""
    try:
        import json
        import os
        preset_file = os.path.join(os.path.dirname(__file__), "style_presets.json")

        if not os.path.exists(preset_file):
            return {"version": 2, "categories": [], "presets": []}

        with open(preset_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if isinstance(data, dict) and data.get("version") == 2:
                return data
            # Legacy fallback: plain array
            return {"version": 2, "categories": [], "presets": data if isinstance(data, list) else []}
    except Exception as e:
        logger.exception("Failed to load style presets")
        raise HTTPException(status_code=500, detail=str(e))


# NOTE: /storyboard/polish_prompt removed - use /storyboard/refine_prompt instead


def _get_custom_prompt(active_pipeline: Any, script_id: str, field: str) -> str:
    """Read a custom prompt with 3-level fallback: Episode → Series → system default.
    Returns empty string if result equals system default (so LLM method uses its built-in)."""
    if not script_id:
        return ""
    try:
        script, series, _ = active_pipeline.read_committed_project_view(script_id)
    except ValueError:
        return ""
    if not script:
        return ""
    effective = active_pipeline.get_effective_prompt(field, script, series)
    # If it's the system default, return empty so the LLM method uses its built-in default
    from .llm import DEFAULT_STORYBOARD_POLISH_PROMPT, DEFAULT_VIDEO_POLISH_PROMPT, DEFAULT_R2V_POLISH_PROMPT
    defaults = {
        "storyboard_polish": DEFAULT_STORYBOARD_POLISH_PROMPT,
        "video_polish": DEFAULT_VIDEO_POLISH_PROMPT,
        "r2v_polish": DEFAULT_R2V_POLISH_PROMPT,
    }
    if effective == defaults.get(field, ""):
        return ""
    return effective


def _prompt_model_from_view(script: Any, series: Any, field: str) -> str:
    """Resolve an episode/series prompt model with episode-first fallback."""
    for owner in (script, series):
        if owner is None:
            continue
        prompt_config = getattr(owner, "prompt_config", None)
        value = getattr(prompt_config, field, "") if prompt_config is not None else ""
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _get_polish_model_for_project(active_pipeline: Any, script_id: str) -> str:
    """Read polish_model with 3-level fallback: Episode.prompt_config → Series.prompt_config → "".
    Empty = LLMAdapter uses its default (qwen3.6-plus). The frontend's polish-model dropdown
    in PromptConfig modal writes here; backend just reads."""
    if not script_id:
        return ""
    try:
        script, series, _ = active_pipeline.read_committed_project_view(script_id)
    except ValueError:
        return ""
    if not script:
        return ""
    # Episode first
    ep_pc = getattr(script, "prompt_config", None)
    if ep_pc and getattr(ep_pc, "polish_model", ""):
        return ep_pc.polish_model
    # Series fallback
    if series:
        s_pc = getattr(series, "prompt_config", None)
        if s_pc and getattr(s_pc, "polish_model", ""):
            return s_pc.polish_model
    return ""


class PolishVideoPromptRequest(BaseModel):
    draft_prompt: str
    feedback: str = Field("", max_length=2000)  # User feedback for iterative refinement
    script_id: str = ""  # Optional: project ID to load custom prompt config
    # 迭代时传入上一次的 CN 作为双语锚点，让模型同步修改双语；首次留空。
    prev_cn: str = ""
    # I2V 模式：首帧图 URL(s)。Vision-capable polish 模型会真正看见图像并
    # 用其指导润色（光影、构图、被摄主体等）。空列表 = 纯文本润色。
    image_urls: List[str] = Field(default_factory=list, max_length=4)
    # 显式覆盖 polish 用的 LLM 模型；空 = 用 project / series PromptConfig
    # 的 polish_model（再 fallback 到 system default）。
    polish_model: str = ""


def _polish_error_response(err) -> Dict[str, Any]:
    """把 PolishError 转成统一的 502 响应体。
    model_echo 时附带原文双语供前端做 warning 渲染。"""
    body: Dict[str, Any] = {
        "reason": err.reason,
        "message_zh": err.message_zh,
        "message_en": err.message_en,
    }
    if err.prompt_cn:
        body["prompt_cn"] = err.prompt_cn
    if err.prompt_en:
        body["prompt_en"] = err.prompt_en
    return body


@router.post("/video/polish_prompt")
def polish_video_prompt(
    request: PolishVideoPromptRequest,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Polishes a video generation prompt using LLM. Returns bilingual prompts.

    NOTE: Defined as a SYNC handler on purpose. The body calls
    `processor.polish_video_prompt()` which makes a blocking HTTP call to
    DashScope (openai sync client). If declared `async def`, FastAPI would
    run it on the event loop itself — blocking ALL other endpoints for the
    10-30s LLM call (e.g. concurrent `GET /prompt_config` from the modal
    looks "stuck loading"). Sync handlers get auto-dispatched to anyio's
    threadpool, freeing the event loop for other requests.

    成功：200 + {prompt_cn, prompt_en}
    失败：502 + {reason, message_zh, message_en, prompt_cn?, prompt_en?}
      其中 reason ∈ {is_configured_false, api_error, json_parse_error,
                     missing_keys, model_echo}。
      model_echo 是 warning 性质（带原文双语），其余是 hard error。
    """
    from .llm import PolishError, ScriptProcessor
    try:
        custom_prompt = _get_custom_prompt(active_pipeline, request.script_id, "video_polish")
        # Polish model: request override → project/series PromptConfig → ""
        polish_model = request.polish_model or _get_polish_model_for_project(active_pipeline, request.script_id)
        processor = ScriptProcessor(output_root=str(active_pipeline.data_dir), env=active_pipeline.environment_snapshot())
        result = processor.polish_video_prompt(
            request.draft_prompt,
            request.feedback,
            custom_prompt,
            request.prev_cn,
            image_urls=request.image_urls or None,
            polish_model=polish_model,
        )
        return {
            "prompt_cn": result.get("prompt_cn", ""),
            "prompt_en": result.get("prompt_en", "")
        }
    except PolishError as e:
        logger.warning("polish_video_prompt failed: %s", e)
        raise HTTPException(status_code=502, detail=_polish_error_response(e))
    except StorageError:
        raise
    except Exception as e:
        logger.exception("polish_video_prompt unexpected error")
        raise HTTPException(status_code=500, detail=str(e))


class RefSlot(BaseModel):
    description: str  # Character name, e.g., "雷震", "白兔"


class PolishR2VPromptRequest(BaseModel):
    draft_prompt: str
    slots: List[RefSlot]
    feedback: str = Field("", max_length=2000)  # User feedback for iterative refinement
    script_id: str = ""  # Optional: project ID to load custom prompt config
    prev_cn: str = ""  # 双语锚点迭代用，首次留空
    # R2V 模式：用户挂载的 character1/2/3 参考图 URL(s)，让 vision 模型
    # 看清各角色实际形象。空列表 = 纯文本润色（兼容旧调用方）。
    image_urls: List[str] = Field(default_factory=list, max_length=9)
    polish_model: str = ""


@router.post("/video/polish_r2v_prompt")
def polish_r2v_prompt(
    request: PolishR2VPromptRequest,
    active_pipeline: Any = Depends(get_pipeline),
):
    """Polishes a R2V (Reference-to-Video) prompt using LLM. Returns bilingual prompts.
    错误约定同 /video/polish_prompt。
    SYNC handler on purpose — see polish_video_prompt for rationale."""
    from .llm import PolishError, ScriptProcessor
    try:
        custom_prompt = _get_custom_prompt(active_pipeline, request.script_id, "r2v_polish")
        polish_model = request.polish_model or _get_polish_model_for_project(active_pipeline, request.script_id)
        processor = ScriptProcessor(output_root=str(active_pipeline.data_dir), env=active_pipeline.environment_snapshot())
        slot_info = [{"description": s.description} for s in request.slots]
        result = processor.polish_r2v_prompt(
            request.draft_prompt,
            slot_info,
            request.feedback,
            custom_prompt,
            request.prev_cn,
            image_urls=request.image_urls or None,
            polish_model=polish_model,
        )
        return {
            "prompt_cn": result.get("prompt_cn", ""),
            "prompt_en": result.get("prompt_en", "")
        }
    except PolishError as e:
        logger.warning("polish_r2v_prompt failed: %s", e)
        raise HTTPException(status_code=502, detail=_polish_error_response(e))
    except StorageError:
        raise
    except Exception as e:
        logger.exception("polish_r2v_prompt unexpected error")
        raise HTTPException(status_code=500, detail=str(e))


# ===== Environment Configuration Endpoints =====

def _mulerun_login_session(request: Request):
    return request.app.state.mulerun_login_session


def _check_mulerun_cli_status(request: Request) -> bool:
    if shutil.which("mulerun") is None:
        return False
    env = request.app.state.runtime_environment.snapshot()
    if env.get("MULERUN_TOKEN"):
        return True
    return _mulerun_login_session(request).status()


@router.post("/config/mulerun-login", dependencies=[Depends(require_platform_config_admin)])
def trigger_mulerun_login(request: Request):
    """Open OAuth using only the current application's owned CLI profile."""
    if shutil.which("mulerun") is None:
        raise HTTPException(
            status_code=400,
            detail="MuleRun CLI 未安装。请在终端执行 npm i -g @mulerunai/cli，或直接在下方配置 MULEROUTER_API_KEY（推荐，免装 CLI）。"
        )
    try:
        started = _mulerun_login_session(request).start()
        return {"status": "ok", "message": "浏览器已打开，请完成登录" if started else "登录正在进行，请完成当前登录"}
    except Exception:
        # CLI failures must not echo tokens, command lines or profile contents.
        raise HTTPException(status_code=503, detail="无法启动当前环境的 MuleRun 登录，请重试") from None


@router.post("/config/mulerun-login/cancel", dependencies=[Depends(require_platform_config_admin)])
def cancel_mulerun_login(request: Request):
    """Cancel any active CLI login subprocess without closing the session permanently."""
    session = _mulerun_login_session(request)
    if session is not None:
        session.cancel()
    return {"status": "ok", "message": "已取消当前登录"}


# Credential-like env fields that must never be returned in plaintext.
SECRET_FIELDS = {
    "DASHSCOPE_API_KEY",
    "ALIBABA_CLOUD_ACCESS_KEY_ID",
    "ALIBABA_CLOUD_ACCESS_KEY_SECRET",
    "KLING_ACCESS_KEY",
    "KLING_SECRET_KEY",
    "VIDU_API_KEY",
    "MULEROUTER_API_KEY",
    "MINIMAX_API_KEY",
}

# Bullet sentinel: never appears in a real key, so the save path can detect an
# unchanged (still-masked) field and avoid overwriting the stored secret.
_MASK_CHAR = "\u2022"


def _mask_secret(value: Optional[str]) -> str:
    """Return a masked representation (bullets + last 4 chars) for a configured
    secret, or an empty string when it is unset. Never reveals the full value."""
    v = (value or "").strip()
    if not v:
        return ""
    if len(v) <= 4:
        return _MASK_CHAR * len(v)
    return _MASK_CHAR * 8 + v[-4:]


@router.get("/config/env", dependencies=[Depends(require_platform_config_admin)])
def get_env_config(request: Request):
    """Get current environment configuration.

    Secrets are masked (bullets + last 4 chars) and never returned in
    plaintext. `secrets_configured` reports which credential fields are set so
    the frontend can drive required-field / validation logic without the raw
    value. Non-secret config (OSS bucket/endpoint/base path, provider modes,
    endpoint overrides) is returned as-is."""
    env = request.app.state.runtime_environment.snapshot()
    try:
        from ...utils.endpoints import PROVIDER_DEFAULTS
        from ...utils.oss_utils import is_oss_enabled
        endpoint_overrides = {}
        for provider in PROVIDER_DEFAULTS:
            env_key = f"{provider}_BASE_URL"
            value = env.get(env_key)
            if value:
                endpoint_overrides[env_key] = value

        secrets_configured = {
            field: bool((env.get(field, "") or "").strip())
            for field in SECRET_FIELDS
        }

        return {
            # Masked secrets — never plaintext.
            "DASHSCOPE_API_KEY": _mask_secret(env.get("DASHSCOPE_API_KEY")),
            "ALIBABA_CLOUD_ACCESS_KEY_ID": _mask_secret(env.get("ALIBABA_CLOUD_ACCESS_KEY_ID")),
            "ALIBABA_CLOUD_ACCESS_KEY_SECRET": _mask_secret(env.get("ALIBABA_CLOUD_ACCESS_KEY_SECRET")),
            "KLING_ACCESS_KEY": _mask_secret(env.get("KLING_ACCESS_KEY")),
            "KLING_SECRET_KEY": _mask_secret(env.get("KLING_SECRET_KEY")),
            "VIDU_API_KEY": _mask_secret(env.get("VIDU_API_KEY")),
            "MULEROUTER_API_KEY": _mask_secret(env.get("MULEROUTER_API_KEY")),
            "MINIMAX_API_KEY": _mask_secret(env.get("MINIMAX_API_KEY")),
            # Non-secret config.
            "OSS_BUCKET_NAME": env.get("OSS_BUCKET_NAME", ""),
            "OSS_ENDPOINT": env.get("OSS_ENDPOINT", ""),
            "OSS_BASE_PATH": env.get("OSS_BASE_PATH", ""),
            "OSS_ENABLE": is_oss_enabled(env=env),
            "MULERUN_CLI_LOGGED_IN": _check_mulerun_cli_status(request),
            "KLING_PROVIDER_MODE": _normalize_provider_mode(env.get("KLING_PROVIDER_MODE")),
            "VIDU_PROVIDER_MODE": _normalize_provider_mode(env.get("VIDU_PROVIDER_MODE")),
            "PIXVERSE_PROVIDER_MODE": _normalize_provider_mode(env.get("PIXVERSE_PROVIDER_MODE")),
            "endpoint_overrides": endpoint_overrides,
            "secrets_configured": secrets_configured,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))





# ============================================
# Prop CRUD Endpoints
# ============================================

class CreatePropRequest(BaseModel):
    name: str
    description: str = ""

@router.post("/projects/{script_id}/props")
def create_prop(script_id: str, request: CreatePropRequest,
    http_request: Request,
    pipeline: Any = Depends(get_pipeline),
):
    """Creates a new prop in the project."""
    check_project_access(script_id, http_request, pipeline)
    try:
        return signed_response(pipeline.add_prop(script_id, request.name, request.description), runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/projects/{script_id}/props/{prop_id}")
def delete_prop(script_id: str, prop_id: str,
    pipeline: Any = Depends(get_pipeline),
):
    """Deletes a prop from the project."""
    try:
        return signed_response(pipeline.delete_prop(script_id, prop_id), runtime=pipeline)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ─────────────────────────────────────────────────────────────────────────────
# Document CRUD — Script Editor document persistence
# ─────────────────────────────────────────────────────────────────────────────

class SaveDocumentRequest(BaseModel):
    content: dict  # Tiptap JSON document
    expected_revision: Annotated[StrictInt, Field(ge=0)]
    create_snapshot: bool = False

    @field_validator("content")
    @classmethod
    def validate_finite_document_content(cls, value: dict) -> dict:
        try:
            serialize_json(value)
        except Exception as exc:
            raise ValueError("Document content must be finite JSON") from exc
        return value


class RestoreDocumentRequest(BaseModel):
    expected_revision: Annotated[StrictInt, Field(ge=0)]


class DocumentSnapshotInfo(BaseModel):
    project_id: str
    snapshot_id: str
    timestamp: str
    created_at: str
    revision: int
    size_bytes: int


def _document_store(pipeline: Any) -> DocumentStore:
    return DocumentStore(
        data_dir=pipeline.data_dir,
        writer_lock=getattr(pipeline, "_writer_lock", None),
        lock=getattr(pipeline, "_save_lock", None),
        runtime_check=pipeline.assert_storage_available,
        project_exists=pipeline.read_committed_script,
        mark_storage_failed=getattr(pipeline, "mark_storage_failed", None),
    )


def _raise_document_http_error(exc: ValueError) -> None:
    if isinstance(exc, UnsafeDocumentId):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if isinstance(exc, (DocumentProjectNotFound, DocumentNotFound)):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/projects/{project_id}/document")
def save_document(project_id: str, request: SaveDocumentRequest, pipeline: Any = Depends(get_pipeline)):
    """Save the Tiptap JSON document for a committed Studio project."""
    try:
        return _document_store(pipeline).save(
            project_id,
            request.content,
            expected_revision=request.expected_revision,
            create_snapshot=request.create_snapshot,
        )
    except ValueError as exc:
        _raise_document_http_error(exc)


@router.get("/projects/{project_id}/document")
def load_document(project_id: str, pipeline: Any = Depends(get_pipeline)):
    """Load the Tiptap JSON document envelope for a committed Studio project."""
    try:
        return _document_store(pipeline).load(project_id)
    except ValueError as exc:
        _raise_document_http_error(exc)


@router.get("/projects/{project_id}/document/snapshots")
def list_document_snapshots(project_id: str, pipeline: Any = Depends(get_pipeline)):
    """List all document snapshots, ordered by creation time descending."""
    try:
        return _document_store(pipeline).list_snapshots(project_id)
    except ValueError as exc:
        _raise_document_http_error(exc)


@router.post("/projects/{project_id}/document/snapshots")
def create_document_snapshot(project_id: str, pipeline: Any = Depends(get_pipeline)):
    """Create a uniquely named immutable snapshot of the current document."""
    try:
        return _document_store(pipeline).create_snapshot(project_id)
    except ValueError as exc:
        _raise_document_http_error(exc)


@router.post("/projects/{project_id}/document/snapshots/{timestamp}/restore")
def restore_document_snapshot(
    project_id: str,
    timestamp: str,
    request: RestoreDocumentRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Restore a validated snapshot into a new document revision."""
    try:
        return _document_store(pipeline).restore(project_id, timestamp, expected_revision=request.expected_revision)
    except ValueError as exc:
        _raise_document_http_error(exc)


# ═══════════════════════════════════════════════════════════════
# Document Import/Export
# ═══════════════════════════════════════════════════════════════


class ImportDocRequest(BaseModel):
    filename: StrictStr
    content: StrictStr  # base64 encoded file content
    file_type: Literal["fdx", "fountain", "txt"]

    @field_validator("file_type", mode="before")
    @classmethod
    def normalize_file_type(cls, value):
        if isinstance(value, str):
            return value.lower()
        return value


class ExportDocRequest(BaseModel):
    content: dict  # Tiptap JSON document
    format: Literal["pdf", "docx"]
    options: dict = Field(default_factory=dict)

    @field_validator("format", mode="before")
    @classmethod
    def normalize_format(cls, value):
        if isinstance(value, str):
            return value.lower()
        return value


def _parse_fdx(xml_text: str) -> dict:
    """Parse FDX (Final Draft XML) into Tiptap JSON."""
    import re
    from xml.etree.ElementTree import ParseError

    # defusedxml guards against entity-expansion attacks (XML bomb).
    # Hard dependency (declared in requirements.txt) so the parse path is
    # always the hardened one; no stdlib fallback.
    from defusedxml.ElementTree import fromstring as _xml_fromstring

    # Reject DTD/entity declarations outright (defense-in-depth;
    # FDX files never legitimately contain them)
    if "<!DOCTYPE" in xml_text or "<!ENTITY" in xml_text:
        raise HTTPException(status_code=400, detail="FDX XML with DTD/entity declarations is not allowed")

    FDX_TO_NODE: dict = {
        "Scene Heading": "sceneHeading",
        "Action": "action",
        "Character": "characterCue",
        "Dialogue": "dialogue",
        "Parenthetical": "parenthetical",
        "Transition": "transition",
    }

    try:
        root = _xml_fromstring(xml_text)
    except (ParseError, ValueError) as e:
        raise HTTPException(status_code=400, detail=f"Invalid FDX XML: {e}")

    content_nodes = []
    # Find all Paragraph elements (support both with and without Content wrapper)
    paragraphs = root.findall(".//Paragraph")

    for para in paragraphs:
        para_type = para.get("Type", "Action")
        node_type = FDX_TO_NODE.get(para_type, "action")

        # Extract text from Text elements
        texts = []
        for text_el in para.findall(".//Text"):
            text_content = text_el.text or ""
            style = text_el.get("Style", "")
            marks = []
            if "Bold" in style:
                marks.append({"type": "bold"})
            if "Italic" in style:
                marks.append({"type": "italic"})
            if "Underline" in style:
                marks.append({"type": "underline"})

            text_node: dict = {"type": "text", "text": text_content}
            if marks:
                text_node["marks"] = marks
            texts.append(text_node)

        if not texts:
            texts = [{"type": "text", "text": ""}]

        node: dict = {"type": node_type, "content": texts}

        # Add attributes for scene headings
        if node_type == "sceneHeading":
            full_text = "".join(t.get("text", "") for t in texts)
            match = re.match(r"^(INT|EXT|INT/EXT|I/E)[\./\s]", full_text, re.IGNORECASE)
            attrs: dict = {"id": str(uuid.uuid4())}
            if match:
                attrs["intExt"] = match.group(1).upper()
            node["attrs"] = attrs

        content_nodes.append(node)

    return {"type": "doc", "content": content_nodes}


def _parse_fountain(text: str) -> dict:
    """Parse Fountain format text into Tiptap JSON."""
    import re

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    content_nodes = []
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Empty lines - skip
        if not stripped:
            i += 1
            continue

        # Forced scene heading (starts with .)
        if stripped.startswith(".") and len(stripped) > 1 and not stripped.startswith(".."):
            heading_text = stripped[1:]
            match = re.match(r"^(INT|EXT|INT/EXT|I/E)[\./\s]", heading_text, re.IGNORECASE)
            attrs: dict = {"id": str(uuid.uuid4())}
            if match:
                attrs["intExt"] = match.group(1).upper()
            content_nodes.append({
                "type": "sceneHeading",
                "attrs": attrs,
                "content": [{"type": "text", "text": heading_text}],
            })
            i += 1
            continue

        # Scene heading: INT./EXT. pattern
        if re.match(r"^(INT|EXT|INT/EXT|I/E)[\./\s]", stripped, re.IGNORECASE):
            match = re.match(r"^(INT|EXT|INT/EXT|I/E)", stripped, re.IGNORECASE)
            attrs = {"id": str(uuid.uuid4())}
            if match:
                attrs["intExt"] = match.group(1).upper()
            content_nodes.append({
                "type": "sceneHeading",
                "attrs": attrs,
                "content": [{"type": "text", "text": stripped}],
            })
            i += 1
            continue

        # Transition: all caps ending with colon, or starts with >
        if stripped.startswith(">"):
            t_text = stripped[1:].strip()
            content_nodes.append({
                "type": "transition",
                "content": [{"type": "text", "text": t_text}],
            })
            i += 1
            continue

        if (
            stripped.isupper()
            and stripped.endswith(":")
            and len(stripped) > 2
            and not stripped.startswith("(")
        ):
            content_nodes.append({
                "type": "transition",
                "content": [{"type": "text", "text": stripped}],
            })
            i += 1
            continue

        # Character cue: all uppercase, preceded by empty line (check)
        # In Fountain spec: a line of all-uppercase text
        if (
            stripped.isupper()
            and len(stripped) > 1
            and not stripped.endswith(":")
            and (i == 0 or not lines[i - 1].strip())
        ):
            content_nodes.append({
                "type": "characterCue",
                "content": [{"type": "text", "text": stripped}],
            })
            i += 1

            # Following lines until empty line are dialogue/parenthetical
            while i < len(lines) and lines[i].strip():
                dline = lines[i].strip()
                if dline.startswith("(") and dline.endswith(")"):
                    content_nodes.append({
                        "type": "parenthetical",
                        "content": [{"type": "text", "text": dline}],
                    })
                else:
                    content_nodes.append({
                        "type": "dialogue",
                        "content": [{"type": "text", "text": dline}],
                    })
                i += 1
            continue

        # Default: Action
        content_nodes.append({
            "type": "action",
            "content": [{"type": "text", "text": stripped}],
        })
        i += 1

    return {"type": "doc", "content": content_nodes}


def _parse_txt(text: str) -> dict:
    """Parse plain text into Tiptap JSON (all as action nodes)."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    content_nodes = []

    for line in lines:
        if line.strip():
            content_nodes.append({
                "type": "action",
                "content": [{"type": "text", "text": line.strip()}],
            })

    if not content_nodes:
        content_nodes = [{"type": "action", "content": [{"type": "text", "text": ""}]}]

    return {"type": "doc", "content": content_nodes}


def _validate_tiptap_export_doc(doc: dict) -> dict:
    """Reject malformed Tiptap JSON before export formatting touches it."""
    try:
        serialize_json(doc)
    except StorageError as exc:
        raise HTTPException(status_code=422, detail="Document content must be finite JSON") from exc
    if doc.get("type") != "doc":
        raise HTTPException(status_code=422, detail="Expected a Tiptap document")
    pending = [doc]
    while pending:
        node = pending.pop()
        if not isinstance(node, dict):
            raise HTTPException(status_code=422, detail="Invalid document node")
        node_type = node.get("type")
        if node_type is not None and not isinstance(node_type, str):
            raise HTTPException(status_code=422, detail="Invalid document node type")
        if "text" in node and not isinstance(node["text"], str):
            raise HTTPException(status_code=422, detail="Invalid document text")
        children = node.get("content", [])
        if not isinstance(children, list):
            raise HTTPException(status_code=422, detail="Invalid document content")
        pending.extend(children)
    return doc


@router.post("/projects/{project_id}/document/import")
def import_document(project_id: str, req: ImportDocRequest, pipeline: Any = Depends(get_pipeline)):
    """Import FDX/Fountain/TXT file and convert to Tiptap JSON."""
    import base64
    import binascii

    try:
        _document_store(pipeline).ensure_project(project_id)
    except ValueError as exc:
        _raise_document_http_error(exc)

    try:
        raw_bytes = base64.b64decode(req.content, validate=True)
        text = raw_bytes.decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError) as e:
        raise HTTPException(status_code=400, detail=f"Failed to decode file content: {e}")

    file_type = req.file_type

    if file_type == "fdx":
        doc = _parse_fdx(text)
    elif file_type == "fountain":
        doc = _parse_fountain(text)
    else:
        doc = _parse_txt(text)

    return {"content": doc, "filename": req.filename, "file_type": file_type}


@router.post("/projects/{project_id}/document/export")
def export_document(project_id: str, req: ExportDocRequest, pipeline: Any = Depends(get_pipeline)):
    """Export Tiptap JSON to PDF/DOCX."""
    from fastapi.responses import Response

    try:
        _document_store(pipeline).ensure_project(project_id)
    except ValueError as exc:
        _raise_document_http_error(exc)

    doc = _validate_tiptap_export_doc(req.content)
    fmt = req.format

    # Helper to extract plain text from Tiptap doc
    def extract_text(node: dict) -> str:
        if node.get("text"):
            return node["text"]
        children = node.get("content", [])
        return "".join(extract_text(c) for c in children)

    def doc_to_lines(doc: dict) -> list:
        lines = []
        for node in doc.get("content", []):
            node_type = node.get("type", "action")
            text = extract_text(node)
            lines.append((node_type, text))
        return lines

    if fmt == "pdf":
        # Missing optional rendering dependencies are explicit failures.
        try:
            from reportlab.lib.pagesizes import letter
            from reportlab.lib.units import inch
            from reportlab.platypus import SimpleDocTemplate, Paragraph as RLParagraph
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.enums import TA_CENTER, TA_RIGHT
            import io

            buffer = io.BytesIO()
            doc_pdf = SimpleDocTemplate(buffer, pagesize=letter,
                                        leftMargin=1.5 * inch, rightMargin=1 * inch,
                                        topMargin=1 * inch, bottomMargin=1 * inch)

            styles = getSampleStyleSheet()
            styles.add(ParagraphStyle("SceneHeading", parent=styles["Heading3"],
                                      fontName="Helvetica-Bold", fontSize=12,
                                      spaceAfter=6, spaceBefore=18))
            styles.add(ParagraphStyle("CharacterCue", parent=styles["Normal"],
                                      fontName="Helvetica-Bold", fontSize=10,
                                      alignment=TA_CENTER, spaceBefore=12))
            styles.add(ParagraphStyle("DialogueStyle", parent=styles["Normal"],
                                      fontName="Helvetica", fontSize=10,
                                      leftIndent=1.5 * inch, rightIndent=1.5 * inch))
            styles.add(ParagraphStyle("TransitionStyle", parent=styles["Normal"],
                                      fontName="Helvetica-Bold", fontSize=10,
                                      alignment=TA_RIGHT, spaceBefore=12))

            story = []
            lines = doc_to_lines(doc)
            style_map = {
                "sceneHeading": "SceneHeading",
                "characterCue": "CharacterCue",
                "dialogue": "DialogueStyle",
                "transition": "TransitionStyle",
            }

            for node_type, text in lines:
                style_name = style_map.get(node_type, "Normal")
                story.append(RLParagraph(text or " ", styles[style_name]))

            doc_pdf.build(story)
            pdf_bytes = buffer.getvalue()
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": 'attachment; filename="script.pdf"'},
            )

        except ImportError as exc:
            raise HTTPException(status_code=503, detail="PDF export requires reportlab") from exc

    elif fmt == "docx":
        # Try python-docx, fallback to plain text
        try:
            from docx import Document as DocxDocument
            from docx.shared import Inches
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            import io

            document = DocxDocument()
            lines = doc_to_lines(doc)

            for node_type, text in lines:
                if node_type == "sceneHeading":
                    p = document.add_paragraph()
                    p.style = document.styles["Heading 3"]
                    run = p.add_run(text.upper())
                    run.bold = True
                elif node_type == "characterCue":
                    p = document.add_paragraph()
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    run = p.add_run(text.upper())
                    run.bold = True
                elif node_type == "dialogue":
                    p = document.add_paragraph()
                    p.paragraph_format.left_indent = Inches(1.5)
                    p.paragraph_format.right_indent = Inches(1.5)
                    p.add_run(text)
                elif node_type == "transition":
                    p = document.add_paragraph()
                    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    run = p.add_run(text.upper())
                    run.bold = True
                else:
                    document.add_paragraph(text)

            buffer = io.BytesIO()
            document.save(buffer)
            docx_bytes = buffer.getvalue()

            return Response(
                content=docx_bytes,
                media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                headers={"Content-Disposition": 'attachment; filename="script.docx"'},
            )

        except ImportError as exc:
            raise HTTPException(status_code=503, detail="DOCX export requires python-docx") from exc

    else:
        raise HTTPException(status_code=400, detail=f"Unsupported export format: {fmt}")


# ═══════════════════════════════════════════════════════════════
# Script Editor - Derivation Sync & Pipeline Integration
# ═══════════════════════════════════════════════════════════════


class SyncDerivationRequest(BaseModel):
    expected_revision: Annotated[StrictInt, Field(ge=0)]
    source_document_revision: Annotated[StrictInt, Field(ge=0)]
    scenes: List[Dict[str, Any]] = Field(default_factory=list)
    characters: List[Dict[str, Any]] = Field(default_factory=list)
    locations: List[StrictStr] = Field(default_factory=list)
    estimated_duration: StrictFiniteFloat = 0
    word_count: StrictInt = 0
    confidence_score: StrictFiniteFloat = 0

    @field_validator("scenes", "characters", "locations")
    @classmethod
    def validate_finite_derivation_payload(cls, value):
        try:
            serialize_json(value)
        except Exception as exc:
            raise ValueError("Derivation payload must be finite JSON") from exc
        return value

class DeriveGapEntity(BaseModel):
    type: Literal["character", "prop", "beat", "location"]
    name: StrictStr
    description: Optional[StrictStr] = None
    confidence: Annotated[float, Field(strict=True, allow_inf_nan=False, ge=0, le=1)]
    scene_index: Optional[Annotated[StrictInt, Field(ge=0)]] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Entity name must not be blank")
        return value.strip()


class DeriveGapsResponse(BaseModel):
    entities: List[DeriveGapEntity]
    cached: bool = False  # 是否来自缓存


class DeriveGapsRequest(BaseModel):
    already_extracted: Optional[Dict[str, List[str]]] = None  # {"scenes": [...], "characters": [...]}
    gaps: List[str] = Field(default_factory=lambda: ["characters", "props", "beats", "locations"])
    raw_text_blocks: Optional[List[StrictStr]] = None  # 原始文本块（可选，否则从项目文档读取）


class ConfirmShotBlockRequest(BaseModel):
    expected_revision: Annotated[StrictInt, Field(ge=0)]
    source_document_revision: Annotated[StrictInt, Field(ge=0)]
    shot_type: Optional[StrictStr] = None
    camera_movement: Optional[StrictStr] = None
    duration: Optional[StrictFiniteFloat] = None
    description: Optional[StrictStr] = None
    characters: List[StrictStr] = Field(default_factory=list)


class DeriveGapsLLMError(RuntimeError):
    """Raised when gap extraction cannot trust an LLM response."""


def _extract_tiptap_text_blocks(node: Any) -> List[str]:
    blocks: List[str] = []
    pending = [node]
    while pending:
        value = pending.pop()
        if not isinstance(value, dict):
            raise ValueError("Invalid document node")
        text = value.get("text")
        if text is not None and not isinstance(text, str):
            raise ValueError("Invalid document text")
        if text and text.strip():
            blocks.append(text.strip())
        children = value.get("content", [])
        if not isinstance(children, list):
            raise ValueError("Invalid document content")
        pending.extend(reversed(children))
    return blocks


@router.get("/projects/{project_id}/sync_derivation")
def get_sync_derivation(project_id: str, pipeline: Any = Depends(get_pipeline)):
    """Read the app-owned derivation sidecar revision and payload."""
    try:
        return _document_store(pipeline).load_derivation(project_id)
    except ValueError as exc:
        _raise_document_http_error(exc)


@router.post("/projects/{project_id}/sync_derivation")
def sync_derivation(project_id: str, req: SyncDerivationRequest, pipeline: Any = Depends(get_pipeline)):
    """Persist L1 derivation under the current app storage owner."""
    data = {
        "scenes": req.scenes,
        "characters": req.characters,
        "locations": req.locations,
        "estimated_duration": req.estimated_duration,
        "word_count": req.word_count,
        "confidence_score": req.confidence_score,
    }
    try:
        saved = _document_store(pipeline).save_derivation(
            project_id,
            data,
            expected_revision=req.expected_revision,
            source_document_revision=req.source_document_revision,
        )
    except ValueError as exc:
        _raise_document_http_error(exc)
    return {
        "status": "ok",
        "synced_at": saved["updated_at"],
        "revision": saved["revision"],
        "updated_at": saved["updated_at"],
        "source_document_revision": saved["source_document_revision"],
        "data": saved["data"],
    }


# ── derive_gaps helpers ──────────────────────────────────────────

def _build_derive_gaps_prompt(
    text_blocks: List[str],
    gaps: List[str],
    already_extracted: Dict[str, List[str]],
) -> str:
    """Construct the LLM prompt for incremental gap extraction."""
    text_content = "\n---\n".join(text_blocks)

    already_section = ""
    if already_extracted:
        parts = []
        for k, v in already_extracted.items():
            parts.append(f"  - {k}: {', '.join(v)}")
        already_section = (
            "\n\n以下内容已被提取，请勿重复输出：\n" + "\n".join(parts)
        )

    gap_descriptions = {
        "characters": "角色（人物名称、简短描述）",
        "props": "道具（从动作描述中识别关键道具）",
        "beats": "节拍（场景中的情感转折点或关键节奏）",
        "locations": "地点（从场景描述中提取具体地点）",
    }
    requested = ", ".join(gap_descriptions.get(g, g) for g in gaps)

    return f"""你是一名专业的剧本分析助手。请从以下文本中提取缺失的结构化信息。

需要提取的类型：{requested}
{already_section}

请以 JSON 对象返回结果，其中 entities 字段是数组，每个元素包含：
- type: 类型（"character" | "prop" | "beat" | "location"）
- name: 名称
- description: 简短描述（可选）
- confidence: 置信度 0.0-1.0
- scene_index: 关联场景序号（从 0 开始，可选）

仅返回包含 entities 的 JSON 对象，不要包含其他文字；没有结果时返回 {{"entities": []}}。

# 文本内容
{text_content}"""


def _call_llm_for_gaps(
    text_blocks: List[str],
    gaps: List[str],
    already_extracted: Dict[str, List[str]],
    *, env=None,
) -> List[DeriveGapEntity]:
    """Call LLM (Qwen) for incremental gap extraction with bounded request options."""
    from .llm_adapter import LLMAdapter
    from .llm import _strip_markdown_json

    adapter = LLMAdapter(**({"env": env} if env is not None else {}))
    if not adapter.is_configured:
        logger.warning("derive_gaps: LLM not configured")
        raise DeriveGapsLLMError("Gap extraction is not configured")

    prompt = _build_derive_gaps_prompt(text_blocks, gaps, already_extracted)
    messages = [{"role": "user", "content": prompt}]

    try:
        raw = adapter.chat(
            messages=messages,
            model=adapter._get_default_model(),
            response_format={"type": "json_object"},
            timeout=2,
            max_retries=0,
        )
    except Exception as exc:
        logger.error(f"derive_gaps: LLM call failed: {exc}")
        raise DeriveGapsLLMError("Gap extraction failed") from exc

    try:
        if not isinstance(raw, str):
            raise DeriveGapsLLMError("Malformed LLM response")
        raw = _strip_markdown_json(raw)
        data = json.loads(raw)
        if isinstance(data, dict):
            data = data.get("entities") if "entities" in data else data.get("items")
        if not isinstance(data, list):
            raise DeriveGapsLLMError("Malformed LLM response")
        return [DeriveGapEntity.model_validate(item) for item in data]
    except (json.JSONDecodeError, TypeError, ValidationError) as exc:
        logger.warning("derive_gaps: failed to parse LLM JSON response")
        raise DeriveGapsLLMError("Malformed LLM response") from exc


@router.post("/projects/{project_id}/derive_gaps")
def derive_gaps(project_id: str, req: DeriveGapsRequest, pipeline: Any = Depends(get_pipeline)):
    """L3 LLM incremental extraction from explicit text or the app-owned document."""
    store = _document_store(pipeline)
    try:
        if req.raw_text_blocks is not None:
            store.ensure_project(project_id)
            text_blocks = [block for block in req.raw_text_blocks if block.strip()]
        else:
            document = store.load(project_id)
            text_blocks = _extract_tiptap_text_blocks(document["content"])
    except ValueError as exc:
        _raise_document_http_error(exc)

    if not text_blocks:
        return DeriveGapsResponse(entities=[], cached=False)

    already = req.already_extracted or {}
    try:
        entities = _call_llm_for_gaps(text_blocks, req.gaps, already, env=pipeline.environment_snapshot())
    except DeriveGapsLLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    if req.already_extracted:
        entities = _filter_already_extracted(entities, req.already_extracted)

    return DeriveGapsResponse(entities=entities, cached=False)


def _filter_already_extracted(
    entities: List[DeriveGapEntity],
    already_extracted: Dict[str, List[str]],
    *, env=None,
) -> List[DeriveGapEntity]:
    """Remove entities whose name already appears in already_extracted."""
    known_names: set = set()
    for names_list in already_extracted.values():
        for n in names_list:
            known_names.add(n.strip().lower())
    return [e for e in entities if e.name.strip().lower() not in known_names]


@router.get("/projects/{project_id}/shot_blocks")
def get_shot_blocks(project_id: str, pipeline: Any = Depends(get_pipeline)):
    """Read the app-owned shot-block sidecar revision and blocks."""
    try:
        return _document_store(pipeline).load_shot_blocks(project_id)
    except ValueError as exc:
        _raise_document_http_error(exc)


@router.post("/projects/{project_id}/shot_blocks/{shot_id}/confirm")
def confirm_shot_block(
    project_id: str,
    shot_id: str,
    req: ConfirmShotBlockRequest,
    pipeline: Any = Depends(get_pipeline),
):
    """Confirm a ShotBlock in app-owned sidecar storage."""
    block = {
        "shot_type": req.shot_type,
        "camera_movement": req.camera_movement,
        "duration": req.duration,
        "description": req.description,
        "characters": req.characters,
    }
    try:
        return _document_store(pipeline).confirm_shot_block(
            project_id,
            shot_id,
            block,
            expected_revision=req.expected_revision,
            source_document_revision=req.source_document_revision,
        )
    except ValueError as exc:
        _raise_document_http_error(exc)


# Compatible Uvicorn entry point; importing this object never starts its runtime.
app = create_app(recover_orphan_tasks=True, setup_logs=True)
