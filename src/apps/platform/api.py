"""FastAPI router for the creator platform.

The router is only mounted when ``LUMENX_PLATFORM_ENABLED=true``. Other
payment flows write simulated ledger entries for business-flow testing; credit
recharge orders use signed Alipay page-pay callbacks only when configured.
"""

from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import PlainTextResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from .service import PlatformError, PlatformService
from .contracts import TaskStatus

router = APIRouter()
bearer = HTTPBearer(auto_error=False)


def service(request: Request) -> PlatformService:
    current = getattr(request.app.state, "platform_service", None)
    if current is None:
        current = PlatformService()
        request.app.state.platform_service = current
    return current


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), svc: PlatformService = Depends(service)) -> dict[str, Any]:
    if not credentials: raise HTTPException(401, "authentication required")
    try: return svc.authenticate(credentials.credentials)
    except PlatformError as exc: raise HTTPException(exc.status, detail={"code": exc.code, "message": exc.message}) from exc


def optional_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), svc: PlatformService = Depends(service)) -> dict[str, Any] | None:
    if not credentials: return None
    try: return svc.authenticate(credentials.credentials)
    except Exception: return None


def admin_user(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    if user.get("role") != "admin":
        raise HTTPException(403, detail={"code": "forbidden", "message": "admin role required"})
    return user


def handle(fn):
    try: return fn()
    except PlatformError as exc: raise HTTPException(exc.status, detail={"code": exc.code, "message": exc.message}) from exc


class RegisterIn(BaseModel):
    username: str = Field(min_length=2, max_length=50)
    password: str = Field(min_length=12, max_length=200)
    email: str | None = None
    invite_code: str = Field(default="", max_length=64)


class LoginIn(BaseModel): username: str; password: str
class UserProfileUpdateIn(BaseModel): email: str | None = Field(default=None, max_length=120)
class RegistrationInviteIn(BaseModel):
    code: str | None = Field(default=None, min_length=6, max_length=64)
    max_uses: int = Field(default=1, ge=1, le=100000)
    expires_at: str | None = None
class CompetitionIn(BaseModel):
    title: str; slug: str; description: str = ""; rules_markdown: str = ""; whitelist_required: bool = True; allocated_credits: int = Field(default=0, ge=0); status: str = "draft"; enroll_deadline: str | None = None; submit_deadline: str | None = None
class WhitelistIn(BaseModel): user_id: str; invite_code: str | None = None
class ArtifactIn(BaseModel):
    product: str | None = Field(default=None, pattern=r"^(studio|atelier)$")
    artifact_id: str; artifact_version: str; sha256: str = Field(pattern=r"^[0-9a-f]{64}$"); media_type: str | None = None; project_id: str; project_title_snapshot: str | None = None; title: str | None = None; description: str = ""
class TaskIn(BaseModel):
    title: str
    category: str
    brief_markdown: str
    bounty_cents: int = Field(ge=0)
    deadline: str
    required_level: str = "standard"
    status: str = "draft"
    demand_type: str = "ai_drama"
    deliverable_specs_json: str | dict[str, Any] = "{}"
    budget_mode: str = "fixed"
    budget_min_cents: int = 0
    budget_max_cents: int = 0
    settlement_mode: str = "one_time"
    milestone_specs_json: str | list[Any] = "[]"
    copyright_terms_json: str | dict[str, Any] = "{}"
    acceptance_criteria_json: str | list[Any] = "[]"
    reference_media_json: str | list[Any] = "[]"
    client_name: str = ""
    level_tier: str = "standard"
class DeliveryIn(ArtifactIn): delivery_note: str = ""
class ReviewIn(BaseModel): approved: bool; feedback: str = ""
class ConvertCreditsIn(BaseModel):
    amount_cents: int = Field(gt=0, le=2**53 - 1)
    expected_credits_per_yuan: int | None = Field(default=None, ge=1, le=1_000_000)


class ComputeCenterSettingsIn(BaseModel):
    endpoint: str = Field(max_length=2048)
    credits_per_yuan: int = Field(ge=1, le=1_000_000)
    api_key: SecretStr | None = Field(default=None, max_length=4096)

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, value: str) -> str:
        value = value.strip()
        if not value:
            return ""
        parts = urlsplit(value)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                or parts.query or parts.fragment or any(char.isspace() for char in value)):
            raise ValueError("Use an HTTPS endpoint without credentials, query or fragment")
        return value.rstrip("/")
class WithdrawalIn(BaseModel): amount_cents: int = Field(gt=0); payout_channel: str = Field(default="alipay"); account_info: str = Field(min_length=2, max_length=120)
class ExamIn(BaseModel): prompt: str; version: str
class CourseIn(BaseModel): title: str; description: str = ""; video_url: str = ""
class TemplateIn(BaseModel): title: str; source_project_id: str; version: str = "1"; metadata: dict[str, Any] = {}
class ForkIn(BaseModel): fork_project_id: str
class ApplyIn(BaseModel): exam_id: str; artifact: ArtifactIn
class CertReviewIn(BaseModel): approved: bool; score: float | None = None; feedback: str = ""
class SubmissionReviewIn(BaseModel): approved: bool; score: float | None = None; award_title: str | None = None
class CreditEstimateIn(BaseModel): provider: str; model: str; prompt_tokens: int = Field(ge=0); completion_tokens: int = Field(ge=0)
class MediaCreditEstimateIn(BaseModel): provider: str; model: str; media_kind: str; units: int = Field(gt=0)
class CreditGrantIn(BaseModel): user_id: str; amount_credits: int = Field(gt=0); reason: str = Field(min_length=1, max_length=200); idempotency_key: str = Field(min_length=8, max_length=200)
class MediaPricingIn(BaseModel):
    provider: str = Field(min_length=1, max_length=50)
    model: str = Field(min_length=1, max_length=100)
    media_kind: str = Field(pattern=r"^(image|video|audio)$")
    credits_per_unit: int = Field(ge=1, le=1_000_000_000)
    pricing_version: str | None = Field(default=None, max_length=100)
class CreditReservationIn(BaseModel): estimated_credits: int = Field(gt=0); generation_id: str = Field(min_length=1, max_length=200); pricing_version: str = Field(min_length=1, max_length=100); idempotency_key: str = Field(min_length=8, max_length=200); product: str | None = Field(default=None, pattern=r"^(studio|atelier)$"); project_id: str | None = Field(default=None, min_length=1, max_length=128)
class CreditSettleIn(BaseModel): actual_credits: int = Field(ge=0)
class RechargeOrderIn(BaseModel): amount_cents: int = Field(ge=100, le=10_000_000)
class CredentialIn(BaseModel): provider: str = Field(min_length=1, max_length=50); label: str = Field(min_length=1, max_length=80); api_key: str = Field(min_length=16, max_length=8192)
class ProjectBindingIn(BaseModel):
    user_id: str = Field(min_length=1, max_length=128)
    product: str = Field(pattern=r"^(studio|atelier)$")
    project_id: str = Field(min_length=1, max_length=128)
    storage_id: str | None = Field(default=None, min_length=1, max_length=128)
class CredentialRotateIn(BaseModel): api_key: str = Field(min_length=16, max_length=8192)
class SkillManifestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=3, max_length=64)
    version: str = Field(min_length=1, max_length=32)
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=280)
    category: str = Field(pattern=r"^(story|shot|review|sequence)$")
    prompt_template: str = Field(min_length=1, max_length=4000)
    expected_tools: list[str] = Field(default_factory=list, max_length=16)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
class SkillVersionIn(BaseModel):
    manifest: SkillManifestIn
    scope: str = "user"
    project_id: str | None = None
    parent_version: str | None = None
class SkillDraftIn(BaseModel):
    version: str = Field(min_length=1, max_length=32)
class SkillRunIn(BaseModel):
    project_id: str = Field(min_length=1, max_length=128)
    binding: dict[str, Any]
    input_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
class SkillFeedbackIn(BaseModel):
    project_id: str = Field(min_length=1, max_length=128)
    skill_name: str = Field(pattern=r"^[a-z][a-z0-9-]{2,63}$")
    skill_version: str = Field(min_length=1, max_length=32)
    skill_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision: str = Field(pattern=r"^(accepted|rejected|revision_requested)$")
    qc_score: float | None = Field(default=None, ge=0, le=1)
    note: str = Field(default="", max_length=2000)
    run_id: str | None = Field(default=None, max_length=128)
class SkillRunUpdateIn(BaseModel):
    status: str
    output_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    error_code: str | None = None
    worker_id: str | None = None
class SkillRunClaimIn(BaseModel):
    worker_id: str = Field(min_length=1, max_length=128)
    lease_seconds: int = Field(default=300, gt=0, le=3600)
class SkillWorkerIn(BaseModel):
    label: str = Field(min_length=1, max_length=80)
class SkillWorkerClaimIn(BaseModel):
    worker_token: str = Field(min_length=20)
    lease_seconds: int = Field(default=300, gt=0, le=3600)

class AdminUserUpdateIn(BaseModel):
    role: str | None = None
    is_active: bool | None = None
class XiangongyunVerifyIn(BaseModel):
    access_token: str = Field(min_length=16, max_length=500)

class AgentProfileUpdateIn(BaseModel):
    agency_type: str = Field(default="individual")
    institution_name: str = Field(default="")
    contact_name: str | None = None
    contact_phone: str | None = None
    notes: str | None = None

class AdminAgentUpdateIn(BaseModel):
    agency_type: str | None = None
    institution_name: str | None = None
    contact_name: str | None = None
    contact_phone: str | None = None
    discount_rate: float | None = Field(default=None, gt=0, le=1.0)
    commission_rate: float | None = Field(default=None, ge=0, le=1.0)
    status: str | None = None
    notes: str | None = None

class AgentPurchaseIn(BaseModel):
    quantity: int = Field(gt=0, le=1000)
    title: str = Field(min_length=1, max_length=120)
    package_type: str = "standard"
    expires_at: str | None = None

class AgentInviteNoteIn(BaseModel):
    student_note: str = Field(max_length=200)

class StudentConsumptionIn(BaseModel):
    student_user_id: str
    amount_cents: int = Field(gt=0)
    source_type: str = "order"
    source_id: str | None = None
    description: str = ""


class RegistrationInviteSettingIn(BaseModel):
    required: bool


IdempotencyKey = Header(..., alias="Idempotency-Key", min_length=8, max_length=200)


@router.get("/auth/config")
def get_auth_config(svc: PlatformService = Depends(service)):
    return {"registration_invite_required": svc.is_registration_invite_required()}

@router.get("/admin/settings")
def get_admin_settings(user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return {"registration_invite_required": svc.is_registration_invite_required()}

@router.post("/admin/settings/registration-invite")
def update_registration_invite_setting(body: RegistrationInviteSettingIn, user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return handle(lambda: {"registration_invite_required": svc.set_registration_invite_required(user, body.required)})

@router.get("/admin/compute-center")
def get_compute_center(user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.compute_center_settings(user))

@router.put("/admin/compute-center")
def save_compute_center(body: ComputeCenterSettingsIn, user=Depends(admin_user), svc: PlatformService = Depends(service)):
    key = body.api_key.get_secret_value().strip() if body.api_key is not None else None
    if key and not body.endpoint:
        raise HTTPException(422, "配置算力中心密钥前，请填写服务地址。")
    return handle(lambda: svc.set_compute_center_settings(user, body.endpoint, body.credits_per_yuan, key))

@router.post("/admin/credits/grants")
def admin_credit_grant(body: CreditGrantIn, user=Depends(admin_user), svc: PlatformService = Depends(service)):
    reason = body.reason.strip()
    if not reason or body.amount_credits > 1_000_000_000:
        raise HTTPException(422, "请填写发放原因及有效积分数量。")
    return handle(lambda: svc.grant_credits(user, body.user_id, body.amount_credits, reason, body.idempotency_key))

@router.get("/admin/media-pricing")
def admin_media_pricing(user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return svc.media_pricing()

@router.put("/admin/media-pricing")
def save_admin_media_pricing(body: MediaPricingIn, user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.set_media_pricing(user, body.provider, body.model, body.media_kind, body.credits_per_unit, body.pricing_version))

@router.post("/auth/register")
def register(request: Request, body: RegisterIn, svc: PlatformService = Depends(service)):
    test_access_code_hash = getattr(request.state, "lumenx_test_access_code_hash", None)
    return handle(lambda: svc.register(body.username, body.password, body.email, invite_code=body.invite_code, test_access_code_hash=test_access_code_hash))

@router.post("/auth/invites")
def create_registration_invite(body: RegistrationInviteIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.create_registration_invite(user, body.code, body.max_uses, body.expires_at))

@router.get("/auth/invites")
def list_registration_invites(user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.list_registration_invites(user))

@router.get("/agent/profile")
def get_agent_profile(user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.get_agent_profile(user))

@router.put("/agent/profile")
def update_agent_profile(body: AgentProfileUpdateIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.upsert_agent_profile(
        user,
        agency_type=body.agency_type,
        institution_name=body.institution_name,
        contact_name=body.contact_name,
        contact_phone=body.contact_phone,
        notes=body.notes,
    ))

@router.post("/agent/invites/purchase")
def purchase_agent_invites(body: AgentPurchaseIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.purchase_agent_invites(user, body.quantity, body.title, body.package_type, body.expires_at))

@router.get("/agent/batches")
def list_agent_batches(user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.list_agent_batches(user))

@router.get("/agent/invites")
def list_agent_invites(batch_id: str | None = None, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.list_agent_invites(user, batch_id=batch_id))

@router.patch("/agent/invites/{invite_id}/note")
def update_agent_invite_note(invite_id: str, body: AgentInviteNoteIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.update_agent_invite_note(user, invite_id, body.student_note))

@router.get("/agent/students")
def list_agent_students(user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.list_agent_students(user))

@router.get("/agent/commissions")
def list_agent_commissions(user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.list_agent_commissions(user))

@router.post("/agent/consumption")
def record_student_consumption(body: StudentConsumptionIn, user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.record_user_consumption(
        student_user_id=body.student_user_id,
        amount_cents=body.amount_cents,
        source_type=body.source_type,
        source_id=body.source_id,
        description=body.description,
    ))

@router.get("/admin/agents")
def admin_list_agents(user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.admin_list_agents(user))

@router.put("/admin/agents/{user_id}")
def admin_update_agent(user_id: str, body: AdminAgentUpdateIn, user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.upsert_agent_profile(
        user,
        agency_type=body.agency_type or "individual",
        institution_name=body.institution_name or "",
        contact_name=body.contact_name,
        contact_phone=body.contact_phone,
        discount_rate=body.discount_rate,
        commission_rate=body.commission_rate,
        status=body.status,
        notes=body.notes,
        target_user_id=user_id,
    ))

@router.post("/auth/login")
def login(body: LoginIn, svc: PlatformService = Depends(service)): return handle(lambda: svc.login(body.username, body.password))

@router.get("/auth/me")
def me(user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: {**user, "wallet": svc.wallet(user)})

@router.patch("/auth/me")
def update_me(body: UserProfileUpdateIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.update_user_email(user, body.email))

@router.post("/auth/logout")
def logout(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), svc: PlatformService = Depends(service)):
    if credentials: svc.logout(credentials.credentials)
    return {"status": "logged_out"}

@router.get("/admin/overview")
def admin_overview(user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return svc.admin_overview(user)

@router.get("/admin/users")
def admin_users(query: str = "", role: str | None = None, active: bool | None = None, limit: int = 50, offset: int = 0, user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return svc.admin_users(user, query=query, role=role, active=active, limit=limit, offset=offset)

@router.patch("/admin/users/{user_id}")
def admin_update_user(user_id: str, body: AdminUserUpdateIn, user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.admin_update_user(user, user_id, role=body.role, is_active=body.is_active))

@router.get("/admin/audit-events")
def admin_audit_events(limit: int = 100, offset: int = 0, user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return svc.admin_audit_events(user, limit=limit, offset=offset)

@router.post("/admin/project-bindings")
def admin_bind_project(body: ProjectBindingIn, user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.bind_project(user, user_id=body.user_id, product=body.product, project_id=body.project_id, storage_id=body.storage_id))

@router.get("/admin/project-bindings")
def admin_project_bindings(user_id: str | None = None, product: str | None = None, include_revoked: bool = False, user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.list_project_bindings(user, user_id=user_id, product=product, include_revoked=include_revoked))

@router.post("/admin/project-bindings/{binding_id}/revoke")
def admin_revoke_project_binding(binding_id: str, user=Depends(admin_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.revoke_project_binding(user, binding_id))

@router.post("/xiangongyun/verify")
def verify_xiangongyun(body: XiangongyunVerifyIn, idempotency_key: str = IdempotencyKey, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.xiangongyun_verify(user, body.access_token, idempotency_key=idempotency_key))

@router.get("/xiangongyun/status")
def xiangongyun_status(user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.xiangongyun_status(user))

@router.delete("/xiangongyun/binding")
def clear_xiangongyun_binding(idempotency_key: str = IdempotencyKey, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.clear_xiangongyun_binding(user, idempotency_key=idempotency_key))

@router.get("/usage/tokens")
def token_usage(limit: int = 100, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return svc.token_usage(user, limit)

@router.get("/skills")
def skill_versions(name: str | None = None, project_id: str | None = None, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return svc.list_skill_versions(user, name=name, project_id=project_id)

@router.post("/skills/versions")
def create_skill_version(body: SkillVersionIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.create_skill_version(user, body.manifest.model_dump(), scope=body.scope, project_id=body.project_id, parent_version=body.parent_version))

@router.post("/skills/versions/{skill_version_id}/bind")
def bind_skill_version(skill_version_id: str, active: bool = True, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.bind_skill_version(user, skill_version_id, active=active))

@router.post("/skills/versions/{skill_version_id}/draft")
def clone_skill_version_as_draft(skill_version_id: str, body: SkillDraftIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.clone_skill_version_as_draft(user, skill_version_id, version=body.version))
@router.post("/skills/versions/{skill_version_id}/rollback")
def rollback_skill_binding(skill_version_id: str, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.rollback_skill_binding(user, skill_version_id))
@router.delete("/skills/versions/{skill_version_id}")
def delete_skill_version(skill_version_id: str, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.delete_skill_version(user, skill_version_id))
@router.get("/skills/versions/{skill_version_id}/diff")
def compare_skill_versions(skill_version_id: str, against_version_id: str, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.compare_skill_versions(user, skill_version_id, against_version_id))


@router.get("/skills/{name}/resolve")
def resolve_skill_version(name: str, project_id: str | None = None, user=Depends(current_user), svc: PlatformService = Depends(service)):
    resolved = svc.resolve_skill_version(user, name, project_id=project_id)
    if resolved is None: raise HTTPException(404, detail={"code": "skill_not_bound", "message": "Skill is not bound"})
    return resolved

@router.get("/skills/runs")
def skill_runs(project_id: str | None = None, limit: int = 50, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return svc.list_skill_runs(user, project_id=project_id, limit=limit)

@router.get("/skills/feedback")
def skill_feedback(project_id: str | None = None, skill_name: str | None = None, limit: int = 50, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return svc.list_skill_feedback(user, project_id=project_id, skill_name=skill_name, limit=limit)

@router.post("/skills/feedback")
def create_skill_feedback(body: SkillFeedbackIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.record_skill_feedback(user, project_id=body.project_id, skill_name=body.skill_name, skill_version=body.skill_version, skill_content_hash=body.skill_content_hash, decision=body.decision, qc_score=body.qc_score, note=body.note, run_id=body.run_id))

@router.post("/skills/runs")
def create_skill_run(body: SkillRunIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.create_skill_run(user, project_id=body.project_id, binding=body.binding, input_hash=body.input_hash))

@router.post("/skills/runs/{run_id}")
def update_skill_run(run_id: str, body: SkillRunUpdateIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.update_skill_run(user, run_id, status=body.status, output_hash=body.output_hash, error_code=body.error_code, worker_id=body.worker_id))

@router.post("/skills/runs/{run_id}/claim")
def claim_skill_run(run_id: str, body: SkillRunClaimIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.claim_skill_run(user, run_id, worker_id=body.worker_id, lease_seconds=body.lease_seconds))

@router.post("/skills/workers")
def register_skill_worker(body: SkillWorkerIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.register_skill_worker(user, body.label))

@router.post("/skills/runs/{run_id}/worker-claim")
def worker_claim_skill_run(run_id: str, body: SkillWorkerClaimIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.claim_skill_run_with_token(user, run_id, worker_token=body.worker_token, lease_seconds=body.lease_seconds))

@router.post("/skills/runs/{run_id}/heartbeat")
def heartbeat_skill_run(run_id: str, body: SkillWorkerClaimIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.heartbeat_skill_run(user, run_id, worker_token=body.worker_token, lease_seconds=body.lease_seconds))

@router.post("/skills/runs/recover-expired")
def recover_expired_skill_runs(user=Depends(current_user), svc: PlatformService = Depends(service)):
    return {"recovered": svc.recover_expired_skill_runs(user)}

@router.get("/credentials")
def credentials(user=Depends(current_user), svc: PlatformService = Depends(service)): return svc.list_credentials(user)

@router.post("/credentials")
def create_credential(body: CredentialIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.create_credential(user, body.provider, body.label, body.api_key))

@router.post("/credentials/{credential_id}/verify")
def verify_credential(credential_id: str, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.verify_credential(user, credential_id))

@router.post("/credentials/{credential_id}/rotate")
def rotate_credential(credential_id: str, body: CredentialRotateIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.rotate_credential(user, credential_id, body.api_key))

@router.post("/credentials/{credential_id}/revoke")
def revoke_credential(credential_id: str, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.revoke_credential(user, credential_id))

@router.get("/credits/pricing")
def credit_pricing(svc: PlatformService = Depends(service)): return svc.credit_pricing()

@router.get("/credits/media-pricing")
def media_credit_pricing(svc: PlatformService = Depends(service)): return svc.media_pricing()

@router.post("/credits/estimate")
def credit_estimate(body: CreditEstimateIn, svc: PlatformService = Depends(service)): return handle(lambda: svc.estimate_credits(body.provider, body.model, body.prompt_tokens, body.completion_tokens))

@router.post("/credits/media-estimate")
def media_credit_estimate(body: MediaCreditEstimateIn, svc: PlatformService = Depends(service)): return handle(lambda: svc.estimate_media_credits(body.provider, body.model, body.media_kind, body.units))

@router.get("/credits/balance")
def credit_balance(user=Depends(current_user), svc: PlatformService = Depends(service)): return svc.credit_balance(user)

@router.get("/credits/ledger")
def credit_ledger(limit: int = 100, user=Depends(current_user), svc: PlatformService = Depends(service)): return svc.credit_ledger(user, limit)

@router.post("/credits/recharge/orders")
def create_recharge_order(body: RechargeOrderIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.create_recharge_order(user, body.amount_cents))

@router.get("/credits/recharge/orders")
def list_recharge_orders(limit: int = 20, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return svc.list_recharge_orders(user, limit)

@router.get("/credits/recharge/orders/{order_id}")
def get_recharge_order(order_id: str, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.get_recharge_order(user, order_id))

@router.post("/payments/alipay/notify")
async def alipay_notify(request: Request, svc: PlatformService = Depends(service)):
    form = await request.form()
    params = {str(key): str(value) for key, value in form.items()}
    try:
        svc.handle_alipay_notify(params)
    except PlatformError:
        return PlainTextResponse("failure", status_code=400)
    return PlainTextResponse("success")

@router.post("/credits/grants")
def credit_grant(body: CreditGrantIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.grant_credits(user, body.user_id, body.amount_credits, body.reason, body.idempotency_key))

@router.post("/credits/reservations")
def credit_reserve(body: CreditReservationIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.reserve_credits(user, body.estimated_credits, body.generation_id, body.pricing_version, body.idempotency_key, product=body.product, project_id=body.project_id))

@router.post("/credits/reservations/{reservation_id}/settle")
def credit_settle(reservation_id: str, body: CreditSettleIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.settle_credits(user, reservation_id, body.actual_credits))

@router.post("/credits/reservations/{reservation_id}/release")
def credit_release(reservation_id: str, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.release_credits(user, reservation_id))

@router.get("/competitions")
def competitions(svc: PlatformService = Depends(service)): return svc.list_competitions()

@router.get("/competitions/{competition_id}")
def competition(competition_id: str, svc: PlatformService = Depends(service)): return handle(lambda: svc.competition(competition_id))

@router.get("/competitions/{competition_id}/leaderboard")
def leaderboard(competition_id: str, svc: PlatformService = Depends(service)): return svc.leaderboard(competition_id)

@router.post("/competitions")
def create_competition(body: CompetitionIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.create_competition(user, body.model_dump()))

@router.post("/competitions/{competition_id}/whitelist")
def whitelist(competition_id: str, body: WhitelistIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.whitelist(user, competition_id, body.user_id, body.invite_code))

@router.post("/competitions/{competition_id}/enroll")
def enroll(competition_id: str, invite_code: str | None = None, idempotency_key: str = Header(..., alias="Idempotency-Key"), user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.enroll(user, competition_id, invite_code, idempotency_key))

@router.post("/competitions/{competition_id}/submit")
def competition_submit(competition_id: str, body: ArtifactIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.submit_artifact(user, "competition", competition_id, body.model_dump()))

@router.post("/competitions/submissions/{submission_id}/review")
def review_submission(submission_id: str, body: SubmissionReviewIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.review_submission(user, submission_id, body.approved, body.score, body.award_title))

@router.get("/academy/courses")
def courses(svc: PlatformService = Depends(service)): return svc.list_courses()

@router.post("/academy/courses")
def add_course(body: CourseIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.add_course(user, body.model_dump()))

@router.get("/academy/templates")
def templates(svc: PlatformService = Depends(service)): return svc.list_templates()

@router.post("/academy/templates")
def add_template(body: TemplateIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.add_template(user, body.model_dump()))

@router.post("/academy/templates/{template_id}/fork")
def fork_template(template_id: str, body: ForkIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.fork_template(user, template_id, body.fork_project_id))

@router.post("/certifications/exams")
def create_exam(body: ExamIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.create_exam(user, body.prompt, body.version))

@router.get("/certifications/exam/prompt")
def exam_prompt(svc: PlatformService = Depends(service)): return svc.active_exam()

@router.post("/certifications/apply")
def apply_cert(body: ApplyIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.apply_certification(user, body.model_dump()))

@router.get("/certifications/status")
def cert_status(user=Depends(current_user), svc: PlatformService = Depends(service)): return svc.certification_status(user)

@router.post("/certifications/{application_id}/review")
def review_cert(application_id: str, body: CertReviewIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.review_certification(user, application_id, body.approved, body.score, body.feedback))

@router.get("/tasks/square")
def square(user=Depends(optional_user), svc: PlatformService = Depends(service)): return svc.task_square(user)

@router.post("/tasks")
def create_task(body: TaskIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.create_task(user, body.model_dump()))

@router.patch("/tasks/{task_id}")
def update_task(task_id: str, body: TaskIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.update_task(user, task_id, body.model_dump()))

@router.delete("/tasks/{task_id}")
def delete_task(task_id: str, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.delete_task(user, task_id))

@router.post("/tasks/{task_id}/claim")
def claim(task_id: str, idempotency_key: str = Header(..., alias="Idempotency-Key"), user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.claim_task(user, task_id, idempotency_key))

@router.get("/tasks/{task_id}/contract")
def task_contract(task_id: str, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.get_task_contract(user, task_id))

@router.post("/tasks/{task_id}/deliver")
def deliver(task_id: str, body: DeliveryIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.deliver_task(user, task_id, body.model_dump()))

@router.post("/tasks/{task_id}/start")
def start(task_id: str, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.start_task(user, task_id))

@router.post("/tasks/{task_id}/review")
def review(task_id: str, body: ReviewIn, user=Depends(current_user), svc: PlatformService = Depends(service)): return handle(lambda: svc.review_task(user, task_id, body.approved, body.feedback))

@router.get("/settlement/wallet")
def wallet(user=Depends(current_user), svc: PlatformService = Depends(service)): return svc.wallet(user)

@router.get("/settlement/transactions")
def transactions(user=Depends(current_user), svc: PlatformService = Depends(service)): return svc.transactions(user)

@router.post("/settlement/convert-credits")
def convert_credits(body: ConvertCreditsIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.convert_wallet_credits(user, body.amount_cents, body.expected_credits_per_yuan))

@router.get("/settlement/credit-exchange-rate")
def credit_exchange_rate(user=Depends(current_user), svc: PlatformService = Depends(service)):
    return {"credits_per_yuan": svc.wallet_exchange_rate()}

@router.post("/settlement/withdraw")
def withdraw(body: WithdrawalIn, user=Depends(current_user), svc: PlatformService = Depends(service)):
    return handle(lambda: svc.request_wallet_withdrawal(user, body.amount_cents, body.payout_channel, body.account_info))
