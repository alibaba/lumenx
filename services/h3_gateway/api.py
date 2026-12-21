"""Gateway v1 HTTP surface. Tenant authority comes exclusively from bearer bindings."""

import hashlib
import secrets

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from src.core.h3_gateway_contract import (
    TASK_ID_PATTERN,
    H3CreateRequest,
    H3ErrorCode,
    H3GatewayError,
    H3InputMedia,
    H3ModelCapabilities,
    H3ModelsResponse,
    error_from_code,
    validate_idempotency_key,
    validate_tenant_scope,
)
from src.utils.media_probe import probe_frozen_image
from src.utils.media_versions import MediaVersion

from .store import Store, single_task_guard

BASE = "/v1/video/generations"
MAX_IMAGE = 20 * 1024 * 1024


def failure(code, status, retryable=False):
    return JSONResponse(
        {
            "contract_version": "1",
            "error": {"code": code, "message": code, "retryable": retryable},
        },
        status_code=status,
    )


def decode(fields, upload, image):
    if set(fields) - H3CreateRequest.model_fields.keys():
        raise error_from_code(H3ErrorCode.INVALID_REQUEST)
    if fields.get("contract_version") != "1":
        raise error_from_code(H3ErrorCode.UNSUPPORTED_CONTRACT)
    if fields.get("model") != "xiangongyun-h3-r2v":
        raise error_from_code(H3ErrorCode.INVALID_MODEL)
    if fields.get("mode") != "reference-to-video":
        raise error_from_code(H3ErrorCode.INVALID_MODE)
    if fields.get("duration_sec") not in ("5", "15") or fields.get(
        "generate_audio", "true"
    ) not in ("true", "false"):
        raise error_from_code(H3ErrorCode.INVALID_REQUEST)
    fields["duration_sec"] = int(fields["duration_sec"])
    fields["generate_audio"] = fields.get("generate_audio", "true") == "true"
    digest = hashlib.sha256(image).hexdigest()
    try:
        reference = H3InputMedia(
            media_id=upload.filename,
            mime_type=upload.content_type,
            size_bytes=len(image),
            sha256=digest,
        )
        probe_frozen_image(
            MediaVersion(digest, len(image), "reference_image", 0, upload.content_type),
            image,
        )
    except ValueError:
        raise error_from_code(H3ErrorCode.INVALID_MEDIA) from None
    return H3CreateRequest(reference_image=reference, **fields)


def create_app(store: Store, tokens: dict[str, str], *, probe_only: bool = False):
    if not tokens or any(not token.strip() or not token.isascii() for token in tokens):
        raise ValueError("Missing Gateway credential binding")
    bindings = [
        (f"Bearer {key}".encode(), validate_tenant_scope(scope))
        for key, scope in tokens.items()
    ]
    app = FastAPI(
        docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False
    )

    @app.middleware("http")
    async def boundary(request, call_next):
        if request.url.path != "/v1/health":
            supplied = request.headers.get("authorization", "").encode()
            tenant = next(
                (
                    scope
                    for key, scope in bindings
                    if secrets.compare_digest(supplied, key)
                ),
                None,
            )
            if not tenant:
                return failure("unauthorized", 401)
            if request.headers.get("x-tenant-scope", tenant) != tenant:
                return failure("forbidden", 403)
            request.state.tenant = tenant
        try:
            return await call_next(request)
        except Exception:  # noqa: BLE001 - redact all unhandled HTTP errors at the service boundary
            return failure("provider_unavailable", 503, True)

    @app.exception_handler(H3GatewayError)
    async def contract_error(request, exc):
        return failure(exc.code, exc.status, exc.retryable)

    @app.exception_handler(HTTPException)
    @app.exception_handler(RequestValidationError)
    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return failure("invalid_request", getattr(exc, "status_code", 422))

    @app.get("/v1/health")
    def health():
        with store.connect() as db:
            if probe_only:
                db.execute("SET TRANSACTION READ ONLY")
                if not single_task_guard(db):
                    return failure("provider_unavailable", 503)
            db.execute("SELECT 1 FROM generation_tasks LIMIT 1")
        return {"contract_version": "1", "status": "ok"}

    @app.get("/v1/models")
    def models():
        if probe_only or store.profile:
            # Internal acceptance only until the Gateway profile passes G4.
            return H3ModelsResponse(models=())
        return H3ModelsResponse(
            models=(
                H3ModelCapabilities(
                    id="xiangongyun-h3-r2v",
                    release_stage="preview",
                    supported_modes=("reference-to-video",),
                    durations=(5, 15),
                    resolutions=("768p",),
                    dimensions={"768p": {"width": 1344, "height": 768}},
                    max_input_images=1,
                    audio_status="unverified",
                ),
            )
        )

    # With no instance binding, expose no task operations, including reads.
    if probe_only:
        return app

    @app.post(BASE)
    async def create(request: Request):
        key = validate_idempotency_key(request.headers.get("idempotency-key"))
        if not request.headers.get("content-type", "").startswith(
            "multipart/form-data;"
        ):
            return failure("invalid_request", 422)
        if int(request.headers.get("content-length", "-1")) not in range(
            1, MAX_IMAGE + 131073
        ):
            return failure("input_too_large", 413)
        async with request.form(
            max_files=1, max_fields=10, max_part_size=100000
        ) as form:
            fields = dict(form)
            if len(fields) != len(form.multi_items()):
                return failure("invalid_request", 422)
            upload = fields.pop("reference_image", None)
            if not isinstance(upload, UploadFile):
                return failure("invalid_media", 422)
            image = await upload.read(MAX_IMAGE + 1)
            if len(image) > MAX_IMAGE:
                return failure("input_too_large", 413)
            command = await run_in_threadpool(decode, fields, upload, image)
        return await run_in_threadpool(
            store.create, request.state.tenant, key, command, image
        )

    def identity(request, task_id):
        if not TASK_ID_PATTERN.fullmatch(task_id):
            raise error_from_code(H3ErrorCode.TASK_NOT_FOUND)
        return request.state.tenant, task_id

    @app.get(BASE + "/{task_id}")
    def get(request: Request, task_id: str):
        return store.get(*identity(request, task_id))

    @app.post(BASE + "/{task_id}/cancel")
    def cancel(request: Request, task_id: str):
        return store.cancel(*identity(request, task_id))

    @app.get(BASE + "/{task_id}/output")
    def download(request: Request, task_id: str):
        data = store.download(*identity(request, task_id))
        return Response(
            data, media_type="video/mp4", headers={"Cache-Control": "no-store"}
        )

    return app
