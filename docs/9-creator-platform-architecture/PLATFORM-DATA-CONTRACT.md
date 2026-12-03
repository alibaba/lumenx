# 平台 Gate 0 数据与 API 合同

本文件把 `TECH-SPEC.md` 第 2.3、3.7–3.9、4.7 和第 7 节转换成可实现约束。它是平台第一切片的合同；没有对应测试的条款不能被视为已实现。

## 1. 配置与访问

| 配置 | 默认值 | 约束 |
|---|---|---|
| `LUMENX_PLATFORM_ENABLED` | `false` | false 时不装配平台路由和数据库 |
| `LUMENX_PLATFORM_DB_URL` | `sqlite:///output/platform.db` | SQLite 仅单机；生产使用 PostgreSQL |
| `LUMENX_PLATFORM_SESSION_TTL_SECONDS` | `86400` | 900–2,592,000 秒 |
| `LUMENX_PLATFORM_PASSWORD_MIN_LENGTH` | `12` | 不得低于 12 |

平台账户、角色和会话与部署级访问令牌分离。所有写请求必须带 `Idempotency-Key` 和服务端生成的 request id；重复 key 必须返回第一次的业务回执，参数冲突返回稳定错误码 `idempotency_key_reused`。

## 2. 数据分类与保留

| 类别 | 示例 | 存储 | 删除/保留 |
|---|---|---|---|
| 账户 PII | email、phone、昵称 | 平台库，加密/哈希按字段处理 | 用户请求删除后 30 天内匿名化，法定留存除外 |
| 认证材料 | 评审分数、评语、证书 | 平台库 | 认证历史保留 7 年，撤销访问后不再公开 |
| 成果快照 | artifact id/version/hash/media type | 平台库 | 跟随作品授权期限；URL 不作为事实 |
| 审计/账本 | 状态变化、借贷流水 | append-only 表 | 7 年；仅管理员可读 |
| 支付标识 | 渠道 token、脱敏末四位 | 加密字段/渠道 token | 关闭账户后 30 天内删除 |

平台不保存完整银行卡号、支付密码或第三方 JWT。原始媒体仍由 Core 的 managed media 存储负责，平台只保存不可变引用和解析时的快照。

## 3. 迁移、备份与恢复

- `schema_migrations(version, checksum, applied_at)` 是唯一迁移版本表；每个迁移文件只执行一次并校验 SHA-256。
- SQLite 连接必须启用 `PRAGMA foreign_keys=ON`、`journal_mode=WAL`、`busy_timeout=5000`，写事务使用单写者锁。
- 每次迁移前复制数据库文件和 `schema_migrations`，备份命名包含版本与 UTC 时间；恢复后运行外键检查、账本借贷平衡检查和状态历史一致性检查。
- PostgreSQL 使用相同版本号和语义，不把 SQLite 文件复制到生产环境。
- 迁移失败只提交当前事务之前的内容；禁止通过删除数据库或静默重建空库恢复。

## 4. Artifact ownership resolver

提交请求可携带 `project_id`、`artifact_id` 和用户选择的 URL 作为解析输入。服务端必须向 Core 只读 resolver 请求：当前用户/环境归属、artifact version、媒体类型、内容哈希、项目标题快照和可访问路径。解析成功后把以下字段写入不可变 snapshot：

```text
artifact_id, artifact_version, sha256, media_type,
project_id, project_title_snapshot, resolved_at
```

解析失败、归属不符、版本不存在、媒体类型不允许或哈希变化都拒绝提交；平台不得从客户端 URL 推断权限或重新抓取任意远程地址。

当前 S1 合同切片已在 `src/core/artifact_resolver.py` 固化：`ArtifactLookup` 只接受产品、项目、成果身份、版本和哈希，不接受 URL、路径、标题或媒体类型；`ResolvedArtifact` 是不可变的服务端成果快照，包含归属用户、受管媒体引用、媒体类型、标题、来源类型和合同版本。Studio/Atelier 已有只读 adapter，但它们要求组合根显式注入用户归属检查和媒体证明。

`PlatformService` 已支持由组合根注入 `ArtifactResolver`，应用启动时已为真实 Studio/Atelier 存储装配该 resolver。resolver 存在时，赛事提交、认证申请和任务交付都必须携带 `product`，平台只把 resolver 返回的身份、版本、哈希、媒体类型、项目标题、受管媒体引用、来源类型、合同版本和解析时间写入快照；客户端的标题、媒体类型、项目标题和哈希不能覆盖服务端结果。Studio/Atelier ownership callback 只读取 active project binding，媒体 probe 使用各产品的受管存储锁和哈希验证。迁移 `018_artifact_resolution_snapshots.sql` 为旧记录保留可空的解析字段，以便逐步迁移既有本地数据。当前测试证明的是本地组合根装配和服务边界，不等于真实用户绑定、远端媒体和生产发布已验收；未注入 resolver 的旧本地测试路径仅用于兼容历史数据和迁移。

平台项目归属使用 `platform_project_bindings` 显式记录。只有管理员可创建或撤销绑定；resolver 的 ownership check 只能读取 active binding，并可额外约束 `storage_id`。用户不能通过提交 `project_id`、URL 或成果哈希自行创建归属关系。项目绑定和 resolver 注入是两个独立门槛，绑定存在不等于对应产品项目和媒体已经通过真实读取验证。

Studio 的 `compute_budget_cny` 是产品项目自己的可选路由估算上限，随项目 revision 以 CAS 方式保存。服务端在只读 route admission 和已接线的 Wan3 ordered-media 提交前重新读取该值；超限返回稳定的 `project_budget_exceeded`，不会创建 Provider task。该值是人民币估算护栏，不代表平台积分余额、预扣 reservation 或供应商结算。平台积分 reservation 仍使用独立的 `pricing_version` 和幂等回执；当请求携带 `product + project_id` 时，服务端必须通过当前用户的 active `platform_project_bindings`，并把项目身份写入 reservation 与账本元数据，不能从客户端输入自行创建绑定。旧的无项目 reservation 继续兼容，直到对应生成入口迁移完成。

## 5. 任务状态机

```text
draft -> published -> claimed -> in_progress -> delivered
                              -> revision_requested -> resubmitted -> accepted
                              -> settlement_pending -> settled -> closed
```

取消、逾期、释放、争议和退款是独立迁移。认领必须是 `UPDATE ... WHERE status='published' AND version=?` 的原子事务；成功后写状态历史、审计事件和原始认领回执。重复请求按幂等 key 返回原回执，不能再次绑定或扣费。自动释放由可恢复 worker 根据数据库中的 deadline 扫描执行，不能依赖进程内定时器。

## 6. API 合同模板

每个 endpoint 的实现文件必须同时声明：Pydantic 请求/响应模型、角色、字段限制、稳定错误码、幂等键、事务边界、审计字段、状态迁移和恢复动作。最小角色集合为 `user`、`creator`、`reviewer`、`client`、`admin`。

文件交付只接受受管理 artifact 引用；管理员/客户的验收权限与创作者提交权限分离。跨用户读取和所有状态写入必须服务端重新核验。

## 7. 模拟账本

Gate 4 之前仅实现 `ledger_accounts`、`ledger_entries`、`payout_requests`、`payout_attempts`、`reconciliation_batches` 和 `audit_events` 的模拟模式。`ledger_entries` append-only，金额用整数分，借贷总额必须平衡；钱包余额只能从账本重建。支付回调只接受带幂等键的模拟事件，未知状态进入人工复核队列，不自动重复支付。

管理员通过 `/api/platform/admin/compute-center` 保存算力中心 HTTPS 地址、加密密钥和兑换比例。读取只返回密钥配置状态，地址变更时清除原地址的密钥。已有钱包默认按每元 120 算力积分换算，按分计算并向下取整。钱包确认时提交看到的比例，比例过期返回 `exchange_rate_changed`，两本账均不写入。管理员发放积分使用 `/api/platform/admin/credits/grants`，记录对象、金额、原因和操作人，并按幂等键去重。

## 8. Skill 版本与用户覆盖合同

Skill 是产品配置和受控工具能力的组合，不是可执行脚本上传。系统 Skill、工作区 Skill、用户 Skill、项目 Skill 和会话草稿必须使用独立作用域保存，并通过 `parent_version` 建立来源关系。

建议持久化实体：

```text
skill_definitions  Skill 身份、作用域、所有者和状态
skill_versions     不可变 manifest、规则、内容哈希和父版本
skill_bindings     作用域到当前激活版本的绑定
skill_runs         运行时有效快照、输入摘要、输出摘要和审计引用
skill_feedback     采纳/拒绝、QC、返修、成本和用户备注
```

`effective_skill_snapshot` 至少包含：`skill_id`、`version`、`scope`、`owner_id`、`parent_version`、`content_hash`、`allowed_tools`、`allowed_models`、`cost_policy`、`approval_policy` 和 `rules_version`。运行时按 `system → workspace → user → project → session` 解析，同一 Skill 在更具体作用域只有显式绑定时才覆盖上层版本。

安全约束：

- 用户 Skill 的工具集合只能是父版本、系统策略和当前入口能力的交集，不能新增任意代码、Shell、网络或凭证读取工具。
- 用户 Skill 不能关闭付费生成审批、积分预扣、媒体冻结、Provider 能力校验、数据隔离和审计。
- 已批准或已接纳任务必须继续使用原 Skill 快照；修改 Skill 只能创建新运行或要求重新批准。
- Skill 草稿只能在沙箱中运行；激活、回滚和删除都写入审计事件。

当前持久化切片使用 `007_skill_registry.sql` 建立 Skill 版本和绑定表；它只保存经过哈希校验的 manifest JSON，不保存脚本路径、命令、凭证引用或 Provider handle。Skill API 已提供创建、列表、绑定和解析入口，前端工作台已提供账户级/项目级绑定界面。`skill_runtime.py` 负责静态沙箱检查、平台 manifest 到 Atelier snapshot 的严格转换，以及生成请求的 Skill 快照绑定；它不执行外部脚本。生成 attempt 现在保存 Skill binding，Agent loop 支持由组合根注入平台 manifest resolver，重启读回继续使用原绑定。隔离 worker 和反馈优化仍未实现。

平台注册使用 `registration_invites` 邀请码表；生产 `PlatformConfig.from_env()` 默认要求邀请码，服务端在同一事务内校验有效期/剩余次数并消费邀请码后才创建用户。管理员可通过 `/api/platform/auth/invites` 创建和查看邀请码；邀请码只保存代码、次数和审计元数据，不保存短信验证码或明文凭证。测试夹具可显式关闭 `registration_invite_required`，不改变生产默认。远程应用访问短码兑换出的会话可在首次平台注册时携带其哈希，服务端通过 `platform_test_access_bindings` 将该短码与一个平台用户绑定，并仅对该次测试注册免邀请码；长令牌、匿名请求和已绑定短码仍不能绕过注册门禁。

首次部署没有管理员时，使用受控初始化命令 `scripts/bootstrap_platform_admin.py` 创建第一个 admin；该命令通过独立配置显式关闭邀请码限制，仅用于一次性 bootstrap，不开放为公共 API。

真实请求上下文由应用组合根的 platform middleware 解析 Bearer actor，Atelier loop HTTP route 使用该 actor、项目 ID 和 Skill 名称调用平台 resolver，再把返回的受控 manifest 转成 snapshot。未认证或无绑定时只能使用系统 registry；平台数据库不直接进入 Atelier domain。

`008_skill_runs.sql` 建立运行快照账本。运行记录按用户和 request fingerprint 幂等，保存项目、Skill 版本/哈希、输入/输出哈希、状态和错误；更新运行记录必须再次核验用户归属。该账本是未来队列恢复和 Worker claim 的事实源。

`009_skill_run_leases.sql` 增加 `lease_owner`、`lease_expires_at` 和 `attempt_count`。claim 使用单写者事务，只允许 queued 或已过期 running 记录进入 running；活跃租约不能被第二个 Worker 接管。完成/失败必须携带匹配的 worker id，过期记录可回收到 queued。

`010_skill_workers.sql` 保存按用户隔离的 Worker identity token 哈希。Worker 只能用自己的 token claim/heartbeat 所属用户的 Skill run；token 不返回明文存储，跨进程实例通过同一数据库进行原子竞争。该机制仍是单机/SQLite 阶段合同，生产环境需替换为集中式 job ledger 和独立 Worker 凭证服务。

队列后端配置必须显式选择 `sqlite`、`redis` 或 `postgres`。`central_queue.py` 已提供 Redis Streams 和 PostgreSQL `FOR UPDATE SKIP LOCKED` 适配器，以及统一的 ack/requeue Worker runner。Redis/PostgreSQL 模式是多用户生产的进入条件，但真实服务连接、job claim 监控、Provider handler 和容器现场仍需独立验收；Compose 的 `skill-production` profile 不代表生产 Worker 已完成。

## 9. 云端部署级别

### 9.1 单机 MVP

单机 MVP 使用一个云服务器、一个数据根、一个后端进程、静态前端、FFmpeg、HTTPS 反向代理和已编译 Product Skill。默认只支持单用户或小规模内测；不得增加共享卷多副本、多个写进程或热重载来模拟生产并发。Skill、项目、任务回执和用户凭证均落在该实例的受控数据根，备份必须同时覆盖配置、数据库、项目 JSON、日志和媒体关系。

### 9.2 多用户生产

多用户生产使用 PostgreSQL、对象存储、持久化队列和隔离 worker。Skill registry、用户绑定、运行快照、反馈和审计按租户隔离；worker 只领取已授权的任务快照，不直接读取其他用户目录。API、审批、计费、Provider 凭证、媒体访问和 QC 均在服务端复核，前端隐藏按钮不能作为权限边界。

两级部署的能力差异必须在发布和 UI 中明确标示。单机 MVP 通过不代表多用户生产通过；在多用户现场验收完成前，不承诺自动扩容、跨实例实时协作或共享 Skill 写入。
