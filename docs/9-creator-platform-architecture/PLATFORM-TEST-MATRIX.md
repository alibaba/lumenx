# 创作者平台测试映射

本表只记录平台新增边界，不改变 Core/Studio/Atelier 的 F01–F44 编号。

| 能力 | 当前入口 | 代表测试 | 当前状态 |
|---|---|---|---|
| 角色集合与任务状态迁移 | `src/apps/platform/contracts.py` | `tests/test_platform_contracts.py::test_platform_roles_and_task_transitions_are_explicit` | Gate 0 合同通过 |
| 邀请码注册与消费 | `registration_invites`; `/api/platform/auth/register`; `/api/platform/auth/invites` | `tests/test_platform_service.py::test_registration_requires_single_use_invite_when_enabled`; `tests/test_platform_skill_api.py::test_registration_api_accepts_and_consumes_invite` | 生产默认强制邀请码；一次性消费、过期/次数限制和管理员生成已通过 |
| 测试会话首次注册免重复邀请码 | `platform_test_access_bindings`; AppAccess cookie → `/api/platform/auth/register` | `tests/test_platform_service.py::test_test_access_binding_bypasses_invite_once`; `tests/test_app_access_boundary.py::test_remote_test_code_exchanges_once_for_cookie_session` | 仅短码兑换会话可用；短码哈希与平台用户一对一持久化绑定，普通长令牌/匿名请求仍需邀请码 |
| artifact 不可变快照 | `src/apps/platform/contracts.py` | `tests/test_platform_contracts.py::test_artifact_snapshot_is_immutable_and_rejects_client_url_only_evidence` | Gate 0 合同通过 |
| Core artifact resolver 查找/解析合同 | `src/core/artifact_resolver.py` | `tests/test_artifact_resolver_contract.py`；`tests/test_core_dependency_boundaries.py` | S1 中性合同通过；产品 adapter 和平台服务注入边界已覆盖，真实组合根接线仍待完成 |
| Core product resolver dispatch | `src/core/artifact_resolver.py::ProductArtifactResolver` | `tests/test_artifact_resolver_contract.py::test_product_resolver_dispatches_by_explicit_product` | 按显式 product 分发通过；可注入 `PlatformService`，真实组合根接线仍待完成 |
| Studio/Atelier artifact resolver adapters | `src/apps/comic_gen/artifact_resolver.py`；`src/apps/atelier/artifact_resolver.py` | `tests/test_artifact_resolver_adapters.py`; `tests/test_platform_artifact_resolver_app.py`; `tests/test_platform_artifact_resolver_http.py` | 只读 adapter 合同、组合根装配、HTTP 提交和受管媒体验证闭包已通过；真实用户绑定与生产媒体现场仍待验收 |
| 显式平台项目绑定 | `platform_project_bindings`; `/api/platform/admin/project-bindings` | `tests/test_platform_project_bindings.py`; `tests/test_platform_artifact_resolver_app.py`; `tests/test_platform_artifact_resolver_http.py` | 管理员创建/撤销、用户隔离、storage_id 约束、API 管理边界和提交前 ownership 查询通过 |
| 项目级平台积分 reservation | `credit_reservations.product/project_id`; `/api/platform/credits/reservations` | `tests/test_platform_service.py::test_project_scoped_reservation_requires_active_binding_and_preserves_scope`; `test_project_scope_is_part_of_reservation_idempotency_contract`; `tests/test_platform_db.py` | 绑定门禁、项目身份账本元数据和 scope 幂等冲突已通过；旧无项目 reservation 兼容，真实商业生成入口尚未统一接线 |
| 供应商凭证与算力中心 | 「算力与凭证」标签页：普通用户「供应商凭证（我的）」，管理员额外「供应商凭证（平台）」「系统全局密钥（管理员）」；管理员配置及发放接口、钱包兑换 | `frontend/src/components/platform/AdminComputeTabs.spec.tsx`、`tests/test_platform_admin_api.py` | 验证标签页权限（普通用户看不到平台级标签页、管理员可见）、加密保存、积分发放去重，以及比例变更时重新确认 |
| 幂等上下文与整数分账本字段 | `src/apps/platform/contracts.py` | `tests/test_platform_contracts.py::test_idempotency_and_ledger_contracts_reject_invalid_values` | Gate 0 合同通过 |
| SQLite 迁移与恢复 | `src/apps/platform/db.py` | `tests/test_platform_db.py` | Sprint 1 第一切片通过 |
| 账户会话、撤销、角色授权 | `src/apps/platform/service.py` + `api.py` | `tests/test_platform_service.py::test_auth_session_revocation_and_password_policy` | Sprint 1 通过 |
| artifact 快照提交 | `PlatformService.submit_artifact` / `migrations/018_artifact_resolution_snapshots.sql` | `tests/test_platform_service.py::test_platform_submission_persists_injected_resolver_snapshot`; `test_injected_resolver_requires_product_locator`; `tests/test_platform_artifact_resolver_http.py` | 注入 resolver 时只持久化服务端快照；真实 FastAPI 路由已完成隔离端到端验证，生产平台用户绑定与发布仍待验收 |
| 赛事白名单与报名幂等 | `PlatformService.enroll` | `tests/test_platform_service.py::test_claim_is_idempotent_and_competition_whitelist_is_enforced` | 已通过 |
| 认证考核与创作者晋级 | `PlatformService.apply_certification` / `review_certification` | `tests/test_platform_service.py::test_certified_creator_claims_delivers_and_review_creates_simulated_ledger` | 已通过 |
| 赛事详情、榜单与评审 | `PlatformService.competition` / `leaderboard` / `review_submission` | service coverage pending | 已实现 |
| 课程、模板 Fork | `PlatformService.add_course` / `fork_template` | API/service smoke coverage pending | 已实现 |
| 任务原子认领、交付、评审 | `PlatformService.claim_task` / `deliver_task` / `review_task` | `tests/test_platform_service.py::test_certified_creator_claims_delivers_and_review_creates_simulated_ledger`；resolver 注入共用 `submit_artifact` 解析边界 | 旧流程已通过；交付在 resolver 注入后也写入服务端解析字段，真实平台用户绑定与生产发布仍待验收 |
| 模拟账本与余额重建 | `PlatformService.wallet` | `tests/test_platform_service.py::test_certified_creator_claims_delivers_and_review_creates_simulated_ledger` | 已通过 |
| 截止时间释放与账单查询 | `PlatformService.release_expired_tasks` / `transactions` | service coverage pending | 已实现 |
| 系统 Skill 默认加载与目录快照 | `src/apps/atelier/product_skills.py` | `tests/test_atelier_product_skills.py` | 已通过；仅静态系统 Skill |
| Skill 版本哈希与父版本关系 | `src/apps/platform/service.py` + `src/apps/atelier/skill_runtime.py` | `tests/test_platform_skill_api.py`, `tests/test_atelier_skill_runtime.py` | 已通过；manifest 哈希与运行绑定已校验 |
| 用户/项目 Skill 绑定与回滚 | `src/apps/platform/service.py` + `src/apps/platform/migrations/007_skill_registry.sql` + `015_skill_binding_history.sql` | `tests/test_platform_skill_api.py`, `tests/test_platform_db.py` | 已通过显式绑定、历史记录与回滚 |
| Skill 工具与成本权限交集 | `src/apps/atelier/skill_resolution.py` + Agent/Generation admission | `tests/test_atelier_skill_resolution.py`, `tests/test_atelier_skill_runtime.py`, `tests/test_atelier_generation_admission.py`, `tests/test_atelier_agent_admission.py` | 工具交集与 admission 集成已通过；成本策略与审批专项测试仍待补充 |
| Skill 运行快照与任务恢复 | `src/apps/platform/service.py` + `src/apps/atelier/skill_runtime.py` + provider recovery adapters + `paid_admission_coordinator.py` | `tests/test_platform_skill_api.py`, `tests/test_atelier_skill_worker_contract.py`, `tests/test_skill_worker_main.py`, `tests/test_atelier_generation_admission.py`, `tests/test_provider_query_identity.py`, `tests/test_seedance_execution_recovery.py`, `tests/test_studio_provider_recovery_dispatcher.py`, `tests/test_wan27_query_recovery.py`, `tests/test_atelier_paid_admission_coordinator.py`, `tests/test_atelier_app_lifecycle.py` | Skill 绑定/运行幂等、admission 快照、三类 provider query identity、Paid Admission replay/恢复/ownership/app wiring 已通过；真实商业生成入口接线和统一 production receipt 仍待完成 |
| 用户反馈驱动的 Skill 草稿 | `platform_skill_feedback` + `PlatformService.clone_skill_version_as_draft` | `tests/test_platform_skill_api.py` | 已实现反馈持久化与显式草稿复制；草稿仍不会自动激活 |
| Skill 版本与绑定持久化 | `platform_skill_versions` / `platform_skill_bindings` | `tests/test_platform_db.py`；`tests/test_platform_service.py` | 当前切片通过；HTTP/API 与 UI 待接线 |
| 用户/项目/系统解析顺序 | `PlatformService.resolve_skill_version` | `tests/test_platform_service.py::test_skill_versions_are_user_isolated_and_resolve_project_then_user` | 当前切片通过 |
| Skill manifest 安全字段与哈希 | `PlatformService.create_skill_version` | `tests/test_platform_service.py::test_skill_manifest_rejects_executable_fields_and_bad_hash` | 当前切片通过；尚未接 Product Skill snapshot converter |
| Skill API 创建/列表/绑定/解析 | `src/apps/platform/api.py` | `tests/test_platform_skill_api.py` | 当前切片通过 |
| Skill 前端账户/项目绑定界面 | `frontend/src/components/platform/SkillSettings.tsx`；`frontend/src/lib/platformApi.ts` | `npm --prefix frontend run typecheck`; `npm --prefix frontend run build` | 当前切片通过；组件交互回归仍可扩展 |
| Platform manifest → Atelier snapshot converter | `src/apps/atelier/skill_runtime.py` | `tests/test_atelier_skill_runtime.py` | 当前切片通过 |
| Skill static sandbox rejection | `src/apps/atelier/skill_runtime.py` | `tests/test_atelier_skill_runtime.py` | 当前切片通过；仅静态校验，不执行脚本 |
| Video admission Skill snapshot binding | `src/apps/atelier/generation_admission.py`；`generation_ledger.py` | `tests/test_atelier_generation_admission.py` | 当前切片通过；绑定写入 candidate projection 和 request fingerprint |
| Generation attempt Skill binding persistence | `src/apps/atelier/models.py`；Atelier storage readback | `tests/test_atelier_generation_admission.py`；`tests/test_atelier_agent_loop_storage.py` | 当前切片通过 |
| Platform-to-Atelier runtime resolver | `src/apps/atelier/skill_runtime.py`；`agent_loop.py` | `tests/test_atelier_skill_runtime.py` | 当前切片通过；由组合根注入平台 manifest |
| 真实请求上下文 Skill bridge | `src/apps/atelier/agent_loop_api.py`；platform middleware actor | `tests/test_atelier_skill_runtime.py` | 当前切片通过；用户/项目绑定按认证 actor 解析 |
| 隔离 Skill worker job contract | `src/apps/atelier/skill_worker_contract.py` | `tests/test_atelier_skill_worker_contract.py` | 当前为合同/静态边界，worker 集群未实现 |
| Skill run snapshot ledger | `platform_skill_runs` / `PlatformService` | `tests/test_platform_db.py`; `tests/test_platform_service.py` | 当前切片通过；持久化运行账本已建立 |
| Skill run API | `/api/platform/skills/runs` | 待新增 HTTP test | 当前已接线；Worker claim 尚待实现 |
| Skill run atomic claim / lease recovery | `PlatformService.claim_skill_run` / `recover_expired_skill_runs` | `tests/test_platform_service.py` | 当前切片通过；同一活跃租约不可重复 claim |
| Worker identity、heartbeat、跨进程 claim | `platform_skill_workers`；`PlatformService.claim_skill_run_with_token` | `tests/test_platform_service.py` | 当前切片通过；仍是持久化 SQLite 队列合同 |
| Redis/PostgreSQL queue config and worker isolation | `src/apps/platform/queue_backend.py`; `Dockerfile.skill-worker`; Compose profile | `tests/test_skill_queue_backend.py`; `docker compose config`; live Redis smoke | 配置合同、隔离配方和 Redis 容器启动/健康通过；PostgreSQL 容器健康通过，adapter live claim 待补 |
| Central queue adapters and isolated runner | `src/apps/platform/central_queue.py`; `src/apps/platform/skill_worker_main.py`; `scripts/verify_live_skill_queue.py` | `tests/test_central_skill_queue.py`; `tests/test_skill_worker_main.py`; Redis XADD/XPENDING smoke; PostgreSQL 24-job/6-worker smoke | Fake runner、Redis live consume/ack、PostgreSQL 真实 enqueue/claim/ack 与并发去重通过；Provider handler 仍为 dry-run |
| Worker monitoring and credential proxy boundary | `src/apps/platform/worker_runtime.py`; `src/apps/platform/credential_proxy_service.py`; Compose monitoring profile | `tests/test_worker_runtime.py`; `tests/test_credential_proxy_service.py`; Worker `/metrics`; Prometheus target; OTel Collector logs | 结构化无 payload 指标、真实代理 issue/resolve、Prometheus scrape 和 OTel scrape 通过；生产 Secret Manager、轮换、告警路由待接入 |
| MiniMax 文本与图像平台积分计费 | `src/models/minimax_image.py`; `src/apps/comic_gen/llm_adapter.py`; `migrations/033_minimax_image_pricing.sql` | `tests/test_platform_minimax_billing.py`; `tests/test_platform_service.py::test_minimax_text_and_image_pricing_are_seeded`; `tests/test_platform_db.py` | MiniMax 文本按 token、图像按张冻结价预扣/结算，失败释放，积分不足阻断，白名单可控；假供应商测试通过，生产迁移与真实扣费未执行 |
| MiniMax 个人凭证长 Key 支持 | `src/apps/platform/api.py`; `frontend/src/components/platform/ComputeSettings.tsx` | `tests/test_platform_admin_api.py::test_personal_minimax_credential_accepts_long_jwt_api_key`; `frontend/src/components/platform/ComputeHub.spec.tsx` | 个人凭证 API-Key 上限 8192，支持 MiniMax 长 JWT；创建/轮换/加密解析与前端提交通过，未在生产以真实 Key 验证 |
| 多供应商统一 BYOK 凭证 | `src/core/provider_credentials.py`; `src/apps/comic_gen/api.py`; `src/apps/comic_gen/llm_adapter.py`; `frontend/src/lib/computePreference.ts` | `tests/test_platform_multi_byok.py`; `frontend/src/__tests__/appAccess.test.ts`; `frontend/src/components/platform/ComputeHub.spec.tsx` | 按供应商同时启用凭证并通过 `X-LumenX-Credential-Refs` 绑定，兼容旧单 ref，假供应商测试通过；生产真实供应商扣费未验证 |
| Paid Admission composition and recovery contracts | `src/apps/atelier/paid_admission*.py`；`src/apps/comic_gen/paid_admission_composition.py`；`src/apps/comic_gen/api.py` | `tests/test_paid_admission_composition.py`; `tests/test_atelier_paid_admission_coordinator.py`; `tests/test_atelier_paid_admission.py`; `tests/test_atelier_app_lifecycle.py`; `tests/test_platform_service.py` | 合同、replay、unknown/query recovery、ownership、进程重启、真实 credit reservation 和 app wiring 已通过；尚未接入真实商业生成入口 |
| Studio project compute budget cap | `Script.compute_budget_cny`; `/projects/{id}/compute_budget`; Studio route admission; Storyboard toolbar | `tests/test_studio_ordered_provider_entry.py`; `frontend/src/__tests__/compute-route-preview-api.test.ts`; `frontend/src/components/modules/__tests__/StoryboardR2VSubmit.spec.tsx` | 项目预算读写、revision CAS、工具栏保存/读回、route admission 与 Wan3 ordered-media 提交前超限拒绝已通过；不代表平台积分 reservation 或供应商结算已接线 |
| Multi-user queue pressure and production profile | `scripts/verify_live_skill_queue.py`; `docker-compose.yml` | PostgreSQL 240-job/12-worker/24-tenant smoke; `docker compose --profile skill-production --profile monitoring up` | 240/240 claim，0 duplicate，每租户 10 个；本机生产 profile 通过，云端 HA/弹性/故障演练待补 |
| Production readiness gate and alerting | `scripts/verify_skill_production.py`; `deploy/prometheus/alerts.yml`; `deploy/otel/otel-collector-remote.yml` | proxy/metrics/Prometheus/OTel readiness smoke | 本机门禁和告警/远端 OTLP 配置模板通过；云端 Secret Manager、远端 exporter 和故障演练需部署参数 |
| Mounted secret provider and rotation | `FileSecretProvider`; `deploy/credential-proxy-production.compose.yml` | `tests/test_credential_proxy_service.py::test_file_secret_provider_reads_rotated_secret`; production gate provider=file | 文件 provider 轮换读取通过；真实云 Secret Manager/KMS CSI 挂载仍需云端参数 |
| Redis pending recovery and cloud profile | `RedisStreamQueue.claim`; `deploy/skill-production.compose.yml` | `tests/test_central_skill_queue.py::test_redis_queue_reclaims_pending_message_before_new_messages`; `scripts/verify_redis_worker_recovery.py` | XAUTOCLAIM 恢复合同和本机现场演练通过；云编排器副本、滚动升级和跨 AZ 故障演练待执行 |
| Kubernetes/ECS runtime safety template | `deploy/k8s/skill-runtime.yaml`; `scripts/validate_skill_k8s.py` | static manifest safety gate; production image gate | 双副本、PDB、非 root、只读根、drop ALL、Secret mount 和无 hostPort 通过；真实 image prefix/tag 需显式替换，实际云编排器部署待执行 |
| Real image rollout and fault drill workflow | `scripts/deploy_skill_runtime.py`; `scripts/verify_k8s_fault_drill.py` | client dry-run; non-mutating drill test | 发布前置条件、server-side rollout 和显式故障演练命令已固化；当前环境无 registry/Kubernetes context，未执行真实 apply |

验证命令：

```bash
.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_platform_contracts.py tests/test_platform_db.py tests/test_platform_service.py -q
python3 docs/agents/tools/check_lumenx_refactor_docs.py
```

测试通过只表示当前切片的合同约束通过，不表示平台 HTTP、真实支付或生产部署已验收。
