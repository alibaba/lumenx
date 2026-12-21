# LumenX 公开候选验证台账

整理日期：2026-10-30。此文件保留公开发布的来源边界与逐候选验证责任，不复制会随提交变化的 CI 结果，也不替代或改写原研发分支的完整台账。产品决定、实施依赖与反例分别见 [契约](PRODUCT-CONTRACT.md)、[计划](REFACTOR-PLAN.md) 和 [测试矩阵](TEST-MATRIX.md)。

## 固定来源与公开结果

- 公开基线：`f2a02e23171447c939e7d8e1386b24d17049bbf1`。
- 最终研发来源：`7765f9e816088a88f8489a737ad70eb7211de051`。
- 公开候选保留最终实现和回归测试，另行整理文档、依赖安装和发布检查；这些差异需要在实际候选上验证。
- 当前结果的核对方法见 [发布准备记录](../../deliverables/github-release-2026-10-30/README.md)：使用关联 PR 的同提交 Checks/CI artifacts，以及注明源码版本的本机补充结果。下表“需复核”是每个候选的固定验证义务，不是“尚未运行”或“失败”结论，也不表示原研发修复被撤销。

来源台账记录过：后端 `c1197b6f` 9,460 项通过；前端 `013897a3` 2,104 单元与 1,844 界面测试通过，类型检查和构建通过；两提交之间只变更两份测试，运行代码相同。来源还记录了四条代表浏览器旅程、ECS 回环 API/媒体/正常重启、一次本机→ECS→本机工程往返及 macOS 包结构检查。这些原始证据**未随公开候选发布**，上述数字不是本分支新运行结果，也不能用于宣称所有功能或所有环境已验收。

原前端 lint 有 416 条历史诊断且退出码为 1；保留债务与无新增比较，不能把它写成原始 lint 通过。公开分支必须记录自身检查结果。

## 切片与逐候选验证责任

| 切片 | 验证要求 | 验证范围 | 结果核对方法 |
|---|---|---|---|
| P0 | 需复核 | 公开来源、工作区与材料边界 | [候选检查](../../deliverables/github-release-2026-10-30/README.md) |
| P1 | 需复核 | 收集前隔离、应用组装、数据/媒体路径 | [候选检查](../../deliverables/github-release-2026-10-30/README.md) |
| P2M | 需复核 | Studio/Playground 保存、版本、共享读回与文档状态 | [候选检查](../../deliverables/github-release-2026-10-30/README.md) |
| P2A | 需复核 | Atelier 独立项目、画布、上传、序列和状态所有权 | [候选检查](../../deliverables/github-release-2026-10-30/README.md) |
| P3 | 需复核 | 共同参数、能力子集、固定媒体和批准绑定 | [候选检查](../../deliverables/github-release-2026-10-30/README.md) |
| P4 | 需复核 | Agent 接纳、权限、工具与四类 HTTP 路径 | [候选检查](../../deliverables/github-release-2026-10-30/README.md) |
| P5 | 需复核 | 供应商路由、单次提交与结果合同 | [候选检查](../../deliverables/github-release-2026-10-30/README.md) |
| P6 | 需复核 | 原任务身份、查询/取回/修复与界面恢复 | [候选检查](../../deliverables/github-release-2026-10-30/README.md) |
| P7 | 需复核 | 服务身份、访问控制、环境隔离与桌面生命周期 | [候选检查](../../deliverables/github-release-2026-10-30/README.md) |
| P8 | 需复核 | 独立工程复制、媒体闭包与执行权清理 | [候选检查](../../deliverables/github-release-2026-10-30/README.md) |
| P9 | 需复核 | 整合回归、前端构建与代表性浏览器旅程 | [候选检查](../../deliverables/github-release-2026-10-30/README.md) |
| P10 | 待现场 | 正式桌面产物及浏览器/桌面 × 本地/远程现场验收 | [候选检查](../../deliverables/github-release-2026-10-30/README.md) |

## 剩余现场范围

- 正式 macOS 应用冷启动、关闭/重开、本地/远程模式与媒体操作须在允许执行该正式包的环境验证；来源的包检查不能替代启动验收。签名、公证和 DMG、Windows 安装/运行分别记录。
- 公开 HTTPS、真实浏览器登录会话、媒体 Range、桌面连接远程服务与四种入口组合仍须现场验证。服务器回环 API 成功不能替代公网浏览器。
- 真实模型的提交、收费、恢复和输出质量须按明确模型/账号/输入范围验证；离线传输替身和可解码媒体不代表真实供应商通过。
- 候选集成结果不自动涵盖其它未合入分支、所有模型组合或异常断电。未新增失败时不重复扩大验证范围。

## 历史发现到规范的映射

[历史发现摘要](HISTORICAL-FINDINGS.md)保留 ARCH/CORE 定义；[旅程](PRODUCT-JOURNEYS.md)保留 S-R/A-R 反例。下面仅说明验证归属，不继承旧证据的通过状态。

| 发现 | 负责切片 | 功能与场景 | 公开候选判断 |
|---|---|---|---|
| ARCH:R1 Studio 保存 | P2M | F01/F06/F44；CJ-05 | 按对应行为复核；原处置记录未公开 |
| ARCH:R2 网络访问边界 | P7 | F19/F21/F43；CJ-06/08 | 按对应行为复核；原处置记录未公开 |
| ARCH:R3 Tauri 生命周期 | P7/P10 | F23；CJ-06 | 按对应行为复核；原处置记录未公开 |
| ARCH:R4 节点字段覆盖 | P2A | F25/F27/F28；CJ-05 | 按对应行为复核；原处置记录未公开 |
| ARCH:R5 单轮 SSE 派发 | P4 | F35/F38；AJ-03/CJ-02 | 按对应行为复核；原处置记录未公开 |
| ARCH:R6 入口能力差异 | P3/P4 | F11–14/F30/F36/F37；CJ-01 | 按对应行为复核；原处置记录未公开 |
| ARCH:R7 Wan 音频语义 | P3/P5 | F12/F30；CJ-01 | 按对应行为复核；原处置记录未公开 |
| ARCH:R8 workspace 配置 | P3/P7 | F21/F43；CJ-01/06 | 按对应行为复核；原处置记录未公开 |
| ARCH:R9 资产任务恢复 | P6 | F04/F15/F35；CJ-04 | 按对应行为复核；原处置记录未公开 |
| ARCH:R10 单写者 | P2M/P2A | F44；CJ-05 | 按对应行为复核；原处置记录未公开 |
| ARCH:R11 测试门禁 | P1/P9/P10 | F01–F44 | 按对应行为复核；原处置记录未公开 |
| CORE:C1 请求外形 | P3 | F11/F30；CJ-01 | 按对应行为复核；原处置记录未公开 |
| CORE:C2 Agent 字段落后 | P3/P4 | F30/F36/F37；AJ-03/CJ-01 | 按对应行为复核；原处置记录未公开 |
| CORE:C3 接纳结果派发 | P4 | F35/F38；AJ-03/CJ-02 | 按对应行为复核；原处置记录未公开 |
| CORE:C4 默认/校验分叉 | P3/P5 | F11–14/F30/F37；CJ-01/03 | 按对应行为复核；原处置记录未公开 |
| CORE:C5 分支同名契约漂移 | P0/P5/P9 | F11/F12/F20/F22 | 按对应行为复核；原处置记录未公开 |
| S-R1 原文未落盘 | P2M/P9 | F01；SJ-01 | 按对应行为复核；原处置记录未公开 |
| S-R2 共享角色声音 | P2M/P9 | F04/F09/F17；SJ-02 | 按对应行为复核；原处置记录未公开 |
| S-R3 配音套错 take | P2M/P9 | F16–18；SJ-05 | 按对应行为复核；原处置记录未公开 |
| S-R4 混音不生效 | P9 | F17/F18；SJ-06 | 按对应行为复核；原处置记录未公开 |
| S-R5 成片缺项/过时 | P9 | F18/F19；SJ-07/08 | 按对应行为复核；原处置记录未公开 |
| A-R1 保存/导出脱节 | P2A/P9 | F40/F41；AJ-06 | 按对应行为复核；原处置记录未公开 |
| A-R2 隐藏失效条目 | P9 | F28/F33/F40/F41；AJ-07 | 按对应行为复核；原处置记录未公开 |
| A-R3 音轨 UI 子集 | P3/P9 | F41；CJ-01 | 按对应行为复核；原处置记录未公开 |
| A-R4 导出中断/Redo 反馈 | P6/P9 | F41；AJ-08 | 按对应行为复核；原处置记录未公开 |

## 记录规则

每次验证保留固定提交或源码清单、工具版本、实际命令、收集/通过/失败/跳过数量、外部替身和临时数据范围。运行失败与修复后的结果分别保留；构建、浏览器、安装包和真实模型分别判断。动态结果放在对应 PR Checks/CI artifacts 及注明版本的补充记录中；修改运行代码后，受影响结论重新验证。不要为复制一次运行数字而反复修改本文件，也不要让文档结构检查关闭产品验收。

## 2026-10-31 创作者平台 Gate 0 切片

平台方案位于 `docs/9-creator-platform-architecture/`，当前从 Gate 0 开始执行。首个切片在独立分支 `platform-gate0` 建立了平台访问边界 ADR、数据/API 合同和无状态 Pydantic 契约类型；没有装配平台路由、创建平台数据库或开放真实支付。

- 责任文件：`docs/9-creator-platform-architecture/adr/0001-platform-access-boundary.md`、`PLATFORM-DATA-CONTRACT.md`、`PLATFORM-TEST-MATRIX.md`、`src/apps/platform/contracts.py`、`src/apps/platform/config.py`、`src/apps/platform/db.py`、`src/apps/platform/migrations/001_initial.sql`、`tests/test_platform_contracts.py`、`tests/test_platform_db.py`。
- 验证：`.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_platform_contracts.py tests/test_platform_db.py -q`（6 passed）；`python3 docs/agents/tools/check_lumenx_refactor_docs.py`（PASS）。
- 证据边界：依赖安装使用隔离 `.venv`；结果覆盖无状态合同与 SQLite 迁移/备份基础，不代表认证、HTTP、artifact resolver 或商业结算已通过。

## 2026-10-31 创作者平台业务闭环切片

按用户要求跳过真实支付，继续实现平台业务逻辑。`src/apps/platform/service.py` 和 `api.py` 已提供账户会话、赛事白名单、作品快照提交、课程/模板 Fork、认证考核、任务认领/开工/交付/评审、模拟账本和审计；平台路由仅在 `LUMENX_PLATFORM_ENABLED=true` 时装配。

- 迁移：`002_business.sql` 建立赛事、提交、学院、认证、任务、交付、状态历史、幂等和模拟账本表。
- 验证：`.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_platform_contracts.py tests/test_platform_db.py tests/test_platform_service.py -q`（9 passed）。
- 证据边界：支付渠道、提现、Core 实际 artifact resolver 和生产部署尚未验收；当前提交接口只保存客户端传入快照，后续必须替换为只读 resolver。
- 补充入口：赛事详情/榜单/评审、认证命题读取、模拟账单查询、任务截止释放已加入平台 router；真实支付与提现仍跳过。

## 2026-10-31 创作者平台统一身份与算力账本切片

平台会话现在可作为 Studio/Atelier Core 请求的 Bearer 身份传递；远程 `AppAccess` 也接受已验证的平台 Bearer 会话。未登录进入 Studio/Atelier 时，前端回到 `#/platform` 登录入口，平台页面保持公开以便完成登录。

- 算力记录：`src/core/token_usage.py` 提供请求级记录钩子；`src/apps/platform/migrations/003_token_usage.sql` 建立独立 token 使用账本，按用户、产品、操作、供应商、模型、输入/输出/总 token 记录。
- 查询入口：`GET /api/platform/usage/tokens`；平台工作台显示当前账户累计 token，并提供进入 LumenX 工作区的入口。
- 请求接线：`frontend/src/lib/appAccess.ts` 传递平台 Bearer token，Studio/Atelier 分别发送 `X-LumenX-Product`；`LLMAdapter` 将实际 provider usage 写入平台账本。
- 验证：平台测试覆盖迁移、用户隔离和算力汇总；真实供应商调用仍未执行，支付和提现仍跳过。

## 2026-10-31 平台积分算力账本切片

在 token 使用记录之上增加平台积分价格、积分账本和生成预扣闭环。当前充值只提供管理员/客户模拟发放，真实支付仍跳过。

- 迁移：`004_credit_ledger.sql` 建立 `credit_pricing`、`credit_ledger`、`credit_reservations`，并写入 DashScope Qwen 默认价格版本。
- 服务：支持价格估算、余额查询、模拟积分发放、预扣、实际结算、差额释放、失败释放和幂等重放。
- API：`/api/platform/credits/pricing`、`estimate`、`balance`、`ledger`、`grants`、`reservations` 及 settle/release 入口已加入；前端 `platformApi` 已提供对应客户端方法。
- 计费边界：本切片只完成平台积分账本，不改变 Provider 调用凭证；用户 BYOK 凭证加密存储和 resolver 将在下一切片实现。
- 验证：平台合同、数据库、服务测试 11 项通过；文档结构检查通过。

## 2026-10-31 BYOK 用户凭证切片

平台开始支持用户自带 Provider API-Key（BYOK）。凭证按平台用户隔离，使用 AES-GCM 加密保存，前端只接收脱敏元数据；请求通过 `credential_ref` 选择凭证，后端在请求上下文中临时解密并注入 LLM Adapter。

- 迁移：`005_user_credentials.sql` 建立用户凭证表，保存密文、nonce、指纹、状态和验证时间，不保存明文 Key。
- API：`/api/platform/credentials` 支持创建、列表、验证、轮换和撤销；验证当前是本地解密/格式检查，尚未对真实 Provider 发起验证调用。
- 请求合同：`X-LumenX-Billing-Mode: byok` 与 `X-LumenX-Credential-Ref` 必须成对出现；平台积分模式携带凭证引用会被拒绝。
- 加密配置：`LUMENX_PLATFORM_CREDENTIALS_KEY` 必须是可解码为 32 字节的 URL-safe Base64 密钥；未配置时 BYOK 返回 `credentials_key_required`，不会回退到平台 Key。
- 验证：平台、AppAccess 和凭证隔离测试共 39 项通过；真实 Provider 调用和真实密钥验证仍未执行。

## 2026-10-31 算力来源前端入口切片

平台工作台新增“算力与凭证”模块，用户可在平台积分和 BYOK 之间选择，创建/查看/撤销脱敏凭证。Studio 的 `appAccessFetch` 与 Axios 访问会读取该选择并发送 `X-LumenX-Billing-Mode`、`X-LumenX-Credential-Ref`；Atelier 保持独立产品标识并复用同一算力来源。

- 新增 `frontend/src/components/platform/ComputeSettings.tsx` 和 `frontend/src/lib/computePreference.ts`。
- 平台客户端已接入凭证管理、积分余额、价格估算、预扣、结算和释放方法。
- 证据边界：当前生成入口已传递计费模式，但 Studio/Atelier 的各类 Provider 仍需逐一接入实际预扣/结算；本切片未执行真实 Provider 请求。
- 验证：前端 typecheck 与 production build 通过。

## 2026-10-31 LLM 积分预扣与实际结算切片

LLM Adapter 现在读取请求级算力计费上下文。平台积分模式在 Provider 调用前按估算 token 预扣，返回 usage 后按实际 token 结算，异常释放预扣；BYOK 模式不触发积分账本，只保留 token usage 记录。

- Core 新增 `src/core/compute_billing.py`，平台服务提供 `reserve_for_usage` 与 `settle_for_usage` 回调。
- `LLMAdapter.chat` 和 `chat_result` 已接入预扣/结算/释放路径；没有平台上下文的旧调用保持原行为。
- 验证：LLM bounded/environment、平台合同/迁移/服务测试 47 项通过；真实 Provider、图像/视频/语音计费仍待接入。

## 2026-10-31 媒体算力价格目录切片

为后续图片、视频和音频生成接入持久化预扣/结算，平台新增按媒体单位计价的独立目录。该切片先完成价格原语和查询入口，不宣称媒体生成已经完成计费接线。

- 迁移：`006_media_pricing.sql` 建立 `media_pricing`，按 provider、model、media_kind 和 pricing_version 保存每单位积分价格；当前种子覆盖 DashScope 图片、Kling 视频和 CosyVoice 音频默认价格。
- 服务/API：新增媒体价格列表和单位估算方法，未知具体模型回退到 provider 的 `*` 默认价格；前端 `platformApi` 已提供查询客户端。
- 验证：平台数据库/服务测试 10 项通过，前端 typecheck 通过。
- 证据边界：图片、视频、音频后台任务仍需把 reservation id 写入持久回执，并在完成/失败/恢复路径结算或释放；真实 Provider 和价格校准尚未执行。

## 2026-10-31 Product Skill 作用域解析基础切片

按开发更新方案开始实现 Skill runtime 基础合同。新增 `src/apps/atelier/skill_resolution.py`，在不改变现有 Agent wire contract 的前提下，提供 system/workspace/user/project/session 作用域优先级、同级冲突拒绝、当前入口工具交集和不可变有效 Skill 视图。该切片不读取外部 Skill 路径、不执行脚本、不持久化用户覆盖，也不开放多用户 Skill API。

- 责任文件：`src/apps/atelier/skill_resolution.py`、`tests/test_atelier_skill_resolution.py`。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：隔离 runner 执行 `tests/test_atelier_skill_resolution.py tests/test_atelier_product_skills.py -q`（5 passed）；`python3 docs/agents/tools/check_lumenx_refactor_docs.py`（PASS）。
- 证据边界：当前 Product Skill 仍是静态系统注册表；用户/项目覆盖的存储、API、UI、Skill sandbox、运行快照持久化和媒体计费接线尚未实现。

## 2026-10-31 Product Skill 版本与绑定持久化切片

继续按 Skill 云端开发方案实现平台侧持久化合同。新增 `007_skill_registry.sql`、`PlatformService.create_skill_version`、`bind_skill_version` 和 `resolve_skill_version`，支持 system/workspace/user/project 绑定优先级、用户隔离、项目覆盖、manifest 内容哈希和可执行/凭证字段拒绝。当前只保存受控 JSON manifest，不把外部 Skill 文件或脚本带入运行时。

- 责任文件：`src/apps/platform/migrations/007_skill_registry.sql`、`src/apps/platform/service.py`、`tests/test_platform_db.py`、`tests/test_platform_service.py`。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：隔离 runner 执行平台合同、数据库、服务测试（15 passed）。
- 证据边界：尚未接 HTTP/API、前端编辑、Atelier snapshot converter、Skill sandbox、反馈优化或多用户 worker。

## 2026-10-31 Product Skill API 与前端绑定切片

继续完成 Skill 纵向接线。`src/apps/platform/api.py` 新增 Skill 版本列表、创建、绑定和解析入口；`frontend/src/lib/platformApi.ts` 与 `frontend/src/components/platform/SkillSettings.tsx` 接入账户级/项目级 Skill 管理入口。客户端在提交前按服务端同一 canonical JSON 规则计算 SHA-256；服务端仍是 manifest 和权限的最终校验者。

- 责任文件：`src/apps/platform/api.py`、`frontend/src/lib/platformApi.ts`、`frontend/src/components/platform/SkillSettings.tsx`、`frontend/src/components/platform/PlatformPortal.tsx`。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：平台隔离测试（15 passed）；`npm --prefix frontend run typecheck`（通过）；`npm --prefix frontend run build`（通过，保留 Next 静态导出 rewrites 警告）；文档结构检查（PASS）。
- 证据边界：尚未完成 Atelier snapshot converter、Skill sandbox、用户反馈优化、视频生成接纳和多用户 worker。

## 2026-10-31 Skill converter、静态沙箱与视频接纳绑定切片

新增 `src/apps/atelier/skill_runtime.py`，完成平台 manifest 到 `AtelierProductSkillSnapshot` 的严格转换、禁止脚本/路径/网络/凭证字段的静态沙箱校验，以及带 Skill 内容哈希的视频请求绑定。`AtelierGenerationAdmissionService.admit` 可接收 Skill snapshot；绑定哈希进入 request fingerprint 和 candidate projection，重放必须使用同一 Skill 快照。

- 责任文件：`src/apps/atelier/skill_runtime.py`、`src/apps/atelier/generation_admission.py`、`src/apps/atelier/generation_ledger.py`、`tests/test_atelier_skill_runtime.py`、`tests/test_atelier_generation_admission.py`。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：Skill/runtime、generation admission、scope resolution、product Skill 测试（37 passed）。
- 证据边界：这是静态沙箱和单次接纳绑定，不是隔离 worker；Skill snapshot 尚未单独写入 generation attempt schema，反馈优化和多用户 worker 仍未实现。

## 2026-10-31 Skill 运行快照持久化与 Atelier 运行时桥接切片

生成 attempt 现在保存 `SkillExecutionBinding`，candidate projection、request fingerprint 和 attempt readback 使用同一 Skill 内容哈希。`AtelierAgentLoopService` 支持注入平台 manifest resolver：有已授权平台 manifest 时先转换为 Atelier snapshot，没有时回退到系统 Product Skill registry；Skill 名称不一致会拒绝。该桥接不让 Atelier 直接依赖平台数据库。

- 责任文件：`src/apps/atelier/models.py`、`src/apps/atelier/generation_admission.py`、`src/apps/atelier/agent_admission.py`、`src/apps/atelier/skill_runtime.py`、`src/apps/atelier/agent_loop.py`、相关测试。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：Atelier Skill/runtime、generation admission、agent loop storage、scope/product Skill 测试（55 passed）；平台相关 54 项测试仍保持通过；前端未改运行代码，typecheck/build 基线保持通过。
- 证据边界：平台 manifest resolver 仍由应用组合根注入；尚未实现平台服务到 Atelier 的真实请求上下文接线、隔离 worker、队列恢复和反馈优化。

## 2026-10-31 真实请求上下文桥接与隔离 Worker 合同切片

Atelier Agent loop HTTP 入口现在从应用组合根的 platform middleware 获取认证 actor，按 `skill_name + project_id` 调用平台 Skill resolver，将受控 manifest 转为 Atelier snapshot 后启动 loop；未认证或无绑定时回退系统 registry。新增 `skill_worker_contract.py` 定义未来隔离 worker 的无网络、无凭证、无脚本 job 合同，并通过测试验证禁止字段和 Skill binding。

- 责任文件：`src/apps/atelier/agent_loop.py`、`src/apps/atelier/agent_loop_api.py`、`src/apps/atelier/skill_worker_contract.py`、`tests/test_atelier_skill_runtime.py`、`tests/test_atelier_skill_worker_contract.py`、`docs/operations/skill-worker.md`。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：新增桥接/worker 测试与 Agent storage/generation tests（53 passed）；平台 54 项测试保持通过；前端 typecheck 基线保持通过。
- 证据边界：当前只完成 API 请求上下文桥接和 worker 消息合同；未启动队列、隔离容器、独立凭证代理或多用户生产 worker。

## 2026-10-31 Skill run snapshot ledger 切片

新增 `008_skill_runs.sql`、平台运行账本服务和 `/api/platform/skills/runs` 入口。运行记录按用户与 request fingerprint 幂等，保存项目、Skill 版本/内容哈希、输入/输出哈希、状态和错误；用户隔离更新已测试。该账本为后续 Worker claim、租约和重启恢复提供事实源。

- 责任文件：`src/apps/platform/migrations/008_skill_runs.sql`、`src/apps/platform/service.py`、`src/apps/platform/api.py`、平台数据库/服务测试。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：平台 Skill 迁移、服务、API 和 Atelier 相关测试将在本切片完成后统一运行。
- 证据边界：尚未实现 queued→running 原子 claim、租约、独立 Worker、队列恢复或多用户生产调度。

## 2026-10-31 Skill run atomic claim 与租约恢复切片

新增 `009_skill_run_leases.sql`，为 Skill run ledger 增加 `lease_owner`、`lease_expires_at` 和 `attempt_count`。平台服务支持原子 claim、活跃租约冲突、过期回收和带 worker 身份的完成更新；API 增加 claim/recover 入口。该切片先验证单写者事务和恢复语义，尚未接独立队列或容器 Worker。

- 责任文件：`src/apps/platform/migrations/009_skill_run_leases.sql`、`src/apps/platform/service.py`、`src/apps/platform/api.py`、平台数据库/服务测试。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：平台 Skill 运行账本、claim、租约和恢复测试将在本切片完成后统一运行。
- 证据边界：当前 Worker 身份是受控 API 字段，尚未实现独立 Worker 凭证、队列租约心跳或跨进程生产恢复。

## 2026-10-31 Worker identity、heartbeat 与跨进程恢复切片

新增 `010_skill_workers.sql` 和按用户隔离的 Worker identity token 哈希。Skill run 支持 token claim、heartbeat、租约续期和跨进程 SQLite 账本竞争；两个 `PlatformService` 实例的恢复测试覆盖 Worker token、heartbeat 和用户边界。该切片仍是持久化队列合同，不是 Redis/PostgreSQL 集群。

- 责任文件：`src/apps/platform/migrations/010_skill_workers.sql`、`src/apps/platform/service.py`、`src/apps/platform/api.py`、平台数据库/服务测试。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：Worker identity、claim、heartbeat、跨进程恢复和平台 Skill 相关测试将在本切片完成后统一运行。
- 证据边界：尚未实现集中式队列、独立 Worker 凭证代理、Redis/PostgreSQL job ledger 或容器级隔离。

## 2026-10-31 Redis/PostgreSQL 队列配置与 Worker 隔离配方切片

新增 `queue_backend.py`，显式支持 sqlite/redis/postgres 队列后端配置校验；新增 `Dockerfile.skill-worker` 和 Compose `skill-production` profile，提供只读文件系统、capabilities drop、no-new-privileges 和 noexec tmpfs 的 Worker 容器边界。该切片验证配置和安全配方，不宣称 Redis/PostgreSQL 已连接或真实 Worker 已提交 Provider 任务。

- 责任文件：`src/apps/platform/queue_backend.py`、`tests/test_skill_queue_backend.py`、`Dockerfile.skill-worker`、`docker-compose.yml`、`docs/operations/skill-worker.md`。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：队列配置单测、平台 Skill/Worker 测试、文档检查和前端 typecheck；真实 Redis/PostgreSQL 现场连接未执行。
- 证据边界：Redis/PostgreSQL adapter、集中式 job ledger、Worker claim 监控和 Provider 执行仍待生产现场验收。

## 2026-10-31 集中队列适配器与隔离 Worker runner 切片

新增 `central_queue.py`：Redis Streams 和 PostgreSQL `FOR UPDATE SKIP LOCKED` 适配器共享统一 enqueue/claim/ack/requeue 合同；新增 `IsolatedSkillWorker` runner 和 Fake backend 回归测试。`requirements-docker.txt` 增加 redis/psycopg 运行依赖，容器配方仍使用受限权限和只读根文件系统。

- 责任文件：`src/apps/platform/central_queue.py`、`tests/test_central_skill_queue.py`、`requirements-docker.txt`、`Dockerfile.skill-worker`、队列/Worker 文档。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：Fake queue runner、队列配置、平台 Skill/Worker 测试、Compose config 和文档检查；未连接真实 Redis/PostgreSQL。
- 证据边界：适配器代码已具备真实连接入口，但 live Redis/PostgreSQL、Provider handler、监控和容器部署仍需环境现场验收。

## 2026-10-31 真实 Redis 现场与 Worker 容器 smoke 切片

新增最小 `skill-worker` 入口和 Worker 专用依赖文件，容器只复制队列适配器与入口，不带 API、模型目录或用户数据。使用 Compose project `lumenx-live` 启动 Redis 7 和 PostgreSQL 16；Redis Streams 写入 `live-redis-2` 后由容器 Worker 消费并 ack，`XPENDING` 为 `0`。修复 Redis block timeout 被客户端抛出后导致 Worker 退出的问题，将其归一为空闲轮询。

- 责任文件：`src/apps/platform/skill_worker_main.py`、`requirements-worker.txt`、`Dockerfile.skill-worker`、`docker-compose.yml`、`src/apps/platform/central_queue.py`、`tests/test_skill_worker_main.py`。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：Redis 容器到 Worker 的真实消费/ack smoke 通过；PostgreSQL 16 容器健康检查通过；队列、平台、Worker 合同测试与 Compose config 待本切片统一回归。
- 证据边界：PostgreSQL adapter 的真实 enqueue/claim/ack 尚未执行；Worker 仍为 dry-run handler，不调用 Provider；尚未完成多用户压力、监控、凭证代理和生产发布门禁。

## 2026-11-01 PostgreSQL 现场并发、Worker 监控与凭证代理边界切片

通过 loopback PostgreSQL 16 现场运行 `scripts/verify_live_skill_queue.py`：24 个任务由 6 个并发 Worker 完成 enqueue → claim → ack，结果为 `claimed=24`、`unique=24`、`duplicates=0`。新增 `worker_runtime.py`，为 Worker 提供无 payload 的结构化计数快照和凭证代理客户端；Provider job 未配置代理时 fail-closed，配置代理时只接收 opaque `credential_ref`，不会把 secret 放入 job 或日志。

- 责任文件：`src/apps/platform/worker_runtime.py`、`src/apps/platform/skill_worker_main.py`、`scripts/verify_live_skill_queue.py`、`tests/test_worker_runtime.py`、`tests/test_skill_worker_main.py`、`docker-compose.yml`。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：PostgreSQL 真实 24-job/6-worker smoke 通过；Worker/队列/平台/Atelier 测试与 Compose 配置待统一回归；凭证代理为受控 HTTP 边界测试，未连接真实 Provider。
- 证据边界：当前监控是 Worker 结构化日志，不是 Prometheus/OTel 集群；凭证代理客户端已接入 fail-closed 合同，但代理服务、密钥轮换、审计与真实 Provider 端到端仍待生产接入。

## 2026-11-01 真实凭证代理、Prometheus/OTel 与多用户生产 profile 验收切片

新增独立 `credential-proxy` 服务：Worker 只能 issue opaque `credential_ref`，Core 使用独立 bearer token resolve，引用默认 300 秒过期，未配置或未知 provider 时 fail-closed。Worker 新增 `/metrics` Prometheus 文本端点；Compose `monitoring` profile 启动 Prometheus 与 OTel Collector，二者通过容器网络抓取 Worker 指标。

- 责任文件：`src/apps/platform/credential_proxy_service.py`、`src/apps/platform/worker_runtime.py`、`Dockerfile.credential-proxy`、`requirements-credential-proxy.txt`、`deploy/prometheus/prometheus.yml`、`deploy/otel/otel-collector.yml`、`docker-compose.yml`、`scripts/verify_live_skill_queue.py`。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：凭证代理 health/issue/resolve 真实容器 smoke 通过；Prometheus target 为 `up`；OTel Collector debug exporter 收到 Worker 指标；PostgreSQL 240-job/12-worker/24-tenant 压力通过，0 duplicate、每租户 10 个。
- 证据边界：当前代理的本地配置适配器从环境变量读取 secret，生产云部署必须替换为 Secret Manager/KMS；OTel 当前使用 debug exporter，告警、持久化远端 exporter、HA 和故障演练仍待接入。

## 2026-11-01 生产门禁、告警规则与远端 OTLP 模板切片

凭证代理增加 `SecretProvider` 抽象和 `/readyz`：缺少 Worker/Core token 时拒绝 ready；本地环境适配器仍明确标记为 Secret Manager/KMS 的替换点。新增 `verify_skill_production.py`，检查代理 readiness、Worker Prometheus 指标、Prometheus target 和 OTel Collector 可达性；云端必须提供非默认 token，不能使用 `--allow-local`。Prometheus 增加 Worker down/失败率告警，OTel 增加远端 OTLP HTTP 配置模板。

- 责任文件：`src/apps/platform/credential_proxy_service.py`、`scripts/verify_skill_production.py`、`deploy/prometheus/alerts.yml`、`deploy/otel/otel-collector-remote.yml`、相关测试与文档。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：`scripts/verify_skill_production.py --allow-local` 返回 proxy ready、Worker metrics up、Prometheus target up、OTel reachable；凭证代理 readiness、监控配置和 42 项 Skill/平台/Atelier 测试通过。
- 证据边界：SecretProvider 真实云厂商实现、远端 OTLP 账号、告警通知渠道、云端 HA/弹性和故障演练仍需部署参数与现场执行。

## 2026-11-01 挂载式 Secret provider 与云端生产门禁切片

新增 `FileSecretProvider` 和 `deploy/credential-proxy-production.compose.yml`：云端通过 Docker secret/Secret Manager CSI 挂载 JSON secret map，生产门禁要求 `LUMENX_CREDENTIAL_PROXY_PROVIDER=file`、非默认 token 和挂载文件存在；每次 resolve 重新读取文件，支持轮换。环境变量 JSON 仅保留本机试运行路径。

- 责任文件：`src/apps/platform/credential_proxy_service.py`、`deploy/credential-proxy-production.compose.yml`、`scripts/verify_skill_production.py`、凭证代理测试与运行文档。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：FileSecretProvider 轮换测试（16 项凭证/Worker/队列测试）与 production Compose override config 通过；未宣称真实云 Secret Manager/KMS CSI 已连接。
- 证据边界：云厂商 secret backend、CSI 驱动、远端 OTLP 账号和 HA 故障演练仍需云环境执行。

## 2026-11-01 Redis pending recovery 与云端无宿主端口 profile 切片

Redis Streams claim 先用 `XAUTOCLAIM` 接管超过 idle threshold 的 pending message，再读取新消息；新增现场脚本模拟 Worker claim 后等待替代 Worker 接管并 ack，已在 Redis 7 容器通过。新增 `deploy/skill-production.compose.yml`：关闭宿主端口，声明 Worker/credential-proxy 双副本和 healthcheck，供 ECS/Kubernetes 转换或 Compose deploy 使用。

- 责任文件：`src/apps/platform/central_queue.py`、`scripts/verify_redis_worker_recovery.py`、`deploy/skill-production.compose.yml`、相关测试与文档。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：Redis pending recovery 现场 smoke（替代 Worker 接管并 ack）、15 项队列/凭证/Worker 测试和云端 Compose override config 通过。
- 证据边界：云编排器副本调度、跨 AZ Redis/PostgreSQL、滚动升级和故障演练仍未在真实云环境执行。

## 2026-11-01 Kubernetes/ECS 安全部署模板切片

新增 `deploy/k8s/skill-runtime.yaml` 和 `scripts/validate_skill_k8s.py`，将 Worker 与 credential-proxy 的云部署约束显式化：双副本、PDB、非 root、RuntimeDefault seccomp、只读根文件系统、drop ALL capabilities、禁止自动挂载 ServiceAccount token、内部 metrics/service、provider Secret 挂载与健康检查。静态安全门禁已通过。

- 责任文件：`deploy/k8s/skill-runtime.yaml`、`scripts/validate_skill_k8s.py`、相关运行文档与测试矩阵。
- 分支/提交：`platform-gate0` / 待提交（本切片完成后记录固定提交）。
- 验证：Kubernetes manifest safety gate、production image gate、Redis recovery、队列/Worker/凭证测试通过；本地 Worker/credential-proxy 镜像构建通过；本机无 Kubernetes API server，未连接真实 Kubernetes/ECS 集群。
- 证据边界：镜像仓库、Secret/KMS CSI、Ingress、跨 AZ 数据层、滚动升级和真实云故障演练仍需目标环境执行。

本机 Kubernetes API 不可用，`kubectl --dry-run=client` 无法完成 server schema 校验，现场只记录为“无集群连接”，未宣称云端部署通过。新增 `--production --image-prefix --image-tag` 门禁，模板中的 `REPLACE` 镜像占位符在生产检查中会被拒绝。

新增 `deploy_skill_runtime.py` 与 `verify_k8s_fault_drill.py`：前者要求 kubectl context、非占位镜像、registry push 和外部 Secret/KMS CSI 标记后才允许 server-side apply/rollout；后者默认只打印 dry-run，只有显式 `--execute` 才会执行 Worker 0→2 副本重启。当前环境没有 registry 登录或 Kubernetes context，故未执行真实发布与故障演练。

## 2026-11-01 上线前最终验收

候选源码提交为 `2a7d218`（本地 `platform-gate0`）。本地最终证据：47 项队列/Worker/凭证/平台/Atelier/Kubernetes 门禁测试通过；前端 typecheck/build 通过（保留 Next export rewrites 警告）；模型目录校验通过；文档结构与文档回归通过；Redis pending recovery 通过；PostgreSQL 240 job / 12 worker / 24 tenant 压力通过，0 duplicate、每租户 10 个；credential proxy ready、Worker metrics、Prometheus target、OTel reachable 均通过；本地 `lumenx-live` Compose profile 全部运行且 PostgreSQL healthy。

- 本地受控候选结论：Conditional Go，可继续内部试运行和云端发布准备。
- 云端公开生产结论：No-Go。GitHub `main` 仍为 `f2a02e2`，`feature/lumenx-core-release` 为 `b9672e7`，尚未接收本地候选；当前无 Kubernetes context、镜像仓库登录、Secret/KMS CSI、远端 OTLP 账号或真实云故障演练证据。
- 上线阻断项：推送固定镜像并记录 digest；在目标集群创建/验证 Secret/KMS CSI；server-side dry-run 与滚动升级；远端 Prometheus/OTLP 与告警通知；Worker/代理重启演练和跨 AZ 数据层恢复；完成 GitHub 发布/PR 后重新绑定提交验收证据。

## 2026-11-01 平台邀请码注册切片

注册逻辑新增 `registration_invites` 持久化表和邀请码管理员入口。生产环境 `PlatformConfig.from_env()` 默认开启邀请注册；注册事务先原子消费有效邀请码，再创建用户，支持最大使用次数、过期时间和重复消费拒绝。前端注册入口增加邀请码必填字段并在提交前规范化为大写。短信验证码未伪造为已接入能力，仍需独立供应商和发送限流方案。

- 责任文件：`src/apps/platform/migrations/011_registration_invites.sql`、`src/apps/platform/service.py`、`src/apps/platform/api.py`、`frontend/src/components/platform/PlatformPortal.tsx`、`frontend/src/lib/platformApi.ts`、`frontend/src/store/platformStore.ts`。
- 分支/提交：`feature/skill-runtime-production` / 待提交（本切片完成后记录固定提交）。
- 验证：平台注册/邀请码服务与 API 测试、前端 typecheck 待本切片统一回归。
- 证据边界：没有实现短信验证码发送、手机号绑定或运营商实名校验；邀请码生成需要管理员 API 或受控初始化脚本。
- 首次部署：`scripts/bootstrap_platform_admin.py` 提供一次性 admin 初始化路径，生产数据库初始化后应立即恢复邀请码强制配置。

## 2026-11-03 仙宫云绑定与 Skill 合同修复切片

修复仙宫云绑定的生命周期和数据边界：账户快照改为 AES-GCM 加密字段，Provider 响应要求结构化 `data`、数值余额和实例列表，verify 回执返回 `credential_id`；撤销通用仙宫云凭证会同步删除绑定，重新验证不会复用失效绑定。verify/clear API 现在要求 `Idempotency-Key`，幂等记录保存请求指纹并拒绝参数冲突。平台默认配置恢复为关闭。

同时收紧 Product Skill 合同：manifest 必须包含 Atelier runtime 所需的描述、分类、提示模板和受控工具集合；system/workspace Skill 的创建和绑定仅限管理员；前端 Skill 编辑器生成完整 manifest，仙宫云界面失败重绑定会清空旧 slot，刷新按钮会实际读取状态 API。

- 责任文件：`src/apps/platform/migrations/012_xiangongyun_bindings.sql`、`src/apps/platform/migrations/013_idempotency_and_xiangongyun_cleanup.sql`、`src/apps/platform/service.py`、`src/apps/platform/api.py`、`frontend/src/lib/platformApi.ts`、`frontend/src/components/platform/SkillSettings.tsx`、`frontend/src/components/platform/XiangongyunSettings.tsx`、`.env.example`、平台回归测试。
- 分支/提交：`feature/skill-runtime-production` / `acef40d`。
- 验证：隔离 runner 执行平台合同、数据库、service、admin 和 Skill API 测试（27 passed）；`npm --prefix frontend run typecheck` 通过；`git diff --check` 通过。
- 证据边界：未执行真实仙宫云 Token、真实 Provider、生产 HTTPS、云端 Secret/KMS、集中式生产数据库或真实多用户部署；实例生命周期和 H3 生成接入仍是 deferred 能力。

## 2026-11-01 独立管理后台第一条纵向切片

新增受管理员角色保护的 Admin Console：管理员概览、用户搜索、角色/启停管理、邀请码生成和审计事件读取。后端新增 `/api/platform/admin/overview`、`/users`、`/audit-events`，前端新增 `#/admin` 与 `AdminConsole.tsx`；修改用户时禁止停用当前管理员及降级最后一个活跃管理员。

- 责任文件：`src/apps/platform/service.py`、`src/apps/platform/api.py`、`tests/test_platform_admin_api.py`、`frontend/src/components/platform/AdminConsole.tsx`、`frontend/src/lib/platformApi.ts`、`frontend/src/app/page.tsx`、`frontend/src/components/platform/PlatformPortal.tsx`、平台架构 README。
- 分支/提交：`feature/skill-runtime-production` / `e1479b2`。
- 验证：`.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_platform_admin_api.py tests/test_platform_skill_api.py -q`（5 passed）；`npm --prefix frontend run typecheck`（通过）。
- 证据边界：该切片仍未提供全量审计筛选、用户密码重置、批量运营报表、真实支付/提现或生产级多管理员工作流；前端管理入口已经独立，但平台 API 仍由同一 FastAPI 组合根装配。

## 2026-11-07 测试短码与平台注册边界切片

远程应用访问短码兑换出的会话现在可以在首次平台注册时免重复输入邀请码；后端将短码哈希与平台用户写入 `platform_test_access_bindings`，同一短码只能绑定一个账户。普通长令牌、匿名请求和已绑定短码继续受生产邀请码门禁保护；前端已在已解锁测试会话中隐藏邀请码输入。

- 责任文件：`src/utils/app_access.py`、`src/apps/comic_gen/api.py`、`src/apps/platform/migrations/016_test_access_bindings.sql`、`src/apps/platform/service.py`、`src/apps/platform/api.py`、`frontend/src/components/platform/PlatformPortal.tsx`、`frontend/src/lib/platformApi.ts`、`frontend/src/store/platformStore.ts`。
- 验证：访问边界、平台 service/API 回归 54 项通过；前端 typecheck 通过；文档结构检查通过。
- 证据边界：该切片只解决测试短码与首次平台注册的重复输入；不改变普通生产注册的邀请策略，也不建立完整账号生命周期或短信验证。

## 2026-11-13 算力文档整理与 Core Artifact Resolver 合同切片

将未跟踪的算力选型资料纳入版本控制：`docs/Dockerfile.csv` 更名为 `docs/storyboard_template.csv`，并与 `docs/算力分析.md`、`docs/SELECTION_TABLE.md`、`docs/routing.yaml` 一起提交。随后新增中性 Core artifact resolver 合同：`ArtifactLookup` 不接受客户端 URL、路径、标题或媒体类型；`ResolvedArtifact` 保存不可变的服务端成果身份、归属、受管媒体引用和合同版本。Core 不导入 Studio、Atelier 或平台代码。

- 分支/提交：`feature/skill-runtime-production` / `dafdb2a`（文档整理）；S1 Core 合同为 `a6bde25`，产品只读 adapter 为 `5efe39c`。
- 验证：文档结构检查及回归通过；`.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_artifact_resolver_contract.py tests/test_artifact_resolver_adapters.py tests/test_core_dependency_boundaries.py -q`（36 passed）。
- 证据边界：Studio/Atelier adapter 仅在注入所有权检查和媒体证明时解析成果；当前没有平台用户到项目的现有归属映射，未接入平台赛事提交和任务交付；没有改变真实生成、支付或生产部署行为。

## 2026-11-13 显式平台项目绑定切片

新增 `017_project_bindings.sql` 和管理员项目绑定 API。平台现在可以按用户、产品、项目和可选 `storage_id` 保存 active/revoked 归属记录；创建/撤销写入审计事件，重复创建同一 active binding 返回幂等回执，resolver 可通过 `is_project_bound` 只读查询。该切片不允许普通用户自助认领项目，也未把 binding 自动接入提交接口。

- 分支/提交：`feature/skill-runtime-production` / `8331449`。
- 验证：`.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_platform_project_bindings.py tests/test_platform_contracts.py tests/test_platform_service.py tests/test_platform_admin_api.py tests/test_core_dependency_boundaries.py -q`（56 passed）。
- 证据边界：绑定只是平台授权事实，尚未证明对应 Studio/Atelier 项目实际存在；resolver ownership callback、真实媒体 probe 和平台提交接线仍待完成。

## 2026-11-13 Core product resolver dispatch 切片

新增 `ProductArtifactResolver`，按显式 `ArtifactProduct` 将 lookup 分发到 Studio 或 Atelier adapter。该组合器不导入产品实现、不修改平台提交行为，后续由应用组合根注入带项目绑定和媒体证明的实例。

- 分支/提交：`feature/skill-runtime-production` / `2287cbf`。
- 验证：`.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_artifact_resolver_contract.py tests/test_artifact_resolver_adapters.py tests/test_platform_project_bindings.py tests/test_core_dependency_boundaries.py -q`（39 passed）。
- 证据边界：尚未把组合 resolver 注入 PlatformService；平台提交和任务交付仍接受旧快照字段。

## 2026-11-13 平台成果 resolver 快照接线切片

`PlatformService` 现在支持由应用组合根注入 Core `ArtifactResolver`。resolver 存在时，赛事提交、认证申请和任务交付必须携带显式 `product`，服务端根据产品 adapter 返回的 `ResolvedArtifact` 覆盖客户端版本、哈希、媒体类型、项目标题和标题，并在平台表中保存受管媒体引用、来源类型、合同版本和解析时间。新增迁移 `018_artifact_resolution_snapshots.sql`，旧本地数据的解析字段保持可空；未注入 resolver 的路径仅保留旧数据兼容与迁移用途。

- 分支/提交：`feature/skill-runtime-production` / `e24a065`。
- 责任文件：`src/apps/platform/service.py`、`src/apps/platform/api.py`、`src/apps/platform/migrations/018_artifact_resolution_snapshots.sql`、`tests/test_platform_service.py`、`tests/test_platform_db.py`、`docs/9-creator-platform-architecture/PLATFORM-DATA-CONTRACT.md`、`docs/9-creator-platform-architecture/PLATFORM-TEST-MATRIX.md`。
- 验证：`.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_platform_service.py tests/test_platform_contracts.py tests/test_platform_project_bindings.py tests/test_artifact_resolver_contract.py tests/test_artifact_resolver_adapters.py tests/test_core_dependency_boundaries.py -q`（62 passed）；`.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_platform_db.py tests/test_platform_service.py tests/test_platform_project_bindings.py tests/test_platform_admin_api.py tests/test_platform_skill_api.py -q`（34 passed）；`python3 docs/agents/tools/check_lumenx_refactor_docs.py` 通过。
- 证据边界：这是 PlatformService 的可注入服务边界，不是生产组合根完成证明；真实 Studio/Atelier ownership callback、媒体 probe、存储身份和应用启动装配仍待下一切片。没有改变真实生成、支付或云端部署状态。

## 2026-11-13 应用组合根装配产品成果 resolver

在 `comic_gen/api.py` 的运行时配置阶段装配 `ProductArtifactResolver`：Studio 使用受管 pipeline 媒体锁、路径约束和哈希验证，Atelier 使用 `AtelierStorage` 的媒体写入 scope 与 publication proof；两者的 ownership callback 都只查询平台 active project binding，并使用当前输出根的 `storage_id` 约束。应用状态保存 resolver 实例，关闭时清理运行时引用。

- 分支/提交：`feature/skill-runtime-production` / `2582376`。
- 责任文件：`src/apps/comic_gen/api.py`、`tests/test_platform_artifact_resolver_app.py`、`docs/9-creator-platform-architecture/PLATFORM-DATA-CONTRACT.md`、`docs/9-creator-platform-architecture/PLATFORM-TEST-MATRIX.md`。
- 验证：`.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_app_lifecycle.py tests/test_atelier_app_lifecycle.py tests/test_studio_storage_safety.py tests/test_media_access_boundary.py tests/test_artifact_resolver_adapters.py tests/test_core_dependency_boundaries.py -q`（100 passed）；`.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_platform_artifact_resolver_app.py tests/test_artifact_resolver_contract.py tests/test_artifact_resolver_adapters.py tests/test_core_dependency_boundaries.py -q`（38 passed）。
- 证据边界：已证明本地应用组合根可以装配 resolver，尚未证明真实平台用户已为每个 Studio/Atelier 项目建立绑定，也未做真实 HTTP 提交、远端对象存储、生产多副本或云端故障演练；No-Go 云端部署状态不变。

## 2026-11-13 平台成果 HTTP 端到端验收切片

新增真实 FastAPI 路由回归：管理员创建 Atelier 项目绑定，创作者通过 `/api/platform/competitions/{id}/submit` 提交成果，平台 resolver 读取 active binding、Atelier publication proof 和受管媒体证明，并用服务端标题、媒体类型和媒体引用覆盖客户端快照。

- 分支/提交：`feature/skill-runtime-production` / `78b9302`。
- 责任文件：`tests/test_platform_artifact_resolver_http.py`、`docs/9-creator-platform-architecture/PLATFORM-TEST-MATRIX.md`。
- 验证：`.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_platform_db.py tests/test_platform_service.py tests/test_platform_project_bindings.py tests/test_platform_admin_api.py tests/test_platform_skill_api.py tests/test_platform_artifact_resolver_app.py tests/test_platform_artifact_resolver_http.py tests/test_artifact_resolver_contract.py tests/test_artifact_resolver_adapters.py tests/test_core_dependency_boundaries.py -q`（73 passed）；`python3 docs/agents/tools/check_lumenx_refactor_docs.py` 通过。
- 证据边界：这是隔离 FastAPI + 内存产品存储的端到端合同证据，不是公网部署、真实对象存储、真实用户数据或云端生产验收；下一步可进入三层算力路由解析器，云端 P10 仍保持 No-Go。

## 2026-11-13 三层算力路由解析与 Studio 预览切片

新增 `src/core/compute_routing.py`，只读加载 `docs/routing.yaml`，按 `stage × shot_type × urgency` 解析草稿、正片和后期路由，并计算带 2 秒 padding、正片 1.5 倍返工系数和 USD/CNY 换算的 `est_cost_cny`。Studio `StoryboardFrame` 与 Atelier `AtelierNode` 增加 `shot_type`、`urgency`、`stage` 标签；旧记录序列化时省略默认值，保持历史快照兼容。Studio 新增只读 `compute_route` 预览 API，不提交生成、不预扣积分。

- 分支/提交：`feature/skill-runtime-production` / `512b236`。
- 责任文件：`src/core/compute_routing.py`、`src/apps/comic_gen/api.py`、`src/apps/comic_gen/models.py`、`src/apps/atelier/models.py`、`frontend/src/lib/api.ts`、`frontend/src/components/modules/StoryboardR2V.tsx`、`frontend/src/components/modules/storyboard-r2v/ShotCard.tsx`、`frontend/src/components/modules/storyboard-r2v/shotNodeHelpers.ts`、`frontend/messages/{zh,en}.json`、`tests/test_compute_routing.py`、`frontend/src/__tests__/compute-route-preview-api.test.ts`、`frontend/src/__tests__/compute-route-shot-node.test.ts`、`docs/SELECTION_TABLE.md`。
- 验证：后端隔离 runner（192 passed）；前端新增路由 API/帧标签测试通过；`npm --prefix frontend run typecheck`、`npm --prefix frontend run test`、`python3 docs/agents/tools/check_lumenx_refactor_docs.py` 和 `git diff --check` 通过。
- 证据边界：Studio 现在可按分镜标签请求只读路由与单镜成本预览，预览不会自动替换生成提交模型、不会预扣积分；仍未接入 Provider admission、真实厂商结算价、预算上限或 UI 中的标签编辑/项目 preset 冻结，草稿/正片/后期规则仍需在真实项目中横评后冻结 preset。

## 2026-11-13 Studio 分镜算力标签可编辑切片

Studio 分镜卡现在可以直接编辑并保存 `stage`、`shot_type`、`urgency` 三个算力路由标签；`frames/update` 与 pipeline 的 CAS 更新链路会校验枚举并持久化标签，路由预估使用保存后的标签。默认值仍保持 `draft / consistency_long / low`，不会改变旧快照或生成提交的模型参数。

- 分支/提交：`feature/skill-runtime-production` / `acef40d`。
- 责任文件：`src/apps/comic_gen/api.py`、`src/apps/comic_gen/pipeline.py`、`frontend/src/lib/api.ts`、`frontend/src/store/projectStore.ts`、`frontend/src/components/modules/StoryboardR2V.tsx`、`frontend/src/components/modules/storyboard-r2v/FieldTagChip.tsx`、`frontend/src/components/modules/storyboard-r2v/ShotCard.tsx`、`frontend/messages/{zh,en}.json`、`tests/test_frame_visual_edits.py`。
- 验证：后端 `tests/test_frame_visual_edits.py` 与路由回归；前端 `npm --prefix frontend run typecheck`、`npm --prefix frontend run test`；文档结构检查和 `git diff --check`。
- 证据边界：标签编辑仅证明本地/隔离存储的持久化契约；尚未接入 Provider admission、预算上限、真实价格或项目级 preset 冻结，云端 P10 No-Go 状态不变。

## 2026-11-13 路由 admission 与预算预检切片

新增 Core `RouteAdmissionRequest`/`RouteAdmissionDecision`：服务端重新解析分镜路由，校验可选的 provider/model/resolution 请求是否与当前路由一致，并按批次检查 `budget_cny`。Studio 暴露只读 `/compute_route/admission` 预检接口；超预算或路由不一致返回明确错误，不提交 Provider、不预扣积分，也不改变既有生成入口。

- 分支/提交：`feature/skill-runtime-production` / `21d8fda`。
- 责任文件：`src/core/compute_routing.py`、`src/apps/comic_gen/api.py`、`frontend/src/lib/api.ts`、`tests/test_compute_routing.py`、`frontend/src/__tests__/compute-route-preview-api.test.ts`。
- 验证：后端路由/预算回归；前端路由 API 回归；Typecheck、全量前端测试、文档检查与 `git diff --check`。
- 证据边界：这是生成前只读 admission 预检，不替换现有 Provider admission，不建立真实平台积分 reservation，也不证明供应商价格或云端部署已可用。

## 2026-11-13 Wan3 runtime route admission 接线切片

为 `docs/routing.yaml` 的 canonical `bailian/wan3` 增加显式 ordered-media runtime 映射：允许 `wan3.0-video` 与 `wan3.0-video-prime`，合同版本为 `ordered-media-v1`。`/projects/{script_id}/provider_video_tasks` 现在可选接收 `compute_route` admission：服务端重新读取已提交 Studio 分镜，校验 `stage`、`shot_type`、`urgency`、时长、对白/音频标记、批次预算和 runtime model；失败在创建 Provider task 前返回 typed error。

- 分支/提交：`feature/skill-runtime-production` / `dc92f51`。
- 责任文件：`docs/routing.yaml`、`docs/SELECTION_TABLE.md`、`src/core/compute_routing.py`、`src/apps/comic_gen/api.py`、`tests/test_compute_routing.py`、`tests/test_studio_ordered_provider_entry.py`。
- 验证：隔离 runner 执行路由与 ordered Provider admission 回归；随后执行 Provider 入口回归、前端 typecheck/全量测试、文档结构检查和 `git diff --check`。
- 证据边界：仅 Wan3 ordered-media 已完成 canonical route 到现有生成合同的映射；Seedance、可灵、H3 等路由尚未接入同一 Provider admission。未建立真实供应商结算价、平台积分 reservation 或云端部署证明；不携带 `compute_route` 的历史请求保持兼容。

## 2026-11-13 Studio Wan3 正片生成按钮接入 route admission

Studio `stage=final` 且选择 Wan3 ordered-media 时，生成按钮在 Provider task 提交前先请求 route preview 和 admission；服务端重新核对分镜标签、runtime model、resolution、时长、媒体标记与批次预估。通过后把 `compute_route` 一并写入本地 pending request，未知回执重试复用同一 admission payload。草稿层、旧 Wan2.x 与未完成 runtime 映射的模型保持兼容路径。

- 分支/提交：`feature/skill-runtime-production` / `5311f96`。
- 责任文件：`frontend/src/components/modules/StoryboardR2V.tsx`、`frontend/src/components/modules/__tests__/StoryboardR2VSubmit.spec.tsx`、`src/apps/comic_gen/api.py`、`tests/test_studio_ordered_provider_entry.py`。
- 验证：后端 30 passed；Storyboard UI 48 passed；前端 `test:all`（标准 142 files / 2120 tests，UI 107 files / 1852 tests）、typecheck、文档检查与 `git diff --check`。
- 证据边界：当前 `budget_cny` 是该批次的服务端估算总额，用于防止客户端路由/价格漂移，不是用户可编辑的项目预算上限；真实项目预算设置、平台积分 reservation、供应商结算和云端部署仍未完成。

## 2026-11-13 Studio 项目级算力预算上限切片

Studio `Script` 新增可选 `compute_budget_cny`，通过 `GET/PUT /projects/{script_id}/compute_budget` 读取或保存；写入必须携带项目 `revision`，服务端使用 CAS，清空预算传 `null`。只读 route admission 和已接线的 Wan3 ordered-media Provider 提交都会重新读取该项目上限，估算批次超过上限时返回 `project_budget_exceeded`，不创建 Provider task。未设置上限的旧项目保持原有行为，旧项目 JSON 在空值时省略新字段。

- 分支/提交：`feature/skill-runtime-production` / `2e91efc`。
- 责任文件：`src/apps/comic_gen/models.py`、`src/apps/comic_gen/pipeline.py`、`src/apps/comic_gen/api.py`、`frontend/src/lib/api.ts`、`frontend/src/store/projectStore.ts`、`tests/test_studio_ordered_provider_entry.py`、`frontend/src/__tests__/compute-route-preview-api.test.ts`。
- 验证：Studio 路由/存储/Provider 回归 106 passed；前端标准测试 142 files / 2121 tests、预算 API 3 tests、typecheck、文档检查与 `git diff --check` 通过。
- 证据边界：这是 Studio 项目级人民币估算护栏，不是平台积分余额、积分 reservation、供应商结算或累计已消费金额；当前没有把项目 cap 自动换算为积分，也未接入真实商业生成全入口。

## 2026-11-13 Studio 项目预算可见编辑入口切片

故事板工具栏现在显示项目预算输入框，支持设置人民币上限或留空表示不限；保存沿用项目 `revision` CAS，成功后必须通过项目 GET 读回确认，失败会恢复上一次已确认值。该控件只编辑 Studio 项目预算，不改变路由规则或计费来源。

- 分支/提交：`feature/skill-runtime-production` / `0be1011`。
- 责任文件：`frontend/src/components/modules/StoryboardR2V.tsx`、`frontend/src/components/modules/__tests__/StoryboardR2VSubmit.spec.tsx`、`frontend/messages/{zh,en}.json`。
- 验证：Storyboard UI 49 passed；前端标准测试 142 files / 2121 tests；typecheck 与 JSON 文案解析通过。
- 证据边界：已完成可见编辑、服务端保存和读回闭环；平台积分 reservation、项目累计消费、其他产品入口和云端发布仍未接线。

## 2026-11-13 项目级平台积分 reservation 身份切片

平台积分 reservation 现在可以携带 `product + project_id`。服务端要求该项目已由管理员建立 active `platform_project_bindings`，并将项目身份及冻结的 `pricing_version` 写入 reservation 和相关账本元数据；同一幂等键重放必须保持项目 scope，改用另一 scope 返回 `idempotency_key_reused`。未携带项目身份的旧 reservation 继续兼容，人民币 `compute_budget_cny` 不会自动换算为积分。

- 分支/提交：`feature/skill-runtime-production` / 待提交（本切片代码与文档将拆分为两个原子提交）。
- 责任文件：`src/apps/platform/migrations/019_credit_reservation_scope.sql`、`src/apps/platform/service.py`、`src/apps/platform/api.py`、`tests/test_platform_db.py`、`tests/test_platform_service.py`、`docs/9-creator-platform-architecture/PLATFORM-DATA-CONTRACT.md`、`docs/9-creator-platform-architecture/PLATFORM-TEST-MATRIX.md`。
- 验证：隔离 runner 执行平台数据库、服务、项目绑定与 Paid Admission 回归（35 passed）；`python -m compileall`、`git diff --check` 通过。
- 证据边界：已建立项目身份与 reservation 的服务端合同，但 Studio/Atelier 图片、视频、音频真实商业生成入口仍未全部传递项目 scope；供应商真实结算、余额充值和云端发布仍未验收。

## 2026-11-30 Studio 分镜生成时长切片

- 分支/基线：`feature/skill-runtime-production` / `b2607d12e1ad87e6daf35a6e9b30c00f4e7d352d`；证据针对含下述修改的本地工作区。
- 责任文件：`StoryboardR2V.tsx`、`storyboard-r2v/ShotCard.tsx`、`storyboard-r2v/shotDurationOptions.ts`、中英界面消息、F11/SJ-03 规范及测试映射所列的两个 Studio 回归文件。
- 验证：前端 Vitest 3.2.7 的 `vitest run --config vitest.ui.config.mts src/components/modules/__tests__/{ShotCardGenerationFeedback,StoryboardR2VSubmit}.spec.tsx`（54 passed）、`tsc --noEmit --incremental false`、文档结构与 diff 检查通过。首次组件测试暴露 2 项翻译命名空间错误，修复后重跑。`.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_wan27_provider_recovery.py tests/test_xiangongyun_h3.py -q`（32 passed）。
- 证据边界：前端回归使用模拟 HTTP，验证已有 4 秒分镜可改为 15 秒、保存读回后提交一个带 `shot_type: single` 的候选；Wan 2.7 的一镜到底只随提示词提交，不发送不支持的字段。未运行真实供应商，未验证成片时长与剪辑。
- 部署：2026-11-30 仅切换静态前端，保留旧目录供回滚，未重启后端或迁移数据库。公网 HTTPS 首页和新 JS 的 SHA-256 均与本机构建一致，`/health` 返回 HTTP 200；未执行付费视频生成。

## 2026-12-01 Studio H3 时长核验与角色卡管理

- 分支/基线：`feature/skill-runtime-production` / `b2607d12e1ad87e6daf35a6e9b30c00f4e7d352d`；已部署此工作区切片，发布验证见下。
- 已复现 H3 批次统一发送项目时长、忽略逐镜头设置的问题。批次现按镜头发送保存后的有效参数；单次和批量共用成片核验，优先取视频流时长，偏差超过 0.5 秒或无法探测均记为失败，不自动重试。批次依据成员任务的持久化状态汇总。
- 项目自有角色卡提供改名、替换主图和删除入口；保留稳定 ID、旧图和历史成片，阻止删除仍被分镜引用的角色。共享角色提示到所属位置操作。角色新建可同时选择主图，已确认创建后重试失败的上传时不会再次创建角色。
- 验证：SJ-02/SJ-03、F04/F11 对应的 4 个 Studio UI 测试文件（88 passed）；隔离 runner 执行 `test_xiangongyun_h3.py`、`test_xiangongyun_manager.py`、`test_studio_character_card.py`、`test_asset_variant_commands.py`、`test_frozen_media_probe.py`（180 passed）；文档检查与 `git diff --check` 通过。
- 证据边界：离线 H3 使用替身供应商和真实临时 MP4；未能唯一定位线上反馈的原任务。部署冒烟未启动 GPU。后续实测见下一条。
- 生产实测（2026-12-01）：新建隔离测试项目，保存单镜头 15 秒并上传合成参考图。批量入口返回 HTTP 500，生产日志确认 `TypeError: Object of type VideoTask is not JSON serializable`；已取消未启动的批量成员。单镜头入口接收 15 秒（任务 `36195194-e1ce-4234-b6a8-b8b29e340230`），但仙宫云拒绝启动 GPU（`GPU型号暂时不可用`），实例保持关机。未送达模型推理、未产生 MP4，真实输出时长与一镜到底仍未验收。
- 批量 HTTP 500 修复（2026-12-01，已上线）：`src/apps/comic_gen/api.py` 将响应字典内的 `VideoTask` 显式转换为 JSON 数据；`tests/test_xiangongyun_h3.py` 新增 HTTP 回归，确认返回 200、保留 15 秒参数、调度一次替身 worker。隔离执行 H3 和 GPU 管理测试共 20 项通过。随后只读查询绑定账号的仙宫云 `/open/gpus`：浙江一区列出的四款 RTX 4090 可用数均为 0，现有 RTX 4090 D 48G 实例仍关机。生产仅更新该行（部署文件 SHA-256 `5c409ccded52517885c65e725cf81f29fe9ebf50ed3fb3878b35ad1947d7f501`），重启 `lumenx.service`，回环和公网健康检查及批量路由注册均通过。未执行数据库迁移、启动 GPU 或重新提交任务。回滚副本：`/www/server/lumenx-h3-batch-hotfix-20261201T061337Z/api.py`。
- 生产发布：2026-12-01 发布前端静态文件与三个后端 Python 文件，重启 `lumenx.service`，未执行数据库迁移。首次公网检查误校验首页 302 响应体，自动回滚；修正为跟随重定向后重新发布成功。已验证本机及公网首页和新 JS 的 SHA-256、公网 `/health` 及后端角色改名 PATCH 路由注册。回滚副本保存在服务器 `/www/server/lumenx-release-20261201T041320Z`。
- 生产批量复验（2026-12-01 18:21，北京时间）：浙江一区 RTX 4090 D 48G 库存显示 1。复核原测试项目无新任务或运行批次后，仅向已关机的原实例提交一条 15 秒 R2V，设置自动关机，HTTP 200（批次 `6182623e-883c-4e77-95da-a177637226ec`，任务 `a088167d-7f3f-449e-8e53-5c3f208bda53`）。仙宫云仍以 `GPU型号暂时不可用` 拒绝开机，批次及任务均为失败终态，实例确认关机。已取消库存巡检，未重试；没有 MP4，时长与切镜未验收。

## 2026-12-01 平台全局密钥与个人凭证隔离

- 全局密钥及共享存储迁入平台管理后台独立入口，多用户模式下由服务端验证管理员身份。个人算力中心独立管理本人的加密凭证，需要显式保存算力来源；仙宫云仍单独绑定。
- Studio 持久化 GPT Image 2 生图接入用户自己的 MuleRouter Key，按原凭证身份绑定已接纳任务；不支持的旧生图入口拒绝个人模式，不回退到全局 Key。
- 本地验证：隔离 runner 运行 `test_studio_gpt_reference_sheet_core.py`、`test_platform_admin_api.py`、`test_platform_service.py`（147 passed）；`ComputeHub.spec.tsx`、`SettingsPageEndpoints.spec.tsx`（12 passed）及前端 typecheck 通过。`SettingsPageMuleRun.spec.tsx` 的 3 项失败在未修改基线复现。
- 边界：未进行双角色浏览器冒烟，不代表其他模型或产品已接通个人凭证；未调用真实付费生图，未部署或提交。

## 2026-12-03 创作工作区设置登录门禁

- 分支 `feature/skill-runtime-production`，基线 `b2607d1`。本条随设置登录门禁提交。
- 入口为 `page.tsx` 和 `WorkspaceSettings.tsx`，由 `runtimeEnvironment.ts` 读取 `comic_gen/api.py` 返回的平台模式。`SettingsPage.tsx` 按部署模式控制全局配置表单，平台后端按管理员角色授权读写。
- 工作区验证通过设置组件回归 14 项、运行环境回归 8 项、前端类型检查和隔离后端环境与权限回归 47 项。`AppAccessGate.spec.tsx` 的 13 项失败在未修改基线同样复现。
- 验证覆盖设置深链、登录和退出后的表单切换、单机设置，以及平台配置读写的角色门禁。发布状态为本地验证。


## 2026-12-04 管理员算力与凭证

- 分支 `feature/skill-runtime-production`，基线 `399fec6`。本条随实现提交。
- 责任范围为平台前端 `ComputeHub`、`PlatformPortal`、`AdminConsole`、`AdminComputeCenter`、`WalletSettings`、嵌入式 `SettingsPage`、`platformApi`，后端平台 `api.py` 和 `service.py`，以及平台数据合同和测试映射。
- 工作区通过前端设置、权限和兑换回归 15 项及 `npm run typecheck`。仅暂存源码的快照通过前端 14 项和隔离后端 27 项，完整类型检查仍报原基线的分镜测试类型错误。算力中心地址与密钥已可保存，实际算力中心对接属于后续工作。

## 个人中心访客导航

- 分支 `feature/skill-runtime-production`，发布源码基于 `a5cdeb9` 与本次提交的 `PlatformPortal.tsx`。本次提交同时更新产品契约、测试映射与台账。
- 访客打开账户子页时显示登录表单。个人中心、收益与钱包、算力与凭证、视频 Skill 和渠道代理标签在登录后显示。
- 2026-12-04 部署至影伴生产。静态产物由上述源码构建，三个后端文件合入生产现有版本并保留热修复。重启 `lumenx.service`，本次发布无需数据库迁移。
- 发布验证通过前端定向回归 17 项、生产 Python 文件语法编译、HTTPS `/health` 和 `/runtime/environment`（200）、匿名访问 `/config/env` 和 `/api/platform/admin/compute-center`（401）。线上首页及其引用的 14 个 JS 文件与构建产物一致。Orca 浏览器核验访客打开钱包深链仅见登录表单，打开工作区设置深链显示登录提示。管理员线上登录与保存、真实算力中心对接未验收。
- 回滚副本保存在生产服务器 `/www/server/lumenx-portal-release-20261203T235636Z-X6QORZ` 的 `backend-before/` 和 `static-before/`。

## Studio 仙宫云原生 H3 端点与生命周期修复

- 范围：`src/models/xiangongyun{,_manager}.py`、Studio `api.py` / `pipeline.py`、批次状态 UI 与对应 H3 测试；分支 `feature/skill-runtime-production` 本地工作树，未部署。
- 现场失败发生在推理前：批次等待 300 秒仍为 `booting`；实例后进入 `running`，仍无 IP 或端口。后续只开机诊断只看到通用 Web/Jupyter 映射，Web 只读探测返回 502，结束后已核实关机。尚未验证原镜像的原生推理接口。
- 部署端仅在验证实际支持 `POST /v1/video/generation` 和其原生就绪协议后设置 `XIANGONGYUN_H3_NATIVE_IMAGE_ID`、`XIANGONGYUN_H3_NATIVE_PORT`、`XIANGONGYUN_H3_NATIVE_READY_PATH`。旧实例缺镜像字段时，可用 `XIANGONGYUN_H3_NATIVE_INSTANCE_IDS` 声明已核实的实例；可选 `XIANGONGYUN_H3_INFERENCE_TOKEN` 与管理凭证分离。未配置不推断端口。Standalone 的显式 `XIANGONGYUN_H3_ENDPOINT` 仍独立可用。
- 验证：H3 隔离后端测试 32 项、批次 UI 测试 1 项和 TypeScript 类型检查通过。无真实生成；15 秒原 MP4 及连续镜头验收仍待验证。

## 仙宫云原生 H3 重建：协议首片

- 本地分支 `feature/skill-runtime-production`，基线 `f116605`，新增 `src/models/xiangongyun_native.py` 与 `tests/test_xiangongyun_native.py`；不修改既有生产路由。
- 核对 [MiniMax 官方 Ref2VA 请求](https://github.com/MiniMax-AI/MiniMax-H3/blob/199b7d0e1fd95e7b3eafa8c15eca692534142427/scripts/readme/reproducible-768p-ref2va-request.sh) 与 [SGLang 部署手册](https://docs.sglang.io/cookbook/diffusion/MiniMax/MiniMax-H3)：`POST /v1/videos`、查询及下载按返回 ID；官方示例为 768p／5 秒，与 15 秒能力范围区分。新客户端按明确实例映射，仅用独立推理凭证；提交响应不明不自动重发。
- 隔离 H3 测试（native/adapter/manager）共 41 项通过。尚未注册 Studio 新路线，也未完成独立部署服务或端到端恢复。原实例的单张 4090 D 48G 未验证 15 秒 768p Ref2VA。未部署、启动 GPU 或发真实生成。

## 仙宫云原生 H3 重建：权重核对与运行时镜像配方

- 本地分支 `feature/skill-runtime-production`，基线 `f116605`。在 [厂商资料记录](../../../1-api-reference/xiangongyun-h3.md) 核对官方权重修订 `12253298adb81e36757eabebb81d2ba1c0cc70cc`、Ref2VA 文件清单、同修订许可证；未下载权重、未验证权重字节。记录了商业标识、地域、转分发与托管约束，未认定生产已合规。
- `services/xiangongyun_h3/` 提供固定 SGLang v0.5.23 NVIDIA `linux/amd64` 摘要的构建配方与启动器；不打包权重，使用固定修订的只读挂载，运行时仅监听容器回环。此为内部运行时，不含 Studio 接线或持久化鉴权网关。
- 验证：BuildKit 解析到固定 AMD64 基镜像元数据；`--check` 在 ARM64 本机构建器仍报 `InvalidBaseImagePlatform`。启动脚本语法检查通过，缺少固定权重时退出码为 1。Docker Hub 公布基镜像压缩层约 16.1 GB，宿主数据卷仅约 14 GiB 空余，未启动完整拉取和解压，未产出镜像。该切片未上传、开机或生成。

## 仙宫云原生 H3：单卡卸载现场预检

- 本地工作树 `feature/skill-runtime-production`，基线 `f116605`；`services/xiangongyun_h3/serve-ref2va.sh` 新增 `single-gpu-offload`，旧四卡默认值保留。Shell 语法、两种配置的替身参数和缺权重退出检查通过；不代表推理已就绪。
- 2026-12-04 浙江一区单张 RTX 4090 D 48G 实例启动成功：驱动 610.43.03，主机内存 120 GiB。官方权重元数据和 PyPI 可访问；SGLang 依赖安装未完成。`/root/cloud` 为 WebDAV 挂载，小文件 mmap 成功，但创建符号链接返回 I/O 错误；系统盘可用约 100 GiB，不足以容纳约 144.1 GB 的 Ref2VA 权重。需另外验证无符号链接的普通文件快照方案及大分片读盘性能。
- 未加载权重或提交生成；现场主动关机释放测试 GPU，未动旧实例；系统盘保留。
- 存储修复：`services/xiangongyun_h3/README.md` 将 WebDAV 下载方式改为固定修订的 `--local-dir` 普通文件目录；`services/xiangongyun_h3/verify-shard.py` 按官方 LFS 大小与 SHA-256 逐字节校验首个 transformer 分片。5,227,812,968 字节的本地稀疏替身完成 mmap 全读，拒绝超过 4 GiB 位置的损坏和符号链接。未下载实际分片，也未在仙宫云 WebDAV 上验证大文件；当前控制台仅显示容量，未取得无需 GPU 的实际挂载入口。

## 仙宫云 WebUI 首片与 Studio 原片回收

- 分支 `feature/skill-runtime-production`，基线 `f116605`，本地候选。空白 CUDA 容器部署后未完成依赖/权重准备，未发生成任务。预装影视工作台 WebUI 则以单张 4090 D 48 GB、¥3.49/小时完成一条约 43 分钟的正式文生视频。原始 MP4 视频流 15.000 秒、1344×756、24 fps、360 帧，含 AAC；逐帧场景检测无疑似硬切，未完成目视复核。原片已取回，测试 GPU 已释放。
- Studio 受影响切片：分镜 WebUI 指引与原片导入、候选与显式采纳、单镜/批量可用性，以及相关中英文文案。WebUI 不接管付款、任务查询或 GPU 生命周期；原片导入不触发云请求。WebUI 结果不代表严格 768p、Ref2VA 或可用自动 API。未部署生产。
- 本地验证：隔离后端 42 项、Studio UI 86 项、TypeScript 类型检查、文档一致性与 `git diff --check` 通过。隔离 HTTP 测试使用测试 MP4 核验导入原字节与显式选用；此次没有在 Studio 浏览器中进行真实云端提交或完整现场验收。

## 2026-12-05 Studio 组装音轨对齐与未分配场景包

- 分支 `feature/skill-runtime-production`，基线 `f116605` 的本地工作区候选。`pipeline.py` 按镜规范化可拼接流、按视频时长裁剪或补齐音轨，短 BGM 单层循环；保留选片来源、时效性和旧成片。`project_package.py` 在闭包、校验和重映射保留合法空场景标识，仍拒绝非空悬空场景。
- 隔离后端 132 项通过。用真实 15 秒 H3 原片（32 kHz）和 2 秒本地替身（48 kHz）经真实 loopback API 分别合成/混音；均完整解码，画面流 17.000 秒，音频流分别 17.001 / 16.982 秒。15.4 秒处实测存在第二镜声和配置的 BGM。便携包通过 ZIP 校验，重导入产生独立项目、保留空场景和已选候选，复制成片与源成片字节一致。未复跑浏览器、供应商生成或生产部署。

## Studio H3 本地持久化调度

- 基线 `feature/skill-runtime-production` / `f116605` 加已有未发布工作树改动。本切片涉及 Studio `xiangongyun_scheduler.py`、`api.py`、`pipeline.py`、H3 adapter/manager 与批次 UI/API 类型；不涉及生产数据库迁移。
- 整批校验后进入本地 SQLite 等待队列；仅分配已验证兼容、初始关机且未被占用的既有实例。开机或生成结果未知时不自动重发，隔离该实例；释放需要独立读回。第一版单机串行，不自动部署、接管运行实例或接入 ComfyUI。无法证明推理终态时需要人工核验，未提供自动解锁。
- 隔离后端回归 102 项通过，前端 H3 定向 UI 2 项、TypeScript 类型检查和 `git diff --check` 通过。测试使用替身；未连接生产、未开机、未提交真实生成，15 秒／768p 原片仍待独立验收。

## Studio 剧本分析凭证上下文修复

- 基线 `feature/skill-runtime-production` / `f116605` 加已有工作树改动。本切片：`api.py` 的提取预览/重解析、`llm_adapter.py`、`test_llm_environment.py`、`test_reparse_revision_contract.py`。线程保留请求的凭证及计费上下文，用户密钥对应的 SDK client 不进入共享缓存，BYOK 缺少匹配凭证时拒绝而非借平台密钥；DashScope 拒绝访问时提示核对密钥、地域及模型授权。
- 隔离回归初次 115 passed / 1 failed；失败为现有 `test_preview_cache_expires_with_time_or_extraction_prompt[expiry]`：HEAD 已存在 1800 秒缓存与测试 301 秒过期预期不一致。后续只更新测试，覆盖 1799 秒仍复用与 1800 秒重新解析；同组隔离回归 117 passed，`git diff --check` 通过，缓存策略未改。
- 预发布：以线上两文件的校验和为基线，只移植剧本分析修复到 `api.py` 与 `llm_adapter.py`。在同机隔离目录用线上 Python 依赖、临时项目和替身 SDK 验证健康、提取预览、重解析、用户凭证隔离与拒绝访问时不重试且不暴露密钥。复核线上两文件校验和未变、服务 active、公网健康正常。未使用真实供应商凭证、未上线、未启动 GPU。
- 2026-12-07 生产发布：只替换经预发布核验的 `api.py` 与 `llm_adapter.py`，未修改前端、数据库或 H3。重启 `lumenx.service` 后公网 `/health` 正常，两条剧本路由均已注册，使用不存在的项目探测均返回 404，未触发供应商调用；两文件校验和匹配候选包。真实 DashScope 账号授权待验。

## Studio H3 ComfyUI 本地执行路线

- `feature/skill-runtime-production` / `f116605` 工作树候选：新增 `xiangongyun_comfyui.py`，接入 Studio 批量入口、SQLite 调度和成片写回。默认旧协议；不改变生产数据库。
- 隔离 H3 与 Studio 回归 110 项通过（含 8 项 ComfyUI 替身场景）。真实 MP4 样本验证字节、视频流时长与尺寸；模拟管理端确认释放。该阶段未读取真实 `.env`、未部署、未启动 GPU。
- 同一基线的工作树后续切片：从已运行的同镜像实例确认 ComfyUI 8188 并只读导出 API 工作流，未生成。以 `config/xiangongyun/h3_comfyui_pinngoo.json` 接入真实导出图，调整 Studio 批次接纳与 `xiangongyun_comfyui.py` 的宽高映射、上传输入和动态参考图；使用 `test_xiangongyun_comfyui.py` 与部分实测节点结构作本地替身验证。隔离 H3 与 Studio 恢复回归 112 项通过。配置保持显式启用，未部署、未为本次回归开机。修改后的工作流云端接纳、24 GB 出片、15 秒 768p 实机结果与独立释放读回仍待验证。

- 灰度候选（同分支基线 `f116605`）：H3 专属文件为 `src/apps/comic_gen/xiangongyun_scheduler.py`、`src/models/xiangongyun_comfyui.py`、`src/models/xiangongyun_native.py` 和 `config/xiangongyun/h3_comfyui_pinngoo.json`；从混合改动仅提取 `api.py` 的 H3 路由和队列生命周期、`pipeline.py` 的接纳/恢复/原片写回、`xiangongyun.py` 与 `xiangongyun_manager.py` 的 H3 执行和管理、及配套媒体探测变更。未经生产基线比对与部署审批，不是可上线包。候选 profile 文件 SHA-256：`c49fd3de241b4b675c8220c43665f0fdb7ae7ecbdd8000e6fd25daf2deb4d493`。本地替身覆盖指定账号和项目、一次接纳、库存变化、停用后恢复与完整宽高校验。报价来源仍未核实，未部署、未开机。
- 从干净 `f116605bc72060f8b65310f001d75e52bfb280ba` 组装 H3 专用候选，隔离定向回归 122 项通过；导出的补丁在另一份干净基线上通过 `git apply --check`，应用后候选文件逐字节匹配。补丁 SHA-256：`8188a562038bcde937d826914c848d4f7e92811d672714483210caca87fd70ad`。公开 API 说明和 API Playground 实例示例未找到可核实的含镜像费实例级恢复报价；这不证明供应商没有该接口。经用户决定，费用门禁改为：供应商返回 `restore_quote` 时优先采用，否则以实例自身 `price_per_hour`（≤ ¥2.39/小时）为上限依据并要求余额覆盖两小时，跑完后核对实际扣费。门禁改动后管理端与 ComfyUI 定向回归 35 项通过（含费率缺失、超上限、报价优先、余额不足）；上述补丁 SHA 对应改动前的门禁，需重新导出。
- 首次真实提交（本地 8766 独立模式，非生产）：从影伴提交唯一一次 H3 R2V 批次 `1514c517-5b91-4a29-a73a-296d7b2e3348`（既有同镜像实例 `wtk4sbzl1iq2apfk`、单镜 5 秒 768p→1344×768、一张项目内已保存参考图、自动释放）。提交前余额 ¥13.44645054，实例 `shutdown`。批次在约 300 秒后失败，错误 `H3 推理服务未就绪`：就绪等待使用默认 300 秒上限，实例仍为 `booting`。ComfyUI `/prompt` 提交次数为零，余额未变。失败原因当时被通用文案覆盖，无法区分"实例启动超时"与"探测失败"。
- 该次尝试暴露并已修复三处自身缺陷（工作树，未部署）：ComfyUI 路线就绪等待改为 `COMFY_READY_TIMEOUT_SEC=900`；失败原因保留供应商细节（超时秒数、最后状态、探测结果）；`release_and_verify` 新增 `release_pending`（开机未完成、确认从未发出释放）与 `release_unconfirmed`（已发出、结果未知、禁止重放）区分，`observe_release` 仅在 `release_pending` 且实例离开 booting 时补发一次释放。此前旧代码在该情形下不会再释放，而手动释放接口又拒绝非 `done` 行，形成 GPU 无人释放的死锁。定向回归 45 项通过。GPU 释放结果待核验后补记。
- 第二次真实提交已完成（本地 8766 独立模式，非生产）：批次 `5b0afd53-39e3-4a91-9f98-c66c5a9993d9`，幂等键 `h3-second-20261208-01`，复用既有同镜像实例 `wtk4sbzl1iq2apfk`，1800 秒就绪上限。批次 1/1 完成并写回任务 `576ed1f4-8ac2-4a74-a696-23e852591398`，原始 MP4 保存在本地 `video/video_h3_576ed1f4-8ac2-4a74-a696-23e852591398.mp4`，ffprobe 核验 H.264、1344×768、5.166667 秒、124 帧并含 AAC 音轨。批次 `release_status=released`；独立仙宫云 `/open/instances` 回读 `status=shutdown`、单张 RTX 4090 D，余额最终 ¥13.28829708。分镜对应的 video task 已完成并持久化 `video_url`，未自动选片到 `selected_video_id`，需在 Studio UI 中按产品选择语义由用户确认是否选中。
- 生产部署方案已写入 [仙宫云 H3 API 参考](../../../1-api-reference/xiangongyun-h3.md) 的“生产部署方案（仅准备，未执行）”章节：生产默认旧协议、ComfyUI 灰度关闭；先以生产基线重打候选包和回滚包，再部署代码但保持灰度关闭，随后仅对指定账号/项目/既有实例开启单次灰度；上线前后核对 profile、费用/库存、原始 MP4、项目写回、实际扣费和 GPU 释放；异常时关闭灰度并恢复旧协议，已受理外部任务只查询原任务和执行释放，不删除队列或回滚数据库。方案未部署、未修改生产配置。
- 生产代码部署预检（灰度保持关闭）：以生产现行五个受影响文件的只读快照检查刷新后的八文件候选（SHA-256 `9c110bb1502169a03e0d48a0a494aec90b999720348fad0005515bdf452009a3`）；`git apply --check` 在 `api.py`、`pipeline.py`、`xiangongyun_manager.py`、`media_probe.py` 四处失败。生产还保留旧批次入口；候选在灰度关闭时会把非灰度请求转到要求显式原生 H3 配置的路由，不能当作保持旧行为的代码部署。须基于生产快照保留旧处理器和既有修复，并在隔离环境证明关闭时旧入口行为等价，再重打候选与回滚包。公网 `/health` HTTP 200；没有写入生产、没有重启生产、没有开机或提交生成。
- 基于上述生产只读快照重做七文件 H3 候选（工作分支 `feature/skill-runtime-production`，周边测试源码基线 `f116605`；未提交、未部署）。补丁 SHA-256 `fa9802099f559775bf6710620a60d29ae61ee3060792f4f8003a9d445c45522f`；在独立快照通过正向 `git apply --check`、应用后文件逐字节比对、逆向应用并恢复基线。保留生产旧处理器、旧推理模型和媒体探测；未设置或显式关闭灰度时，不要求原生合同、不切换旧入口。隔离运行 `tests/test_h3_production_legacy_equivalence.py`、`tests/test_xiangongyun_manager.py`、`tests/test_xiangongyun_comfyui.py`，27 项通过：其中 6 项对照旧状态、批次提交、批次查询和释放的 HTTP 响应及替身调用，2 项验证无既有队列文件时的实际应用启动不创建 H3 队列。未使用真实供应商、未重启生产。上线前仍需重新校验线上文件哈希和在途批次；开启灰度前另核对旧批次与灰度实例的互斥、发布环境及供应商库存字段。
- 生产仅代码部署完成：应用上条 SHA-256 对应的七文件补丁（4 个旧文件、2 个新增 Python 模块、1 个新增工作流 profile），仅重启 `lumenx.service`。切换前五个基线文件校验和一致；项目存储无 `pending` / `processing` 视频任务，近两小时服务日志无 H3 批次提交记录，此核对不等同于供应商侧全量确认。切换后服务 active，本机及生产域名反代 `/health` 通过；逐一核对七个线上文件的 SHA-256 与通过回归的候选一致。保留原始源码归档，反向补丁检查通过，未执行回滚。
- 生产只读冒烟：旧 `GET /projects/{script_id}/xiangongyun/batch/{batch_id}` 用不存在的项目和批次 ID 返回预期的 HTTP 404 `Batch not found`，验证旧查询处理器已挂载；不代表真实批次查询或生成通过。复核运行进程与持久配置均未启用灰度，无 H3 持久队列。未改生产配置或迁移数据，未启动 GPU、未提交生成。生产灰度实机验证与 15 秒原生 768p 连续镜头验收仍待进行。
- 生产灰度只读预检：服务 `.env` 仅发现平台开关与凭证加密密钥，未发现可供服务进程直接使用的仙宫云访问令牌或灰度绑定变量；生产状态接口返回 `verified=false`、余额与实例列表为空、无 active batch。近 24 小时日志无 H3 批次提交，项目存储无 `pending` / `processing` 视频任务。因无法在不改配置的前提下读取平台绑定账号、目标项目、既有实例的供应商库存、机房和费用字段，本次不放行灰度、不启动 GPU、不提交任务。
- 重新读取生产平台凭证后的只读灰度预检：平台数据库存在有效的仙宫云绑定，直接使用已存绑定完成供应商只读查询，余额为 ¥13.01652784。既有 H3 镜像实例 `wtk4sbzl1iq2apfk` 当前 `shutdown`，价格 ¥2.39/小时，镜像为已验证 H3 profile，供应商返回机房名“浙江一区”但实例 `data_center_id` 为空，且实例字段未提供可核验的 24 GB / 单卡绑定信息。供应商库存接口显示浙江一区有 7 张 RTX 4090 D 24 GB，费用 ¥1.99/小时，满足库存存在但不能补足既有实例机房 ID 门禁。生产仍未配置灰度 actor/project/instance 绑定变量，服务进程未启用灰度；无持久 H3 队列、无在途视频任务、近 24 小时无 H3 提交。凭证已确认可读，灰度仍因绑定变量和既有实例字段不足而不放行，未开机、未改配置、未提交任务。
- 已写入生产灰度绑定变量并重启服务加载：actor 对应已绑定仙宫云凭证的生产平台账号，project 为已绑定的“`H3 15 秒一镜到底 · 生产验收 2026-12-01T05:50:59.057Z`”，instance 为 `wtk4sbzl1iq2apfk`；`PILOT_ENABLED` 保持 `0`，未开启灰度。只读复核确认 actor/project/instance 精确匹配，目标实例仍关机、H3 镜像匹配、余额与浙江一区 24 GB RTX 4090 D 库存可读；管理端门禁仍返回“无法确认原实例已关机且绑定单张指定 GPU 和机房”，原因是实例 `data_center_id` 为空。服务健康正常，无 H3 队列文件，无生成或 H3 提交日志。已保留配置变更前的受控 `.env` 备份，未启动 GPU、未提交任务。
- 供应商未提供修改既有实例 `data_center_id` 的公开写接口；针对只返回 `data_center_name` 的旧实例响应，生产 `pilot_preflight` 增加了确定性兼容映射。只有当 `/open/gpus` 对同名机房、同型号、24 GB 显存和正库存唯一解析出数值机房 ID 时才继续原有精确 ID 门禁，多候选、缺字段、错误型号、错误显存和全局库存仍拒绝。单文件修复经 33 项隔离管理端/调度回归通过，生产保留原文件回滚备份，服务重启后健康 200。
- 修复后的生产只读灰度预检通过：目标实例实时仍为 `shutdown`、`RTX 4090 D`、单卡、H3 镜像、¥2.39/小时，库存接口按“浙江一区”唯一解析 `data_center_id=1`，24 GB RTX 4090 D 可用 7 张、库存价 ¥1.99/小时；余额 ¥12.98907784，满足两小时实例费率。`PILOT_ENABLED=0`，无 H3 队列文件，近十分钟无开机、部署、释放或生成调用，健康检查 HTTP 200。未启动 GPU、未提交任务。

- 2026-12-09 生产灰度单次测试：已由登录后的 Studio 影伴页面选中 1 个分镜，选择 `仙宫云 H3 R2V`、5 秒、768p、自动关机和仙宫云批量入口，并点击一次“启动服务器并批量生成”。生产日志确认请求到达 `POST /projects/0afe756a-6f6e-4fd1-aac6-43806c1633ea/xiangongyun/batch_generate`，返回 HTTP 400；服务错误为分镜校验失败，批量请求未携带参考图片 URL。没有创建 batch ID、provider task ID 或 idempotency receipt，没有启动 GPU，也没有 MP4、项目写回或可追踪原任务。按一次性约束未重发。测试后独立仙宫云回读仍为 `shutdown`，余额 ¥12.96162784；24 GB RTX 4090 D 浙江一区库存为 7。已重启服务并将 `XIANGONGYUN_H3_COMFYUI_PILOT_ENABLED=0`，服务为 active，灰度关闭。此次结果是生产灰度接纳失败，不是视频生成验收通过。

- 2026-12-09 参考图修复与单次复测（`feature/skill-runtime-production` / `f116605`）：Studio H3 批量请求在无标签参考图时将已保存的当前分镜图放入 `reference_image_urls`；后端在显式引用和已有标签解析之后回退至活动 T2I 或已保存分镜图。隔离 H3 回归 65 项、生产旧路由对照 8 项、前端批量 UI 2 项、TypeScript 检查及生产静态构建通过。只发布生产基线上的 H3 批量表单与灰度接纳补丁；后端候选 SHA-256 `ed04c0585d2f4512f578396286bcd7dd7e1b8b725004c58d49d062d9a7a09479`。确认无在途任务后，在 headless 实际读取的 `data/config.json` 中开启原有范围的灰度。Studio 仅提交一次，生产返回 HTTP 422：指定实例、单镜 5 秒、1344×768、幂等键与自动释放的组合校验未通过。未取得实际请求体，不能确认哪个字段不符；部署基线的批量时长取全局参数而非界面显示的逐镜时长，是待核对点。持久队列 0 条，未开机、未生成、未重发。独立读回实例 `shutdown`，余额前后均为 ¥12.93417784；实际运行配置已关闭灰度，服务重启后健康。生产参考图接纳和生成仍未验收。

- 2026-12-09 H3 逐镜分辨率修复（`feature/skill-runtime-production` / `f116605` 工作树）：线上只读发现批量请求将使用全局 `720p`，足以触发灰度 422；没有上次请求体，不能认定这是当时唯一不符项。`StoryboardR2V.tsx` 与 `XiangongyunBatchBar.tsx` 改为逐镜解析分辨率并写入每个批次项，H3 不支持的共享值回退到模型默认值。离线 UI 回归 `XiangongyunBatchDuration.spec.tsx`、`StoryboardR2VSubmit.spec.tsx` 共 55 项通过，TypeScript 检查通过；HTTP 由测试替身接收，验证了单镜 5 秒 `768p` R2V、已有参考图、自动释放和 UUID 幂等键，并验证同批不同镜头保留各自分辨率。未部署、未提交真实请求、未开机、未改灰度。

- 2026-12-09 H3 逐镜分辨率生产基线候选（未部署）：以已发布参考图修复的源快照及静态入口 SHA-256 `952fd723a76fe185c068d4b9a0de488ac2fd5cee725b17ab1da2516c585c4e40` 为基线。仅移植逐镜分辨率逻辑及一条 Studio 请求回归，不移植工作树内的时长、后端或其他变更。隔离候选 Studio UI 50 项、TypeScript 检查和 `/static` 静态构建通过；模拟请求验证单镜 5 秒、768p R2V、已保存参考图、自动释放和客户端幂等键。已核对生成 HTML 的静态资源引用和未改公共资源。候选静态入口 SHA-256 `ce99832ee84e156c2087ef7843cc74e94f5f02a069561521f30cfe3a32e25f76`；本地 `/tmp/lumenx-h3-resolution-release.gzgJxY/` 保留 `h3-resolution-static.tar.gz`、`rollback-reference-static.tar.gz` 和 `SHA256SUMS`，两份归档校验通过。部署前须重新只读核对线上基线及灰度状态。候选验证期间未改生产、未提交真实请求、未开机。

- 2026-12-09 H3 逐镜分辨率仅前端发布：切换前核对线上五个静态入口、后端 API 基线、灰度关闭和无在途任务；保留旧入口并先同步、校验新静态资源，再切换入口。发布后公网 Studio 入口 SHA-256 为 `ce99832ee84e156c2087ef7843cc74e94f5f02a069561521f30cfe3a32e25f76`，公网主页面 JS 与服务器副本一致。后端文件及服务 PID 未变、健康检查通过；灰度仍关闭，项目在途视频任务和 H3 持久队列均为 0。回滚入口保存在 `/www/server/lumenx-h3-resolution.40yg2V/before`，旧静态资源保留。未提交生成请求、未开机；生产生成仍未验收。

- 2026-12-09 生产限定灰度单次验收通过：仅从影伴 Studio 提交单镜 `frame_aa10ccd0` 的 H3 R2V 请求（5 秒、768p、自动释放），HTTP 200；批次 `0d602ef2-66cf-4539-bbea-5d371a54f450`，影伴任务 `8dd9408f-3c52-406b-97b0-c007c1663558`，ComfyUI 原任务 `d506b14a-a1ef-49fe-900a-36e925eae6da`。批次完成 1/1，无错误。原始文件 `data/output/video/video_h3_8dd9408f-3c52-406b-97b0-c007c1663558.mp4` 保留，479125 字节，SHA-256 `0fd5de0a109c819396f63a4478cfca556701bc85f353d5faffbf7e7fad29193b`；ffprobe 确认 H.264、1344×768、5.166667 秒、124 帧及 AAC 音轨。持久化项目修订 22 的镜头视频路径及 `selected_video_id` 均指向本次结果。仙宫云独立读回原实例 `wtk4sbzl1iq2apfk` 为 `shutdown`，原批次 `done/released`。关闭实际 headless 配置中的限定灰度并重启后，服务健康，配置、`.env` 和进程环境均确认灰度关闭。试跑前余额 ¥12.93417784，确认释放并关闭灰度后 ¥12.78166696，账户净扣款 ¥0.15251088（余额差额，非供应商逐项账单）。未重发生成或关机请求；CronList 确认无遗留定时巡检。本记录仅验收本次限定单镜链路。

- 2026-12-09 H3 预发布接纳（`feature/skill-runtime-production` / `09cbd72` 工作树，未提交）：`api.py`、`xiangongyun_scheduler.py` 和 `test_xiangongyun_staging_admission.py` 新增默认关闭的独立接纳入口和不可派发队列；替身验证同项目在原批确认终结和释放后接受第二批，原有 pilot 仍限一次。隔离 H3、调度、管理端、ComfyUI 及预发布套件共 82 项通过。新增单批/日预算超限拒绝、释放后顺序重复接纳和预算拒绝不写入任务的回归。预发布队列仍停在 `admission_held`，未验证第二次真实生成。未部署、未改生产、未调用真实供应商、未开机。

- H3 预发布顺序执行离线切片（`feature/skill-runtime-production` / `b03cc90`，工作树）：`xiangongyun_scheduler.py` 增加显式注入替身的隔离调度入口，`api.py` 在缺少实际金额时保留当日已结束批次的估算占用。`test_xiangongyun_staging_admission.py` 验证双批顺序执行、原回执恢复、停止新接纳后继续追踪、确认释放前拒绝第二批、未知提交不重发及库存变化时不启动。隔离 H3 回归 85 项通过。未接真实预发布算力、未改生产、未启动 GPU。

- H3 Studio 预发布离线接线（`5aa1c83` / `276cb14`）：隔离应用启停预发布 worker，Studio 可接纳单镜、读取原批次并跟踪释放；替身验证同项目两批顺序完成和响应不明时不重发。H3 后端定向离线回归 86 项通过。未部署、未调用真实供应商、未启动 GPU。

- 2026-12-09 新项目生产限定灰度收尾（北京时间）：项目 `edbdccc3-65c5-45a8-af64-ab6de31c88c6` 的 `frame_ab28b124` 仅提交一次 H3 R2V（单镜 5 秒、768p、已保存参考图、自动释放），HTTP 200；批次 `be8eccec-a26f-4e65-a6e0-d82890b2b60b`，影伴任务 `84c07974-c2f5-436d-a6b4-c19ebaed4408`，完成 1/1。原始 MP4 `data/output/video/video_h3_84c07974-c2f5-436d-a6b4-c19ebaed4408.mp4` 为 531543 字节，SHA-256 `d7528efdaaef811b0c10d047b2523c7be82fb6120c5d7395b410b2708ab11d22`；ffprobe 确认 H.264、1344×768、5.166667 秒、24 fps、124 帧及 AAC 音轨。项目修订 7 已持久化分镜关联的已完成任务与候选视频；分镜 `selected_video_id` 和 `video_url` 仍为空，未自动选片。本次验收覆盖单镜生成、候选写回和自动释放，不覆盖自动选片、15 秒或预发布同项目重复执行。
- 同次释放及费用核对：19:22:12 实例 `wtk4sbzl1iq2apfk` 仍为 `shutdown_backing_up`；19:27:59 仙宫云独立读回 `shutdown`，影伴原批次 `done/released`，确认 GPU 已释放。随后只关闭限定灰度开关（`data/config.json` 与 `.env`），保留原绑定，预发布保持关闭；重启后运行进程确认生效，回环及公网 `/health` 均 HTTP 200。试跑前余额 ¥12.56207158，释放、关闭灰度后 19:30:37 复核余额 ¥12.40881468，**账户净扣款 ¥0.15325690**（按余额差计算，未取得供应商逐项账单，不能核定单批费用构成）。未重发生成或关机请求。

- 2026-12-09 H3 预发布真机适配器准备（`feature/skill-runtime-production` / `1dfe33e` 基线，工作树）：新增 `xiangongyun_staging_hardware.py` 及离线运输层回归，复用现有仙宫云、ComfyUI 客户端和隔离队列接线。工厂默认关闭接纳与硬件执行，限定实例和推理端点，不接入默认启动路径。隔离后端定向六套共 97 项通过，含模拟开机、原回执查询与释放读回；未接入本地监听服务、未使用真实凭证、未调用供应商、未开机、未改生产。

- H3 独立测试入口（`feature/skill-runtime-production` / `1dfe33e` 基线，工作树）：新增 `xiangongyun_staging_entry.py` 和启动回归，不接入现有影伴。4 套隔离回归 43 项通过，另以本地回环服务验证健康、鉴权状态、关闭接纳与独立队列，验证后已停止监听。未部署、未联系供应商、未开机、未改生产。

- 2026-12-09 影伴页面复测（批次 `7c52eba2-fa91-4a3e-9fa6-6a5e08182a7f`）：生产调用栈确认请求落入旧 `run_xiangongyun_batch_worker`，其固定 300 秒就绪等待超时；不是 ComfyUI 队列超时。Headless 实际读取 `data/config.json`，仅修改 `.env` 没有启用限定灰度；页面模型标签不能作为路由证据。单文件调度器候选仅通过本地 ComfyUI 14 项回归，且与线上管理客户端的 `wait_until_ready` 签名不兼容，已还原生产调度器及 `.env`、重启并验证回环健康；实际灰度保持关闭。没有 ComfyUI 回执、MP4 或选片写回，未重发。仙宫云实例在批次失败后读回仍 `running`，仅对该实例发出一次受理成功的关机请求；`shutdown_backing_up` 不能作为最终释放证据。下一次真实提交前须确认 GPU 为 `shutdown`，并在已登录的绑定项目验证状态接口确实返回 ComfyUI 灰度能力、指定实例及无阻塞项；不能仅核对进程环境或页面文案。

- 2026-12-09 H3 在线日志复测（`feature/skill-runtime-production`，生产调度器 SHA-256 `5a6ddbacb76ed7820e486bb8bfb2ab8036c4aed5d470281eadfa5db00c15a087`，本轮未改代码）：上一轮真实 ComfyUI 批次 `fb90638f-c0dc-466f-a8f3-7d66ead5e5cf` 的参考文件扩展名为 `.png`，内容为 HTTP 404 JSON。旧任务没有保留失败节点，不能确认具体异常。本轮换用此前成功使用的 PNG，校验文件签名、解码和上传后字节一致性。限定灰度绑定新项目 `de58d766-f172-4f87-b453-991c482b1224`，从影伴分镜只提交一次 5 秒、768p、自动释放请求。批次 `68e7319d-b39e-4257-ab47-4fa807e00524`，影伴任务 `3fe2f168-1dd8-490c-a582-6586fc1f6a26`。实例在线期间以只读轮询读取 ComfyUI 原任务 `74691021-8448-4031-beb7-4e7ce7f486c8` 的 `/history`，HTTP 200 且状态为 `success`。原始 MP4 696384 字节，SHA-256 `485434f3a2fffb42034991bbaf04ba4227a93057ee8a5e5f5b8a4be4be43570d`；ffprobe 确认 H.264、1344×768、5.166667 秒和 AAC 音轨。分镜 `frame_46138868` 已持久化关联并选中该任务，登录浏览器请求媒体范围返回 HTTP 206。北京时间 23:48:31 核对批次 `released`、实例 `shutdown`。余额由 ¥12.05250848 降至 ¥11.91651381，账户差额 ¥0.13599467。未重发生成或额外发送关机请求。北京时间 23:54 只关闭生产 `data/config.json` 的限定灰度开关并重启服务，回环与公网健康检查均为 HTTP 200。登录后的项目状态不再返回 ComfyUI 灰度能力，原批次仍可查询且为 `completed` / `released`，仙宫云实例为 `shutdown`，余额仍为 ¥11.91651381。

- H3 隔离入口 15 秒接纳（`feature/skill-runtime-production` / `105a718` 基线，工作树）：`api.py` 仅在隔离队列接纳路径允许单镜 15 秒／768p，保留原有 5 秒及媒体、预算、库存、幂等和自动释放门禁。`test_xiangongyun_staging_admission.py` 验证 15 秒规格原样传给替身 ComfyUI 适配器，生产灰度入口对 15 秒返回 422 且不写任务。隔离 H3 后端六套共 94 项通过。未部署、未改生产、未联系供应商、未开机或提交真实生成。

- 2026-12-10 H3 生产单次 15 秒试验（`feature/skill-runtime-production` / `105a718` 工作树）：本地 `api.py`、`test_xiangongyun_staging_admission.py` 和 `XiangongyunBatchDuration.spec.tsx` 验证默认关闭、限定绑定以及一次接纳；隔离后端 95 项和 UI 57 项通过，强化 H3 15 秒请求断言后该套 2 项再次通过。生产候选仅基于线上 API 移植限定补丁（SHA-256 `c38aff60dcc2aaca2daf3d3fcbe5330e77363cba5c6ccd204de9f177cf7396d9`）。绑定新项目 `fe47f303-f329-4f07-9a25-5a73db038e33` 的 `frame_d32bccbe` 及已解码 PNG，从影伴页面只提交一次；任务 `3425f767-2453-40c2-b5b4-e73dead31bdc` 持久记录单镜 15 秒／768p、R2V 及一张参考图。批次 `0070e4ee-a8c0-4c07-abec-674677aa06f9`，ComfyUI 原任务 `265407df-8e21-4f07-bcb3-93f64349d167`。在线 history HTTP 200、执行 `error`，节点 `289`（`SamplerCustomAdvanced`）、`torch.OutOfMemoryError`；24 GB RTX 4090 D 本次无 MP4。回执 `done/failed/released`；供应商先为 `shutdown_backing_up`，随后独立读回 `shutdown`。余额下降 ¥0.05437660（仅余额差）。未重发生成或关机。已撤回试验配置与 API（恢复 SHA-256 `b742a9c580a13cca2f512c5541f06449fba8f5d9a749286b8152e847769eaec1`），回环／公网健康 HTTP 200，登录页灰度能力已关闭，原回执仍返回 HTTP 200。

- 2026-12-10 H3 48 GB 限定补丁（`feature/skill-runtime-production` / `105a718` 工作树）：`api.py`、`xiangongyun_scheduler.py`、`xiangongyun_manager.py` 为单次 15 秒试验加入默认关闭的 48 GB 预检，覆盖页面状态、接纳、调度及开机前复核。只允许浙江一区单张 RTX 4090 D 48G、原镜像及不高于 ¥3.69／小时的含镜像恢复报价。`test_xiangongyun_staging_admission.py` 覆盖错误规格、机房、报价、库存、并发与开机前库存变化；隔离后端六套共 96 项通过。未部署、未改生产、未开机。

- 2026-12-10 H3 48 GB 生产出片：按本次授权在生产候选 `PILOT_48G_SWITCH` 路径免除价格门槛，复用原 Pinngoo H3 镜像和浙江一区实例 `wtk4sbzl1iq2apfk`，一次开机指定单张 RTX 4090 D 48G，推理前供应商读回确认。四套本地隔离 H3 回归 81 项通过，生产候选开机参数及错绑拒绝经过离线替身验证。从影伴项目 `31de732f-a91e-456c-a027-f68dc1e576c7` 的 `frame_8f619602` 提交一次 15 秒／768p R2V，使用一张已保存参考图及自动释放。原批次 `399f5623-655f-449d-a987-349c9bce74ad`，影伴任务 `e01ae1de-618b-4328-ada6-40f6ed47d0ab`，ComfyUI 任务 `62d3c488-160a-4e7e-ac88-90218d521a31`。在线监视读到 history HTTP 200，成片以持久回执、项目写回及原文件核验为准。
- 原始 MP4 `data/output/video/video_h3_e01ae1de-618b-4328-ada6-40f6ed47d0ab.mp4`，4,015,842 字节，SHA-256 `9be7910e556bf30c0fd03a34ff7a84ddb8f77c4212c853ee411d4c19877a400c`。完整解码通过，H.264、1344×768、24 fps、362 帧、视频流 15.083333 秒、AAC 15.008 秒。任务 `completed`，分镜已自动选用该任务的 MP4。登录浏览器验证授权媒体 Range HTTP 206，浏览器实际解码并开始播放。画面连续性未做目视验收。
- 原批次 `done/released`，供应商由 `shutdown_backing_up` 进入 `shutdown`，关机读回仍显示最后选定的 48 GB 规格。余额 ¥11.68493812 → ¥11.05650514，差 ¥0.62843298，为余额观测值，逐项账单未核对。已校验并恢复试验前配置及 API、scheduler、manager 三处生产源码并重启 `lumenx.service`。回环和公网健康 HTTP 200，登录后状态与原回执 HTTP 200，项目无试验协议或试验实例，原媒体 Range HTTP 206。一次提交，一条回执。

- 2026-12-10 H3 48 GB 正式入口（`feature/skill-runtime-production`，`8712812` 基线工作树）：在原 Studio 批次入口新增默认关闭的 `FORMAL_48G_*` 绑定，限单镜 15 秒／768p R2V、一张项目内参考图及自动释放。正式入口按用户授权免除报价、费率、余额、单批和每日预算门禁。接纳持久化并限制同一 Studio 队列一个付费在途正式批次，核验目标机房库存与开机后实际 48 GB 规格，供应商独立关机后可提交下一批。旧 pilot 与隔离 staging 继续采用原政策。七套隔离 H3 后端测试共 145 项通过，包含替身两批顺序执行、写回和独立释放。 Studio 定向前端 67 项、TypeScript 类型检查和 `git diff --check` 均通过。本轮未调用真实供应商、未开机、未更改生产。

- 2026-12-10 普通账号 H3 48 GB 正式批次（`feature/skill-runtime-production`，`ed5c419` 基线工作树）：`api.py`、`xiangongyun_scheduler.py`、`xiangongyun_comfyui.py`、`xiangongyun_manager.py` 与 Studio 分镜／批次栏新增默认关闭的个人正式路径。普通账号用本人的仙宫云绑定选择已有实例，单镜 15 秒／768p R2V、一张已保存项目参考图及自动释放。双账号替身验证凭证、实例和回执隔离，停接与重开仍查询原回执，备份和凭证变化期间保留占用，原实例关机后下一账号可提交。隔离后端六套 157 项、Studio 前端四套 75 项、TypeScript 类型检查、文档链接及 `git diff --check` 通过。该轮本地验证未修改生产或实际绑定，未调用真实仙宫云、开机或提交真机生成。

- 2026-12-10 15:32（北京时间）普通账号 H3 48 GB 正式上线。四个后端文件基于已校验的生产源码合入，Studio 静态包基于 `ed5c419` 构建。生产候选隔离定向 31 项通过，两个本次未发布的 15 秒灰度用例排除。扩大回归范围后 59 项通过、19 项失败，原生产基线复现了这 19 项。本次保留部署前的后端、运行配置与静态站点备份。上线后核验公网及回环健康、固定入口状态接口、发布的 HTML 与 JavaScript。用已有登录账号在非固定项目只读验证个人入口及禁用提交状态，页面提示该账号没有符合要求的已关机实例。15:32:15 浙江一区 RTX 4090 D 48G 库存读回为 0。部署后生产队列仍有 7 条历史记录、0 条个人正式批次，本轮未提交生成或启动 GPU。 从干净的 `ed5c419` 提取本次提交范围后，隔离后端四套 114 项和前端三套 69 项通过。

- 2026-12-10 普通账号 H3 多机房选机（`feature/skill-runtime-production`，`b95ac52` 基线工作树）：普通正式入口的配置、管理客户端、API、调度器和 Studio 批次栏支持配置多个机房，并按所选实例绑定机房、按机房独立核验库存。新增机房用供应商机房 ID，浙江一区保留旧名称兼容。隔离后端四套 128 项、批次栏前端 13 项及文档检查通过。北京时间 20:12:50 普通账号的供应商库存目录仍仅返回浙江一区，账号实例 0 台；20:10:58 读回浙江一区 4090 D 48G 可用 1 张。新增机房线上开放与普通账号 15 秒真机生成仍待资源满足。此轮未修改生产、创建实例或发出付费生成。

## 2026-12-11 影伴顶部导航课件入口

- 分支/基线：`feature/skill-runtime-production` / `b95ac52` 工作树；候选基于与生产首页校验值一致的上次静态发布快照，只加入下列两个前端文件。
- 责任文件：`frontend/src/components/layout/TopNavbar.tsx`、`frontend/public/yingban-training.html`。顶部「入门课件」在新标签页打开同站静态 HTML，保留原「课程培训」入口；不涉及后台、数据迁移或密钥。
- 验证：隔离目录中 Next 静态导出通过；补齐仓库自带的风格测试夹具后 TypeScript 检查通过。产物含菜单链接，课件与源文件逐字节一致。生产静态发布完成：保留旧首页与索引备份，先补齐带内容哈希的静态资源和课件，再切换首页；公网首页、导航包、课件校验及健康检查通过，后端进程未重启。Orca 在生产首页确认原「课程培训」保留，点击「入门课件」打开正确的公网课件地址。

## 2026-12-11 影伴「算力与凭证」供应商凭证分层

- 分支/基线：`feature/skill-runtime-production` / `b95ac52` 工作树。
- 代码结论（先分析后改动）：管理后台「供应商凭证」对应 `/config/env`，读取 `request.app.state.runtime_environment.snapshot()` 这一进程级运行时环境，保存写入服务端配置文件并整进程重新发布，属全站共享的平台兜底密钥；后端以 `require_platform_config_admin` 强制 401/403。普通用户的供应商凭证是另一层：`platform_credentials` 按 `user_id` AES-GCM 加密保存，经 `credential_ref` 与 ContextVar 按请求注入，BYOK 模式下缺失时拒绝、不回落平台密钥。
- 改动：`ComputeHub` 按角色分层——所有登录用户可见「供应商凭证（我的）」（个人 BYOK），管理员额外可见「供应商凭证（平台）」（全站兜底密钥）与「系统全局密钥（管理员）」（算力中心端点、积分换算与发放）；非管理员经深链也只会落到个人标签页。`PlatformPortal` 传入 `isAdmin` 并按角色解析 `#/providers` 深链；管理后台同名标签改为「供应商凭证（平台）」；个人页文案说明两层归属。
- 验证：`AdminComputeTabs.spec.tsx` 覆盖普通用户不见平台级标签、管理员四项标签可见，`vitest` 4 项通过，TypeScript 类型检查通过。真实页面复测：隔离后端（临时 SQLite）+ 前端 3008，真实管理员账号登录后可见四个标签并能加载脱敏的全局密钥表单；真实普通账号登录只见「供应商凭证（我的）」与「仙宫云 H3 GPU 算力」，平台级标签不出现。验证用账号与临时库均在隔离目录，未改动生产数据。

个人中心账户卡片新增「我的供应商凭证」入口。普通用户入口、个人凭证设置和后台标签权限共 6 项前端测试通过，前端类型检查通过。

## 2026-12-13 影伴分镜静帧模型与参考图

- 分支和基线为 `feature/skill-runtime-production` / `23a117c` 工作树。责任文件为 `src/apps/comic_gen/{pipeline,storyboard}.py`、`src/models/{image,qwen20_image_contract,qwen20_image_http}.py`、`frontend/src/components/modules/{StoryboardR2V,StoryboardComposer}.tsx`、`frontend/src/store/projectStore.ts` 及 F10 对应回归和文档。
- 单帧与批量共用已保存的分镜图模型和画幅，catalog ID 解析为渲染器模型 ID。自动参考按绑定角色、场景、道具排序并去重，角色参考考虑景别，显式参考按提交顺序优先。写回保护覆盖实际使用的角色、场景和道具参考。零张或一张符合条件的本地参考继续走 Qwen Core 原请求读回，其他 Qwen 分镜输入走同步请求，最多三张参考。Wan 2.7 分镜请求拒绝截断或丢弃已传入的参考，未开通时不会自动换型号提交。
- 验证：隔离后端 265 项通过，含实际公开 API 与假 HTTP 的单帧、批量、有序发送、超限零提交、Wan 未开通单次提交和写回保护。前端 143 项组件回归、34 项请求日志回归及 TypeScript 检查通过。测试使用合成媒体与假供应商回执，待真机小样验证画质和成本。此轮未部署，也未发起付费生成。

## 2026-12-17 H3 48G 保温复用与多镜提效

- 分支和基线为 `feature/skill-runtime-production` / `e76a89b` 工作树。定位到线上 15 秒 H3 任务每次单镜提交后强制关机释放，重复支付约 2.5–3 分钟冷启动并叠加全局串行占用；线上既有 15 秒任务中位数约 11.9 分钟、5 秒约 5.9 分钟。
- 正式 H3 48G 入口改为支持 1–10 镜、每镜 5 或 15 秒、1344×768、每镜一张已保存参考图，仍保持单付费批次占用和自动释放。完成批次按 `XIANGONGYUN_H3_COMFYUI_WARM_IDLE_SEC` 保留原实例保温复用（默认 600 秒，0 秒关闭，最多 3600 秒），只允许相同账号、凭证和绑定实例的下一正式批次复用；旧回执不重复释放，保温到期或停接后按原回执单次关机并读回。队列记录阶段时间戳，前端展示保温状态、允许复用提交和 5/15 秒选择。
- 验证：隔离后端 H3 管理、调度、ComfyUI 与接纳回归 134 项通过；前端 H3 组件与分镜提交回归 71 项通过（其中 H3 组件 15 项）；前端 TypeScript 检查通过。测试使用假供应商、假 ComfyUI 与合成媒体，未连接真实仙宫云或发起付费生成；本轮未部署，真实开机耗时、保温策略成本和线上效果需部署后验证。

## 2026-12-17 H3 时长与平台 GPT 生图提示

- 分支和基线为 `feature/skill-runtime-production` / `c08304e` 工作树。责任文件：`frontend/src/components/modules/storyboard-r2v/XiangongyunBatchBar.tsx`、`frontend/src/components/modules/__tests__/XiangongyunBatchDuration.spec.tsx`、`src/apps/comic_gen/llm.py`、`tests/test_storyboard_processor_errors.py`、`frontend/src/components/platform/ComputeSettings.tsx`、`frontend/src/lib/studioAssetImageRequest.ts`、`src/apps/comic_gen/api.py`。
- H3 48G 正式批次不再默认把所有选中镜头统一设为 15 秒：默认跟随各分镜 5/15 秒设置，可显式切换全部 5 秒或全部 15 秒；界面显示成片合计秒数和逐镜分解，提交逐镜时长。分镜提取提示增加目标总时长约束，明确 15 秒脚本不得拆成 45 秒。
- 平台积分池说明改为默认由平台统一调用、无需绑定第三方账号；GPT Image 2 平台通道或平台凭证未配置时，前端将 422 的 `studio_gpt_image_runtime_not_supported` / `Invalid MuleRun profile` 转为明确提示。上线 GPT Image 2 平台积分生成仍需平台配置 `MULEROUTER_API_KEY` 并接入媒体积分扣费；本次未改生产配置。
- 验证：前端 H3 定向 Vitest 16 项通过，TypeScript 检查通过；隔离后端 H3 与分镜提取 178 项通过。未部署生产，未发起付费生成。

## 2026-12-17 分镜单帧产品参考图

- 分支和基线为 `feature/skill-runtime-production` / `c08304e` 工作树。责任文件：`src/apps/comic_gen/{models,api,pipeline}.py`、`frontend/src/components/modules/StoryboardR2V.tsx`、`frontend/src/components/modules/storyboard-r2v/shot-panel/T2ISubsection.tsx`、`frontend/src/components/modules/storyboard-r2v/{ShotCard,shotNodeHelpers}.ts`、`frontend/src/store/projectStore.ts`、`frontend/src/lib/api.ts` 及对应回归与文案。
- 分镜帧新增已保存的 `reference_image_urls`，生成面板可上传、移除最多 3 张产品/参考图；上传后通过帧更新命令保存并参与重读，生成时显式传给渲染器。带作者参考图的帧不走 Qwen Core 单参考快路径，改走已有显式参考路径；未上传时保持原路径。
- 验证：隔离后端 200 项通过；前端相关组件与请求回归 83 项通过、TypeScript 检查通过。未部署生产，未发起付费生成。

## 2026-12-17 平台媒体积分定价管理

- 分支和基线为 `feature/skill-runtime-production` / `c08304e` 工作树。责任文件：`src/apps/platform/{service,api}.py`、`tests/test_platform_admin_api.py`、`tests/test_platform_service.py`、`frontend/src/lib/platformApi.ts`、`frontend/src/components/platform/AdminComputeCenter.tsx`、`frontend/src/components/platform/AdminComputeTabs.spec.tsx`。
- 管理员可在算力设置发布媒体积分单价（供应商、模型或 `*` 默认价、图片/视频/音频、每单位积分、价格版本），写入审计事件并停用同键旧活动版本；同版本同价幂等，同版本改价返回 409。媒体预扣结算改为读取预扣时冻结的价格版本，避免发布新价影响进行中的任务。
- 验证：隔离后端管理 API 与平台服务 29 项通过；前端管理面板 Vitest 5 项通过、TypeScript 检查通过。此轮仅提供定价管理与估算/结算能力，生成入口的媒体积分预扣与结算接线、GPT 真实单价配置及充值支付通道仍未完成；未部署生产，未发起付费生成。

## 2026-12-17 GPT Image 2 平台积分预扣与结算

- 分支和基线为 `feature/skill-runtime-production` / `c08304e` 工作树。责任文件：`src/apps/comic_gen/{api,asset_image_execution,asset_image_models}.py`、`tests/test_studio_gpt_reference_sheet_core.py`、`frontend/src/lib/studioAssetImageRequest.ts`、`frontend/src/__tests__/studio-gpt-reference-request.test.ts`。
- 平台积分模式下，Studio 的 GPT Image 2 持久化生图请求在接纳提交前按当前媒体定价创建积分预扣；无可用单价返回 422 `pricing_unavailable`，积分不足返回 402 `insufficient_credits`，且不写入请求、不调用供应商。预扣记录随请求持久化，执行完成后按已完成成员数结算，全部未完成且无未知状态时释放；仍有待确认或未决成员时保留预扣等待处理。同客户端请求幂等重放不重复扣费。BYOK 及其他图像模型路径未改动。
- 前端将积分不足与未配置 GPT 单价映射为明确中文提示。
- 验证：隔离后端核心图像模型、API、工作线程、HTTP 错误与 GPT 参考图回归 467 项通过；前端图像请求回归 86 项通过、TypeScript 检查通过。仍未接入用户在线充值、阿里云/DashScope 图像扣费、未知状态自动对账与生产部署；未发起付费生成。

## 2026-12-17 平台积分对账与个人算力面板明细

- 分支和基线为 `feature/skill-runtime-production` / `c08304e` 工作树。责任文件：`src/apps/comic_gen/asset_image_execution.py`、`tests/test_studio_gpt_reference_sheet_core.py`、`frontend/src/components/platform/ComputeSettings.tsx`、`frontend/src/components/platform/ComputeHub.spec.tsx`。
- GPT Image 2 平台积分请求在幂等重放时会核对仍为 `reserved` 的预扣记录：若请求已终态，则按当前成员状态再次执行幂等结算或释放并更新记录，避免“平台已结算但记录未落盘”时长期占用；未决或待确认成员仍保留预扣。个人算力面板新增平台媒体积分单价表和最近积分流水，展示预扣、结算、释放和发放记录。
- 验证：隔离后端 GPT 参考图与平台扣费回归 123 项通过；前端算力面板与管理后台回归 7 项通过、TypeScript 检查通过。仍未接入用户在线充值、DashScope 图像扣费、供应商配置或生产部署。

## 2026-12-17 DashScope 平台积分扣费开关

- 分支和基线为 `feature/skill-runtime-production` / `c08304e` 工作树。责任文件：`src/apps/platform/config.py`、`src/apps/comic_gen/{api,asset_image_execution}.py`、`tests/test_platform_admin_api.py`、`tests/test_studio_core_image_admission.py`、`frontend/src/lib/studioAssetImageRequest.ts` 及对应前端回归。
- 平台积分生图扣费新增供应商白名单 `LUMENX_PLATFORM_MEDIA_BILLING_PROVIDERS`，默认 `mulerouter`，仅对允许供应商的 Studio 持久化生图请求预扣/结算；配置 `dashscope,mulerouter` 后阿里云图像同样走平台积分预扣与冻结价结算。未列入白名单的供应商保持原行为，避免在尚未上线充值通道时阻断存量 DashScope 用户；非法值启动时报错。
- 前端未配置单价提示改为通用图像模型文案。
- 验证：隔离后端接纳与平台配置/服务回归 78 项通过；前端 GPT 参考图请求回归 48 项通过、TypeScript 检查通过。此轮未开启生产 DashScope 扣费、未接入在线充值、未部署或发起付费生成。

## 2026-12-17 支付宝扫码充值算力积分

- 分支和基线为 `feature/skill-runtime-production` / `c08304e` 工作树。责任文件：`src/apps/platform/{alipay,config,service,api}.py`、`src/apps/platform/migrations/030_credit_recharge_orders.sql`、`tests/test_platform_alipay_recharge.py`、`tests/test_platform_db.py`、`frontend/src/lib/platformApi.ts`、`frontend/src/components/platform/ComputeSettings.tsx`、`frontend/src/components/platform/ComputeHub.spec.tsx`。
- 新增充值订单表与用户接口：按当前平台兑换比例（`credits_per_yuan`）创建 `pending` 支付宝电脑网站支付订单并返回 RSA2 签名收银台链接；用户打开支付宝收银台扫码支付后，异步通知携带订单号、金额和交易状态。回调强制校验 RSA2 签名、应用 ID、订单存在性、金额一致性和状态，首次成功交易在单事务内写入充值积分流水并标记已支付，重复通知幂等返回成功；按既有规则为绑定学员的代理结算充值佣金。
- 支付宝通道仅在配置 `LUMENX_ALIPAY_APP_ID`、`LUMENX_ALIPAY_PRIVATE_KEY`、`LUMENX_ALIPAY_PUBLIC_KEY`、`LUMENX_ALIPAY_NOTIFY_URL` 后启用（可选 `LUMENX_ALIPAY_RETURN_URL`、`LUMENX_ALIPAY_GATEWAY`），缺项或非 HTTPS 配置启动失败；未配置时创建订单返回 503 且前端显示明确提示。个人算力面板新增充值金额、预计积分、打开收银台和支付后刷新到账状态。
- 验证：隔离平台充值、迁移、服务、管理 API、鉴权与任务修复回归 40 项通过；前端算力面板与管理后台回归 8 项通过、TypeScript 检查通过。未配置生产支付宝商户参数、未部署生产、未发起真实支付；真实签名联调与公网回调需商户参数就绪后进行。

## 2026-12-17 H3 48G 多实例并发调度

- 分支和基线为 `feature/skill-runtime-production` / `c08304e` 工作树。责任文件：`src/models/xiangongyun_comfyui.py`、`src/apps/comic_gen/xiangongyun_scheduler.py`、`src/apps/comic_gen/api.py`、`tests/test_xiangongyun_staging_admission.py` 及 H3 API 文档。
- 新增默认单路、可显式开启至 5 路的正式批次并发。固定入口支持 `FORMAL_48G_INSTANCES` 实例池和 `FORMAL_48G_PROJECTS` 多项目列表；个人与固定入口共享 `FORMAL_48G_MAX_CONCURRENCY`（1–5）。每个在途批次独占不同实例，接纳检查实例与并发容量；并发路径开机后立即返回，不再在等待就绪时阻塞其他队列行。原有单实例同步路径、幂等、保温复用、释放读回、规格核验和未知结果隔离保持兼容。
- 状态接口返回 `capability.concurrency_limit`；全池占用或达到上限时 `reservation_blocked=true` 并在接纳前返回 409。仍不自动部署实例，5 路需运营预先准备 5 个符合条件的已有实例并承担供应商峰值费用。
- 验证：隔离 H3 回归 167 项通过（含新增配置、个人 5 批并发与固定 5 实例池并发测试，使用假供应商与假 ComfyUI）；未连接真实仙宫云、未开机、未提交真实生成、未部署生产。

## 2026-12-17 H3 同一项目多批次并发

- 分支和基线为 `feature/skill-runtime-production` / `c08304e` 工作树。责任文件：`src/apps/comic_gen/xiangongyun_scheduler.py`、`src/apps/comic_gen/api.py`、`frontend/src/components/modules/storyboard-r2v/XiangongyunBatchBar.tsx` 及对应后端/前端回归与 H3 API 文档。
- 并发上限大于 1 的正式入口现在允许同一项目同时接纳多个批次，每批仍独占一个不同实例；同项目在途批次若选择相同分镜（按 `frame_ids` 交集）在接纳前返回 409，避免重复付费生成与写回冲突。并发上限为 1 的项目占用规则保持不变。批次提交提交任务时容忍同项目并发 H3 批次只追加 `video_tasks` 造成的修订号前进，其他项目改动仍按存储冲突处理。
- `/status` 新增 `active_batches` 列表（在途、未结算、保温及最新回执），保留 `active_batch` 最新回执；个人实例返回 `available`。分镜页批次栏改为同时展示和轮询多个在途批次，并按 `capability.concurrency_limit` 在容量未满且所选分镜不重叠时继续允许提交。
- 验证：隔离 H3 候选回归 156 项通过（新增同项目 5 批并发、重叠分镜 409、容量满 409 与 `active_batches` 状态测试，使用假供应商）；`XiangongyunBatchDuration.spec.tsx` 17 项通过，TypeScript 检查通过。未连接真实供应商、未开机、未提交真实生成、未部署生产。

## 2026-12-17 影伴分镜保存和静态发布复验

- `fix/yingban-cf18213-acceptance` 从 `cf18213` 建立。后端 `390dc12` 修改 `src/apps/comic_gen/{api,models,pipeline,project_package}.py`，限定分镜参考图更新、复制、包导入和显式渲染参考输入。隔离回归 408 项通过，覆盖 0/3/4 张、空值和历史数据兼容、整包原子拒绝及超限零提交。前端构建、TypeScript 和参考图组件 67 项通过。
- 发布检查 `dda0e0c` 修改 `scripts/check_web_static_export.py`、前端 CI 与远程服务配方。原验收报告把 webpack 的两个纯 CSS chunk 误判为缺失 JS。浏览器实际加载两组依赖时，7 个 JS 与 2 个 CSS 全部 HTTP 200。检查器在原部署包与隔离重建产物上通过，并在移除实际 JS 或 CSS 的副本上报错。
- 北京时间 23:06 仅更新四个后端生产文件，文件哈希与 `390dc12` 一致。首次就绪检查在服务监听前触发回滚；核对原文件和服务恢复后延长等待并重试成功。保留四个原文件和可执行的回滚流程。静态制品保留 `cf18213`，公网 49 项入口及资源与原发布包逐字节一致，健康与 OpenAPI 均 HTTP 200，分镜更新请求公开 `maxItems: 3`。
- 本次线上采用公开只读验证和浏览器资源烟测。分镜入库合同由隔离项目实测，未执行生产写入、登录工作区冒烟或付费生成。

## 2026-12-19 Studio H3 48G 生成预检（第一阶段 01/02 切片）

- 分支和基线为 `feature/skill-runtime-production` / `cf18213` 工作树。责任文件：`src/apps/comic_gen/api.py`、`tests/test_xiangongyun_staging_admission.py`、`frontend/src/lib/api.ts`、`frontend/src/components/modules/storyboard-r2v/XiangongyunBatchBar.tsx`、`frontend/src/components/modules/__tests__/XiangongyunBatchDuration.spec.tsx` 及 H3 API 文档与测试矩阵。
- 新增只读 `POST /projects/{script_id}/xiangongyun/batch_preview`。固定与个人正式入口均按当前保存的分镜解析提示词、显式/标签/已选参考图，检查 5/15 秒、768p、R2V、自动释放、参考图数量与本地保存、重复分镜和在途重叠；返回并发阻塞与费用来源说明。GPU 费用保持单列，不将不确定金额显示为平台积分。预检不接纳、不持久化、不启动实例。
- 分镜页正式 H3 批次栏在所选镜头、时长或参考变化时自动刷新预检，显示本次与全片时长、逐镜状态和阻塞项；预检返回阻塞时禁用提交。预检请求失败时保留原提交路径并以服务端接纳校验为准。
- 验证：隔离 H3 回归 62 项通过（`tests/test_xiangongyun_staging_admission.py`、`tests/test_xiangongyun_scheduler.py`，含新增 2 项预检测试）；前端 `XiangongyunBatchDuration.spec.tsx` 18 项通过，TypeScript 检查通过。使用假供应商/合成素材；未连接真实供应商、未开机、未扣费、未部署生产。第一阶段剩余：结果复用与局部重拍、任务中心与完整回归（复用/版本能力仍需按 01 盘点确认）。

## 2026-12-19 Studio 生图费用确认与 H3 结果复用/局部重拍（第一阶段 03/04 切片）

- 分支和基线为 `feature/skill-runtime-production` / `cf18213` 工作树。责任文件：`src/apps/comic_gen/api.py`、`src/apps/comic_gen/asset_image_execution.py`、`src/apps/comic_gen/models.py`、`frontend/src/lib/studioAssetImageRequest.ts`、`frontend/src/lib/useStudioAssetImageRequests.ts`、`frontend/src/components/shared/StudioImageFeeConfirmation.tsx`、`frontend/src/components/shared/StudioImageRequestResults.tsx`、`frontend/src/components/modules/StoryboardR2V.tsx`、`frontend/src/components/modules/cast/CastWorkbenchModal.tsx`、`frontend/src/components/modules/storyboard-r2v/XiangongyunBatchBar.tsx`、`frontend/src/lib/api.ts`、对应后端/前端回归及产品契约、测试矩阵、H3 API 文档。
- 新增只读 `POST /projects/{script_id}/asset_image_requests/preview` 与 `/series/{series_id}/asset_image_requests/preview`。预览解析运行时供应商、模型、张数和平台媒体估价，返回报价版本、单元单价、预计积分、可用积分、预览校验值、阻塞原因与计费来源；不创建请求、不预扣、不调用供应商。无定价或余额不足返回不可确认原因；BYOK 与非平台计费入口不显示平台报价。接纳时复核 `preview_guard`（项目/根版本、资产/镜头范围、素材版本和有效参数）与 `expected_pricing_version`，改价或改参数返回 422 要求重新预览；已确认请求按冻结报价预扣并在完成时结算，重放使用同一客户端请求标识幂等。
- 生图提交在 `useStudioAssetImageRequests` 统一先预览；平台积分报价通过共享确认弹窗展示供应商、模型、单价、张数、预计扣除、当前可用积分（未知显示未知）与报价版本，确认后携带同一请求标识、预览校验值和报价版本提交，取消或预检阻塞不提交，双击受现有提交锁保护。分镜、Cast、角色/场景/道具等工作台的持久化生图入口共用该门禁。
- H3 正式预检支持 `regenerate_frame_ids`：按已保存提示词、模型、时长、分辨率、R2V、参考图列表和 `reference_media_digests`（SHA-256）匹配完成且非导入的视频任务；新接纳任务写入参考素材摘要，缺摘要的旧结果返回 `reuse_evidence: "missing"` 与非阻塞提示而不自动复用。逐镜返回 `reusable`/`regenerate`/`will_generate`/`reuse_task_id`/`reuse_video_url` 及选中生成/复用计数，全部可复用且未标记重拍时阻塞空提交；显式重拍只提交标记镜头，新增一次任务并保留旧候选及其他镜头 `selected_video_id`。失败不覆盖原选用，切回旧候选只更新选用、未知提交只查原任务。
- 验证：隔离后端 240 项通过（`tests/test_xiangongyun_staging_admission.py`、`tests/test_xiangongyun_scheduler.py`、`tests/test_studio_gpt_reference_sheet_core.py`、`tests/test_storyboard_qwen_reference_core.py`、`tests/test_studio_core_image_admission.py`，含新增预览估价/改价/过期/重放、复用匹配、旧证据提示与单镜重拍测试）；关键前端用例 120 项通过（`StoryboardR2VQwenImageRequests.spec.tsx`、`CastWorkbenchImageRequests.spec.tsx`、`XiangongyunBatchDuration.spec.tsx`），`StoryboardR2VSubmit.spec.tsx` 56 项通过；前端完整组件界面回归 116 文件 1915 项通过（3 个项目页测试补充显式平台令牌后复跑），TypeScript 检查通过，文档结构检查通过。全部使用假供应商/合成素材；未调用真实付费生成、未扣真实积分、未开机、未部署生产。
- 已知边界：首版不对历史缺少素材摘要的结果自动复用，需要人工选择保留旧版或重拍；H3 仍为独立镜头，未新增自动剪辑或下游镜头串联视图。第一阶段剩余任务 05 项目任务视图与 06 联调灰度准备。

## 2026-12-19 Studio 项目任务视图（第一阶段 05 切片）

- 分支和基线为 `feature/skill-runtime-production` / `cf18213` 工作树。责任文件：`src/apps/comic_gen/xiangongyun_scheduler.py`、`src/apps/comic_gen/asset_image_execution.py`、`src/apps/comic_gen/api.py`、`frontend/src/lib/api.ts`、`frontend/src/components/project/ProjectTaskCenter.tsx`、`frontend/src/components/project/ProjectClient.tsx`、`frontend/messages/zh.json`、`frontend/messages/en.json`，以及对应前后端回归、产品契约、测试矩阵与 H3 API 文档。
- 新增只读 `GET /projects/{script_id}/task_center`：复用图片请求记录与 `xiangongyun_scheduler.py` 的批次状态、阶段时间戳和 `active_batches`，返回 `schema_version`、项目标识、最近生图请求摘要（含成员输出、状态、`billing_source` 与平台预扣/结算/差额）和 H3 批次摘要。缺失的阶段时间返回 `null`，前端显示「未知」；生成完成 `generation_completed`/`generation_state` 与释放确认 `release_status`/`release_settled` 分开展示，批次重开 SQLite 队列后可恢复查看，跨账号读取返回 404。
- 调度队列持久化补充结果校验、释放开始与释放确认时间；`batch_task_view` 只暴露公开字段并派生 `stage_timings`（排队、启动、推理、结果校验、释放开始、释放确认）。图片任务摘要按已提交记录只读生成，不授予执行或隐藏未知值。
- 项目页新增「项目任务」入口与模态框，展示 H3 批次两种状态、阶段时间、在途标记和生图请求计费差额；支持刷新、重新打开恢复、错误重试和活动期间轮询。未知时间、未知金额显示「未知」，不写为零。
- 验证：隔离后端 7 套 373 项通过（`tests/test_studio_phase1_integration.py`、`tests/test_xiangongyun_staging_admission.py`、`tests/test_xiangongyun_scheduler.py`、`tests/test_xiangongyun_comfyui.py`、`tests/test_studio_gpt_reference_sheet_core.py`、`tests/test_studio_core_image_admission.py`、`tests/test_studio_core_image_api.py`，含新增任务视图恢复/双状态/跨账号与生图计费摘要回归，以及既有单实例串行、五假实例并行、重叠镜头拒绝与跨账号隔离用例）；前端 19 文件 253 项通过（含 `ProjectTaskCenter.spec.tsx` 3 项及项目页、H3 批次、生图费用确认相邻回归），TypeScript 检查通过。全部使用假供应商/临时数据；未调用真实供应商、未扣真实积分、未开机、未部署生产。

## 2026-12-19 第一阶段合成媒体联调与灰度准备（第一阶段 06 切片）

- 新增 `tests/test_studio_phase1_integration.py`，使用 FFmpeg 合成两段 1344×768、2 fps、实际视频流 5.0 秒的 MP4（黑/红画面字节不同）、假 GPT HTTP 运输层、假仙宫云生命周期、假 ComfyUI 与真实 Studio 路由/队列/pipeline；禁用外部 socket 连接，不执行真实扣费、GPU 开机或部署。
- 联调证据：生图预检不扣费、不调用供应商；确认后生成 2 张，供应商替身 HTTP 调用 6 次（2 次 POST），平台积分 100→40，预扣 2、结算 2、结算差额 0；人为保留 `reserved` 记录后重放触发结算对账，不产生额外供应商调用或积分流水。修复重放对账后旧记录快照导致 `studio_image_request_identity_changed` 的问题，改为结算后重新读取已提交回执再校验。
- H3 三镜批次经预检、接纳、逐镜调度、结果校验与写回后，替身记录 4 次 ComfyUI `/prompt` 提交（首批 3 镜、重拍 1 镜）、2 次开机、2 次释放；任务中心在生成完成但释放尚为 `release_requested` 时分别展示两种状态，队列重开后保留阶段时间，供应商读回 `shutdown` 后批次为 `done/released`、`release_settled=true`。停接期间新批次返回 409 且含「停接」，原批次仍完成释放读回；重新开启后新幂等键可接纳。
- 重拍仅第二镜：预检返回生成 1、复用 2，新增 1 个视频任务及 1 次 ComfyUI 提交，第一、三镜与旧项目第四镜 `selected_video_id` 不变；第四镜旧结果缺少素材摘要返回 `reuse_evidence="missing"` 并提示人工选择。选用重拍候选后切回旧候选不触发生成（ComfyUI 提交保持 4 次、视频任务保持 5 个），恢复旧 `video_url`。两段生成 MP4 经真实探测均为 1344×768、5.0 秒；选用版本最终为第一/三镜首批结果、第二镜旧候选、第四镜旧项目候选。
- 灰度与回滚准备（仅文档和离线证据，未执行部署）：入口保持独立开关，停接新单通过关闭对应 H3 入口开关（固定入口 `FORMAL_48G_ENABLED=0`、个人入口 `FORMAL_48G_PERSONAL_ENABLED=0`）或停用媒体单价版本来阻止新确认，保留原回执查询、结算和 GPU 释放；不删除 `.h3-scheduler.sqlite3`、项目数据或排队回执。回滚时先关闭新接纳并按请求标识对数，保留在途记录直到原批次确认释放；不回退数据库抹掉在途任务。灰度顺序为先只读对照计划与实际请求，再对试用账号开启确认和重拍，先单实例后实例池，记录等待/推理耗时、重复提交、错扣数与重拍镜头数；出现越权、重复付费、未确认提交、旧结果丢失或未知任务重发时立即停止新接纳。真实扣费、生产部署、真机复验仍需单独授权。

## 2026-12-19 第一阶段 05/06 生产部署

- 部署提交：`3cd326f`（`feature/skill-runtime-production` 合并 `fix/yingban-cf18213-acceptance`，包含 `c22ccc1` 的任务视图与合成媒体联调，以及生产热修复 `390dc12` 的分镜参考图上限 3 约束）；合并后回归 10 套 414 项通过。部署前对比生产源码，仅替换 `src/apps/comic_gen/{api,asset_image_execution,models,xiangongyun_scheduler}.py` 四个文件，四个候选文件 SHA-256 与 `3cd326f` 一致；`pipeline.py`、`project_package.py` 与生产热修复版本一致，未覆盖生产保留的 `src/apps/atelier/models.py`、`src/config.py`、`src/models/bound_image_http.py`、`src/utils/json_transactions.py`、`src/utils/media_probe.py` 及 `xiangongyun_scheduler.py.bak.20261209222412`。
- 备份/发布目录 `/www/server/yingban-task-center-release-20261219183421`：包含四个原后端文件 `backend-before`、`platform.db` 与 `.h3-scheduler.sqlite3` 在线 SQLite 备份、`static-before` 全量静态备份和候选包。后端文件使用临时文件保留原属主/权限后原子替换；前端在 `3cd326f` 独立工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`（93 个静态文件），解包后以 rsync 同步至 `/www/wwwroot/yingban.renban.net`。
- 重启与读回：`lumenx.service` MainPID `825329`→`850851`，ActiveState `active`、SubState `running`、`ExecMainStatus=0`；本机 `127.0.0.1:17177/health` 与公网 `https://yingban.dajilin.net/health` 均返回 `{"ok":true,"service":"lumenx-core","protocol_version":1,"studio_projects":25}`。OpenAPI 包含 `GET /projects/{script_id}/task_center`；公网 `https://yingban.dajilin.net/static/index.html` 返回 200（11613 字节），含任务视图标记的构建 chunk `/_next/static/chunks/8027.586a9876941657ee.js` 经 `/static/` 返回 200（807746 字节）。
- 数据与日志：H3 队列表部署前后均为 12 行（completed 10、failed 2），无在途批次，队列和业务库未被部署改写；服务重启后 journal 无 traceback/exception/error。验证仅做只读健康、OpenAPI、静态资源和哈希检查，未登录生产工作区写入，未调用真实供应商、未开机、未发起付费生成或扣费。
- 回滚方式：将 `backend-before` 四个后端文件恢复原位、将 `static-before` 同步回站点根目录并重启 `lumenx.service`，保留现有数据与队列文件；本次未触发回滚。

## 2026-12-19 线上只读验收与配置缺口复核

- 验收方式：仅执行公网匿名 GET、服务器回环 GET、生产配置键存在性与生效值检查、SQLite 只读查询；未登录或读取用户项目、未写入数据库、未调用供应商、未开机、未发起付费生成或扣费。
- 静态与合同：公网 `https://yingban.dajilin.net/static/index.html` 返回 200，页面引用的 16 个 JS/CSS/favicon 资源全部返回 200，含任务中心标记的 chunk `/_next/static/chunks/8027.586a9876941657ee.js` 可经 `/static/` 读取（200）。公网与本机健康检查正常；OpenAPI 共 329 条路径，`GET /projects/{script_id}/task_center` 存在，`UpdateFrameRequest.reference_image_urls` 仍为 `maxItems: 3` 且允许 `null`，生产热修复未回退。未登录访问不存在的项目任务中心返回 404，未返回项目数据。
- 验收边界：本次没有可用登录会话，未在浏览器内实际登录并打开真实项目的「项目任务」弹窗，也未用两个真实账号复测跨账号隔离；该部分仍以隔离回归证据为准，需由授权账号在浏览器做一次只读冒烟。
- 支付宝充值缺口：服务进程环境中 `LUMENX_ALIPAY_APP_ID`、`LUMENX_ALIPAY_PRIVATE_KEY`、`LUMENX_ALIPAY_PUBLIC_KEY`、`LUMENX_ALIPAY_NOTIFY_URL` 均未配置，可选 `LUMENX_ALIPAY_RETURN_URL` 与 `LUMENX_ALIPAY_GATEWAY` 亦未配置；`alipay_enabled` 为假，充值创建接口仍按设计返回 503。未打印或读取任何密钥内容。
- 平台媒体计费缺口：`LUMENX_PLATFORM_ENABLED` 为真；`LUMENX_PLATFORM_MEDIA_BILLING_PROVIDERS` 未显式设置，按默认仅 `mulerouter` 走平台积分，`dashscope` 未启用平台扣费。生产 `platform.db` 当前生效媒体单价为 `dashscope/*/image=4`、`dashscope/*/audio=2`、`kling/*/video=20`；无 `mulerouter` 的 `gpt-image-2` 图片单价。
- GPT Image 2 平台通道缺口：生产 `data/config.json` 中 `MULEROUTER_API_KEY` 与 `MULERUN_TOKEN` 均为空，`MULEROUTER_SITE`/`MULEROUTER_BASE_URL` 使用默认 `mulerouter`/官方地址；`mulerun` CLI 可执行文件在服务 PATH 中存在，但未验证登录态或真实供应商调用。即使补齐媒体单价，平台 GPT Image 2 仍需补齐平台供应商凭证/通道后才能真实执行。
- H3 配置现状：`XIANGONGYUN_H3_COMFYUI_FORMAL_48G_ENABLED=1`、`PERSONAL_ENABLED=1`，已配置固定 `PROJECT`、`ACTOR` 和单个 `INSTANCE`，`PILOT_ENABLED=0`；未配置 `INSTANCES` 实例池、`MAX_CONCURRENCY`、`WARM_IDLE_SEC`，因此当前为单实例、并发上限 1、保温默认 600 秒；如需 5 路并发仍需运营准备并配置 5 个实例池。`XIANGONGYUN_H3_BATCH_PROTOCOL` 与 `XIANGONGYUN_H3_ENDPOINT` 未在运行时配置中显式设置。
- 结论：05/06 部署后的静态资源、健康检查、任务中心路由合同和分镜参考图热修复均通过只读验收；上线商业闭环剩余配置集中在支付宝商户参数、GPT Image 2 平台凭证/通道及 `mulerouter` 图片积分单价，H3 当前保持单实例可用。真实付费灰度仍需单独授权。

## 2026-12-20 历史视频任务素材摘要缺口只读盘点

- 方式：只读加载生产 `data/output/projects.json` 与 `series.json` 聚合计数字段，不输出项目 ID、标题、提示词、素材地址或用户内容，不写入任何文件、数据库或队列。
- 盘点结果：共 25 个项目，其中 16 个项目含视频任务；`video_tasks` 共 75 条（`failed` 58、`completed` 16、`needs_confirmation` 1）。75 条均无 `reference_media_digests`，其中 16 条已完成任务全部缺少摘要；分镜当前选中 `selected_video_id` 共 11 处，对应任务全部缺少摘要；`final_take_id` 为 0；无导入视频任务；按模型粗分含 `h3`/`seedance`/`xiangongyun` 的任务 41 条、其他 34 条。1 个系列项目无独立视频任务。
- 结论：全部存量已完成/已选用视频都属于“缺少素材版本证据”的旧结果，按当前预检规则不会自动复用；用户在旧项目中选择这些镜头提交正式 H3 批次时会出现 `reuse_evidence="missing"` 提示，保留旧版本需取消选择该镜头，重拍则保持选中并按新请求生成。未尝试用当前参考图回填摘要，避免参考图变更后把旧结果误标为可复用；历史数据保持原样。

## 2026-12-20 镜头连续性与审片首版（媒体规格检查）

- 分支和基线为 `feature/skill-runtime-production` / `a526e08` 工作树。责任文件：`src/apps/comic_gen/models.py`、`continuity.py`、`pipeline.py`、`api.py`、`project_package.py`、`frontend/src/lib/api.ts`、`frontend/src/components/modules/storyboard-r2v/ShotContinuityPanel.tsx`、`StoryboardR2V.tsx`、`frontend/messages/{zh,en}.json`、对应后端/前端回归、测试矩阵。
- 剧本模型新增 `continuity_links`，保存相邻镜头对的结束动作、下一镜开场动作、共同特征（去重、限长）、是否继承结束动作、共同场景标识和绑定的人物/产品/场景素材版本。素材版本为当前选中参考素材稳定快照的 SHA-256 前 16 位；链接身份与镜头对唯一，不能自连或指向不存在的镜头。新增 `GET /projects/{script_id}/continuity`、`GET /projects/{script_id}/continuity/review`、`POST /projects/{script_id}/continuity/links` 与 `DELETE /projects/{script_id}/continuity/links/{from_frame_id}/{to_frame_id}`；写操作校验项目访问、根版本与相邻镜头，陈旧版本返回冲突，跨场景继承返回 422。
- 同场景衔接可由上一镜结束动作默认下一镜开场并启用继承；换场可解除继承并保留记录。素材缺失、素材版本变化、绑定集合增删、场景变化、镜头不再相邻或继承失效均进入只读审片问题列表，不自动删除链接。重排保留链接并在审片与分镜操作后提示复核失效衔接；删除镜头清理相关链接并保留视频任务。工程包导出/导入重映射链接、镜头与素材标识，未打包的素材绑定被丢弃并校验链接引用。
- 审片首版只做媒体规格检查：对当前选用视频核对任务归属、状态、本地文件存在性与 FFmpeg 探测时长/分辨率，缺失、远程未核对、探测失败或不匹配逐项列出；接口返回 `auto_retake: false`，不创建任务、不改写选用、不触发付费重拍。分镜页新增“镜头衔接”模态框展示失效提示、相邻镜头链接表单、共同特征、素材绑定与媒体检查结果。H3 正式入口未改动，仍只传一张已保存参考图。
- 验证：隔离后端相关回归 200 项通过（含新增 `tests/test_shot_continuity.py` 9 项，覆盖同场继承、跨场解除、场景/素材变化审片、重排失效与恢复、合成 MP4 规格核对、探测不匹配/缺失、API 鉴权与版本冲突、删除清理、工程包重映射，以及第一阶段联调 1 项）；前端 `ShotContinuityPanel.spec.tsx`、`StoryboardContinuityEntry.spec.tsx` 5 项通过，TypeScript 检查通过。测试使用合成视频与假数据；未调用真实供应商、未扣费、未部署生产。
- 已知边界：带证据帧的视觉审片按计划留待后续单独试验，当前不做画面语义判定，也不自动重拍或改写提示词；历史项目没有衔接记录时需人工新建。

## 2026-12-20 镜头连续性首版生产部署

- 部署提交：`24953e7`（`feature/skill-runtime-production`）。发布目录 `/www/server/yingban-continuity-release-20261220T074255Z`，包含 `backend-before/` 四个原后端文件、在线备份的 `platform.db`（970,752 字节）与 `.h3-scheduler.sqlite3`、`static-before/` 全量静态备份（349 个文件）及候选包。未执行数据库迁移，未改动项目数据与队列。
- 后端仅替换 `src/apps/comic_gen/{api,models,pipeline,project_package}.py` 并新增 `continuity.py`，五个文件使用临时文件保留原属主/权限后原子替换，部署后线上 SHA-256 与 `24953e7` 候选一致。前端在 `24953e7` 独立工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件，入口资源校验 49 项通过，打包归档无 AppleDouble/DS_Store 文件，解包后以 rsync 同步至 `/www/wwwroot/yingban.renban.net`。
- 重启与读回：`lumenx.service` MainPID `850851`→`870281`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`，重启后日志无 traceback/exception/error。本机与公网 `/health` 正常（`studio_projects=25`）；OpenAPI 共 333 条路径，四个连续性路由（视图、审片、保存链接、删除链接）均已注册；公网 `/static/index.html` 返回 200（11,613 字节），含镜头衔接入口的 chunk `/_next/static/chunks/5668.b60f47e74a960080.js` 经 `/static/` 返回 200（828,360 字节），两者 SHA-256 与本地候选一致；未登录访问不存在项目的连续性审片返回 404。部署前后 H3 批次均为 `completed=10`、`failed=2`，无在途批次。
- 验证仅做只读健康、OpenAPI、静态哈希与队列计数检查；未登录生产工作区写入，未调用真实供应商、未开机、未发起付费生成或扣费。
- 回滚方式：恢复 `backend-before/` 四个后端文件、移除新增的 `continuity.py`、将 `static-before/` 同步回站点根目录并重启 `lumenx.service`，保留现有数据与队列文件；本次未触发回滚。

## 2026-12-20 证据帧视觉审片试验（只读抽帧）

- 分支和基线为 `feature/skill-runtime-production` / `8072243` 工作树。责任文件：`src/apps/comic_gen/continuity.py`、`api.py`、`frontend/src/lib/api.ts`、`frontend/src/components/modules/storyboard-r2v/ShotContinuityPanel.tsx`、`frontend/messages/{zh,en}.json`、`tests/test_shot_continuity.py` 与前端组件回归。
- 新增只读 `GET /projects/{script_id}/continuity/evidence`。对当前选用且已完成的本地视频任务按首帧、中段、末帧（时长不足去重）用 FFmpeg 临时抽取最多 3 张宽 320 JPEG 证据帧，响应内联 `data_url`、时间点、帧 SHA-256、来源任务与视频路径；临时文件在请求结束前清理，不写入项目存储、不修改任务或选用。视觉模型固定返回 `not_configured`、`auto_retake: false`、`paid_calls: false`，当前只供人工核对。
- 缺失任务/文件、无效视频、本地路径越界、远程 URL 与抽取工具不可用均逐镜降级并列出问题，不下载远程视频、不创建任务、不触发付费重拍。前端“镜头衔接”面板新增“证据帧审片（试验）”区域，按镜头展示证据帧、时间点、帧校验、来源视频与降级原因，并明确显示视觉模型未接入及无自动重拍。
- 验证：`tests/test_shot_continuity.py` 12 项通过（新增合成视频抽帧与帧哈希校验、远程/缺失/损坏/抽取器不可用降级且无网络重拍、跨账号与匿名访问 404 用例）；前端 `ShotContinuityPanel.spec.tsx`、`StoryboardContinuityEntry.spec.tsx` 6 项通过，TypeScript 检查通过。未调用真实视觉模型、供应商或付费接口，未部署生产。
- 已知边界：尚未接入视觉模型或评估画面语义；证据帧只覆盖本地已选视频，远程视频明确不抽取。是否接入视觉模型、人工审片记录持久化与真实样本质量评估留待下一轮决策。

## 2026-12-20 证据帧审片试验生产部署

- 部署提交：`7aff640`（`feature/skill-runtime-production`）。发布目录 `/www/server/yingban-evidence-release-20261220T080435Z`，包含 `backend-before/` 原 `api.py` 与 `continuity.py`、在线备份的 `platform.db`（970,752 字节）与 `.h3-scheduler.sqlite3`、`static-before/` 全量静态备份及候选包。未执行数据库迁移，未改写项目数据与队列。
- 后端仅原子替换 `src/apps/comic_gen/api.py` 与 `continuity.py`，部署后线上 SHA-256 与 `7aff640` 候选一致。前端在 `7aff640` 独立工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件，入口资源校验 49 项通过，归档无 AppleDouble/DS_Store，解包后以 rsync 同步至 `/www/wwwroot/yingban.renban.net`。
- 重启与读回：`lumenx.service` MainPID `870281`→`870669`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`，重启后日志无 traceback/exception/error。本机与公网 `/health` 正常（`studio_projects=26`）；OpenAPI 共 334 条路径，新增 `GET /projects/{script_id}/continuity/evidence` 已注册；公网 `/static/index.html` 返回 200，含证据帧审片标记的 chunk `/_next/static/chunks/5668.3a96c40c9a5844d8.js` 经 `/static/` 返回 200（833,305 字节），两者 SHA-256 与本地候选一致；未登录访问不存在项目的证据帧接口返回 404。部署前后 H3 批次均为 `completed=10`、`failed=2`，无在途批次。
- 验证仅做只读健康、OpenAPI、静态哈希与队列计数检查；未登录生产工作区写入，未调用真实视觉模型、供应商、GPU 或付费接口。
- 回滚方式：恢复 `backend-before/` 两个后端文件、将 `static-before/` 同步回站点根目录并重启 `lumenx.service`，保留现有数据与队列文件；本次未触发回滚。

## 2026-12-20 剧本改写按任务选择模型

- 分支和基线为 `feature/skill-runtime-production` / `7aff640` 工作树。责任文件：`frontend/src/components/modules/ScriptRewriteModal.tsx`、`frontend/src/components/modules/__tests__/ScriptRewriteModal.spec.tsx`、`frontend/messages/{zh,en}.json`、`src/apps/comic_gen/api.py`、`tests/test_script_rewrite_api.py`。
- 剧本智能改写弹窗新增“本次任务模型”下拉框，默认“系统默认（自动选择）”，可按本次调用选择 `qwen3.7-plus`、`qwen3.6-plus`、`qwen3.6-flash` 或 `kimi-k2.6`，仅随当前请求的 `model` 字段提交，不写入项目或全局配置；结果区展示后端返回的实际选用模型。后端对模型名去空白并限制长度 128，空白模型回退到 `LLMAdapter` 默认模型。
- 验证：隔离后端 `tests/test_script_rewrite_api.py` 6 项与 `tests/test_llm_environment.py` 11 项通过；前端 `ScriptRewriteModal.spec.tsx` 5 项通过，TypeScript 检查通过。未部署生产，未调用真实 LLM 或付费接口。
- 已知边界：模型选择只改变调用模型名，不补齐缺失的 LLM API Key；当前线上出现“LLM 服务未配置或 API Key 缺失”时，仍需配置平台 LLM 凭证或启用匹配的个人 BYOK 凭证。`kimi-k2.6` 等非 DashScope 官方模型是否可用取决于实际配置的兼容端点。

## 2026-12-20 剧本改写按任务选择模型生产部署

- 部署提交：`b100530`（`feature/skill-runtime-production`）。发布目录 `/www/server/yingban-rewrite-model-release-20261220T083716Z`，包含 `backend-before/api.py`、`candidate/`、`static-before/` 全量静态备份，以及只读备份的 `platform.db` 与 `.h3-scheduler.sqlite3`。未执行数据库迁移，未改写项目数据与队列。
- 后端仅原子替换 `src/apps/comic_gen/api.py`（保留 `root:root 600`），线上 SHA-256 `beffe79a…` 与候选一致。前端在当前 `b100530` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件，校验无 AppleDouble/DS_Store 后以 rsync 同步至 `/www/wwwroot/yingban.renban.net`，并清理 Web 目录遗留的 AppleDouble 文件；站点文件数为 93。关键静态文件 `index.html` 与含模型选择标记的 chunk `/_next/static/chunks/5575.4d0adf3c4868f1d9.js`（835,263 字节）本地与线上 SHA-256 一致，经 `/static/` 访问均返回 200。
- 重启与读回：`lumenx.service` MainPID `870669`→`871267`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`，重启后 5 分钟日志匹配 traceback/exception/error 的行数为 0。本机 `/health` 正常（`studio_projects=26`）；OpenAPI 共 334 条路径，两条改写路由均存在，`RewriteScriptRequest.model` 为 `maxLength=128` 可空字符串；对不存在项目提交带 `model` 的改写请求返回 404，129 字符模型名返回 422。部署前后 H3 批次均为 `completed=10`、`failed=2`。
- 验证仅做健康、OpenAPI、静态哈希、只读队列计数与无副作用错误请求探测；未登录生产工作区写入，未调用真实 LLM、供应商、GPU 或付费接口。
- 回滚方式：恢复 `backend-before/api.py`、将 `static-before/` 同步回 `/www/wwwroot/yingban.renban.net` 并重启 `lumenx.service`，保留现有数据与队列文件；本次未触发回滚。

## 2026-12-20 剧本改写支持 MiniMax 文本模型

- 分支和基线为 `feature/skill-runtime-production` / `f433dd7` 工作树。责任文件：`src/apps/comic_gen/llm_adapter.py`、`api.py`、`src/apps/platform/migrations/031_minimax_llm_pricing.sql`、`frontend/src/components/modules/ScriptRewriteModal.tsx`、平台/设置页 MiniMax 文案、`frontend/messages/{zh,en}.json`、对应后端/前端回归与测试矩阵。
- 根因：此前剧本改写下拉框只硬编码 DashScope 选项，`LLMAdapter` 也只构造 DashScope/OpenAI 客户端；`MINIMAX_API_KEY` 仅被 MiniMax 生图适配器使用，因此即使平台上已配置 MiniMax Key 也无法在改写任务选择 MiniMax 模型。
- 后端：`LLMAdapter` 按 `MiniMax-*` / `minimax/*` 模型标识路由到 MiniMax OpenAI 兼容接口，规范化模型 ID；平台积分模式或 BYOK 模式分别使用 `MINIMAX_API_KEY` 或匹配的 `minimax` 个人凭证，不从 BYOK 回退到平台 Key。默认端点按 Key 类型选择（`sk-cp-` 走 `api.minimaxi.com` / `api.minimax.io`，普通 Key 走 `api.minimaxi.chat` / `api.minimaxi.com` / `api.minimax.io`），可在鉴权/端点不可用时回退下一候选；请求不附带 DashScope 专属 `enable_thinking`，计费与用量记录统一标记 `provider=minimax`。剧本改写接口在请求 MiniMax 模型时检查 MiniMax 凭证，并把规范化后的请求模型传给适配器。
- 定价：新增迁移 `031_minimax_llm_pricing.sql`，为 `MiniMax-M4`、`MiniMax-M4-Highspeed`、`MiniMax-M3.1-Flash`、`MiniMax-M3` 写入默认定价版本 `2026-12-20.1`（输入 1 积分/1k；输出 M4/M4-Highspeed/M3 为 4、M3.1-Flash 为 3）。这是上线前需执行的生产迁移，未执行部署或迁移。
- 前端：剧本改写“本次任务模型”新增四个 MiniMax 文本模型选项，选择后按原 `model` 字段提交；提示文案说明 DashScope 与 MiniMax 各自凭证来源。平台 API Key 卡片、设置页与 BYOK 文案同步说明同一 MiniMax Key/凭证可同时用于文本模型与生图模型。
- 验证：隔离后端新增 `tests/test_llm_minimax.py` 6 项（路由/请求结构/计费 provider、订阅 Key 端点回退、自定义端点与模型规范化、BYOK 凭证隔离、缺失匹配凭证拒绝、错误脱敏），与 `test_llm_environment.py`、`test_llm_bounded_result.py`、`test_script_rewrite_api.py`、`test_api_key_verification.py`、`test_platform_db.py`、`test_platform_service.py`、`test_platform_admin_api.py` 共 105 项通过；前端 `ScriptRewriteModal.spec.tsx` 6 项、`AdminComputeTabs.spec.tsx` 5 项、`minimax-key-settings.test.tsx` 2 项通过，TypeScript 检查通过。测试使用 LLM 替身与假客户端，未调用真实 MiniMax/DashScope 接口，未产生真实扣费。
- 已知边界：仅有全局 `MINIMAX_API_KEY` 时平台积分模式仍需执行迁移 031 以具备 MiniMax 定价；BYOK 模式需在个人凭证中选择 MiniMax 凭证。生产配置中虽已存在 MiniMax Key，但本次未部署、未执行迁移，线上尚需发布后生效；真实模型响应质量与生产密钥调用需另行授权验证。

## 2026-12-20 MiniMax 剧本改写生产部署

- 部署提交：`fd5ed8d`（`feature/skill-runtime-production`，`feat: 剧本改写支持 MiniMax 文本模型`）。发布目录 `/www/server/yingban-minimax-release-20261220T090033Z`，包含 `backend-before/` 原 `api.py`（393K、`root:root 600`）与 `llm_adapter.py`（20K、`501:games 644`）、`candidate/`、`static-before.tar.gz` 全量静态备份、在线 SQLite 备份 `platform.db.before`（948K）与 `h3-scheduler.sqlite3.before`（28K），以及迁移副本预演结果。未改写项目数据与队列。
- 迁移：先将 `031_minimax_llm_pricing.sql` 与线上既有迁移复制到发布目录并在 `platform.db.before` 副本上预演，成功仅应用 `031_minimax_llm_pricing.sql` 并写入四条 MiniMax 定价；随后备份生产库并正式应用，生产 `schema_migrations` 最新为 `031_minimax_llm_pricing.sql`，`credit_pricing` 存在 `minimax` 的 `MiniMax-M3`/`MiniMax-M3.1-Flash`/`MiniMax-M4`/`MiniMax-M4-Highspeed` 四条启用定价。
- 后端：仅原子替换 `src/apps/comic_gen/api.py`、`src/apps/comic_gen/llm_adapter.py` 并新增迁移文件，保留原属主/权限；部署后三文件 SHA-256 分别为 `0292c469…`、`0a0b5cb3…`、`b0e02455…`，与 `fd5ed8d` 候选一致。
- 前端：在 `fd5ed8d` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件；解包后以 rsync 同步至 `/www/wwwroot/yingban.renban.net` 并清理 AppleDouble，站点文件数为 93。`index.html`（11,613 字节）SHA-256 `c5ed946e…`，含 MiniMax 选项的 chunk `/_next/static/chunks/5575.3344894b1f65bf09.js`（835,565 字节）SHA-256 `3f26b7c4…`，本地与线上一致。
- 重启与读回：`lumenx.service` MainPID `871267`→`871807`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；重启后 5 分钟 journal 无 traceback/exception/error。本机与公网 `/health` 正常（`studio_projects=26`）；OpenAPI 共 334 条路径，两条改写路由存在，`RewriteScriptRequest.model` 保持 `maxLength=128` 可空；公网 `/static/index.html` 与目标 chunk 均返回 200。H3 `batches` 表部署前后均为 12 行；生产配置仅核对键存在性（`MINIMAX_API_KEY`/`DASHSCOPE_API_KEY` 已配置、`MINIMAX_BASE_URL` 未设置），未输出密钥内容。
- 验证仅做健康、OpenAPI、静态哈希/HTTP 200、SQLite 只读查询与日志检查；未登录生产工作区写入，未调用真实 MiniMax/DashScope 接口、GPU 或付费生成，未产生真实扣费。
- 回滚方式：恢复 `backend-before/api.py` 与 `llm_adapter.py`，将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net` 并重启 `lumenx.service`；迁移 031 为附加定价行，旧代码可忽略，如需完全回到部署前状态可使用 `platform.db.before`，但应先确认部署后无新增业务写入。本次未触发回滚。

## 2026-12-20 MiniMax 平台托管 DeepSeek-Flash 支持

- 分支和基线为 `feature/skill-runtime-production` / `aaa8508` 工作树。责任文件：`src/apps/comic_gen/llm_adapter.py`、`src/apps/platform/migrations/032_deepseek_flash_minimax_pricing.sql`、`frontend/src/components/modules/ScriptRewriteModal.tsx`、平台/设置页 MiniMax 文案、`frontend/messages/{zh,en}.json`、`tests/test_llm_minimax.py`、`tests/test_script_rewrite_api.py`、`tests/test_platform_*.py` 与前端回归。
- 背景：MiniMax 开放平台除官方 MiniMax-M4 / M4-Highspeed / M3.1-Flash / M3 外，还托管第三方文本模型 `DeepSeek-Flash`（对应 DeepSeek V4.1 Flash 1214，1M 上下文）。此前路由仅识别 `MiniMax-*` 模型，无法在剧本改写下拉框选择该模型。
- 实现：`LLMAdapter` 将 `DeepSeek-Flash` 及别名 `deepseek-flash` / `deepseek-v4.1-flash-1214` 归入 MiniMax 托管模型路由，规范化模型 ID 为 `DeepSeek-Flash`；继续使用 `MINIMAX_API_KEY` 或匹配的 MiniMax BYOK 凭证，请求不附带 DashScope `enable_thinking`，计费与用量记录 `provider=minimax`。DeepSeek-Flash 优先尝试官方 OpenAI 兼容端点 `api.minimaxi.com` / `api.minimax.io`，再回退 `api.minimaxi.chat`。剧本改写下拉框新增 `DeepSeek-Flash · DeepSeek V4.1 Flash 1214（1M 上下文 · MiniMax）`，平台/设置文案与提示同步补充该模型。
- 定价：新增迁移 `032_deepseek_flash_minimax_pricing.sql`，为 `minimax/DeepSeek-Flash` 写入默认定价版本 `2026-12-20.2`（输入 1 积分/1k、输出 3 积分/1k）。迁移尚未部署到生产。
- 验证：后端相关隔离回归 107 项通过（新增 DeepSeek-Flash 路由/端点/规范化、改写接口凭证校验、迁移 032 与积分估算用例）；前端 `ScriptRewriteModal.spec.tsx` 7 项与 `minimax-key-settings.test.tsx` 2 项通过，TypeScript 检查通过。测试使用 LLM 替身，不调用真实 MiniMax 接口、不产生扣费。本次未提交、未部署生产。

## 2026-12-20 DeepSeek-Flash 生产部署

- 部署提交：`5045cd4`（`feature/skill-runtime-production`，`feat: 支持 MiniMax 托管 DeepSeek-Flash`）。发布目录 `/www/server/yingban-deepseek-release-20261220T092114Z`，包含 `backend-before/llm_adapter.py`、`candidate/`、`static-before.tar.gz`、在线 SQLite 备份 `platform.db.before`（956K）与 `h3-scheduler.sqlite3.before`（28K），以及迁移预演副本。
- 迁移：先在发布目录以 `platform.db.before` 副本预演 `032_deepseek_flash_minimax_pricing.sql`，成功写入 `minimax/DeepSeek-Flash`（输入 1、输出 3 积分/1k）；随后备份生产库并正式应用，线上 `schema_migrations` 最新为 `032_deepseek_flash_minimax_pricing.sql`。
- 后端：仅原子替换 `src/apps/comic_gen/llm_adapter.py` 并新增迁移文件，保留原属主/权限；线上 SHA-256 分别为 `545cff88…` 与 `77013809…`，与 `5045cd4` 候选一致。`api.py` 未改动，继续保持 `0292c469…`。
- 前端：在 `5045cd4` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件并以 rsync 同步至 `/www/wwwroot/yingban.renban.net`；`index.html`（11,613 字节）SHA-256 `cedbc687…`，含 `DeepSeek-Flash` 标记的 chunk `/_next/static/chunks/5575.9d2e932283f764df.js`（835,671 字节）SHA-256 `a01e3465…`，均经公网 `/static/` 返回 200。
- 重启与读回：`lumenx.service` MainPID `871807`→`872175`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 正常（`studio_projects=26`），OpenAPI 334 条路径与两条改写路由正常，重启后 journal 无 traceback/exception/error；H3 `batches` 保持 12 行。
- 验证仅做健康、OpenAPI、静态哈希/200、SQLite 只读查询与日志检查；未登录写入，未调用真实 MiniMax 接口、GPU 或付费生成，未产生真实扣费。
- 回滚方式：恢复 `backend-before/llm_adapter.py`、将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net` 并重启 `lumenx.service`；迁移 032 为附加定价行，旧代码可忽略，如需完全还原可使用 `platform.db.before` 并先确认无新增业务写入。本次未触发回滚。

## 2026-12-20 MiniMax 文本与图像模型接入平台积分计费

- 分支和基线为 `feature/skill-runtime-production` / `d63c5ef` 工作树。责任文件：`src/apps/platform/config.py`、`src/apps/comic_gen/api.py`、`src/models/minimax_image.py`、`src/apps/platform/migrations/033_minimax_image_pricing.sql`、`tests/test_platform_minimax_billing.py`、`tests/test_platform_service.py`、`tests/test_platform_admin_api.py`、`tests/test_platform_db.py` 与测试矩阵。
- 背景：MiniMax 文本模型此前已通过 `LLMAdapter` 与迁移 031/032 接入平台积分，但图像模型（`H3-Image`、`H3-Image-Highspeed`、`image-01`）未进入平台媒体扣费白名单且无媒体定价行；Studio 旧生图/分镜入口直接调用 `MinimaxImageModel.generate`，没有预扣钩子。
- 实现：`PlatformConfig.media_billing_providers` 默认加入 `minimax`，`LUMENX_PLATFORM_MEDIA_BILLING_PROVIDERS` 允许 `dashscope,mulerouter,minimax`（默认 `mulerouter,minimax`），`api.py` 上下文回退同步更新。`MinimaxImageModel.generate` 在平台积分模式且 `minimax` 在白名单时，于请求前通过 `current_compute_billing()` 的 `media_reserve` 按张预扣，成功调用 `media_settle` 按实际 1 张结算，任意异常 `media_release` 释放；积分不足或缺少定价直接抛出，不调用供应商、不落盘。文本模型继续走 `LLMAdapter` 的预扣/结算/释放与 `provider=minimax` 用量标记。
- 定价：新增迁移 `033_minimax_image_pricing.sql`，写入默认定价版本 `2026-12-20.3`：`MiniMax-H3-Image` 30 积分/张、`MiniMax-H3-Image-Highspeed` 15 积分/张、`image-01` 4 积分/张；管理员可通过媒体定价接口发布新版本。迁移尚未部署到生产。
- 验证：隔离后端回归 107 项通过（新增 MiniMax 图像三模型预扣/结算、失败释放、积分不足阻断、白名单关闭跳过，以及 MiniMax 文本预扣/结算用例；既有 MiniMax 图像/文本、平台服务/迁移/管理 API 与 Studio 核心图像接纳回归通过）。测试使用假 HTTP 客户端与临时 SQLite，不调用真实 MiniMax 接口、不产生扣费。本次未部署生产。
- 部署边界：生产需应用迁移 033；若生产显式设置 `LUMENX_PLATFORM_MEDIA_BILLING_PROVIDERS` 且只包含 `mulerouter`/`dashscope`，需加入 `minimax` 才会启用图像积分扣费。

## 2026-12-20 MiniMax 文本与图像积分计费生产部署

- 部署提交：`8424cb4`（`feature/skill-runtime-production`，`feat: 接入 MiniMax 文本与图像平台积分计费`）。发布目录 `/www/server/yingban-minimax-media-release-20261220T093719Z`，包含 `backend-before/` 原 `api.py`、`config.py`、`minimax_image.py`，`candidate/` 候选包，在线 SQLite 备份 `platform.db.before`（956K）与 `h3-scheduler.sqlite3.before`（28K），以及迁移预演副本。未改写项目数据与 H3 队列。
- 迁移：先在发布目录以 `platform.db.before` 副本预演 `033_minimax_image_pricing.sql`，成功写入三条 MiniMax 媒体定价；随后备份生产库并正式应用，线上 `schema_migrations` 最新为 `033_minimax_image_pricing.sql`，`media_pricing` 存在启用定价 `MiniMax-H3-Image=30`、`MiniMax-H3-Image-Highspeed=15`、`image-01=4`（版本 `2026-12-20.3`），既有 MiniMax 文本定价 5 条保持不变。
- 后端：核对生产三文件基线哈希与 `8424cb4` 父提交一致后，原子替换 `src/apps/comic_gen/api.py`、`src/apps/platform/config.py`、`src/models/minimax_image.py` 并新增迁移文件，保留原属主/权限；部署后四文件 SHA-256 分别为 `dd7cef17…`、`6eeb0470…`、`6b086f05…`、`d714eb26…`，与候选一致。生产 `.env` 未设置 `LUMENX_PLATFORM_MEDIA_BILLING_PROVIDERS`，启用新默认值 `mulerouter,minimax`。
- 前端：本次无前端文件变更，未重建或替换静态资源；公网 `/static/index.html` 返回 200（11,613 字节）。
- 重启与读回：`lumenx.service` MainPID `872175`→`872529`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 正常（`studio_projects=26`），OpenAPI 334 条路径包含媒体定价读写与公开读取路由，重启后 journal 无 traceback/exception/error；H3 `batches` 保持 12 行。
- 验证仅做健康、OpenAPI、静态可读、SQLite 只读查询与日志检查；未登录写入，未调用真实 MiniMax 接口、GPU 或付费生成，未产生真实扣费。
- 回滚方式：恢复 `backend-before/` 三个后端文件并移除 `033_minimax_image_pricing.sql`（或保留该迁移，旧代码可忽略附加定价行），重启 `lumenx.service`；如需完全还原数据库可使用 `platform.db.before`，但应先确认部署后无新增业务写入。本次未触发回滚。

## 2026-12-20 MiniMax 模型 BYOK 凭证提示修复

- 分支和基线为 `feature/skill-runtime-production` / `de5caad` 工作树。责任文件：`src/core/provider_credentials.py`、`src/apps/comic_gen/llm_adapter.py`、`src/apps/comic_gen/api.py`、`frontend/src/components/modules/ScriptRewriteModal.tsx`、`frontend/messages/{zh,en}.json`、`tests/test_llm_minimax.py`、`tests/test_script_rewrite_api.py`、`frontend/src/components/modules/__tests__/ScriptRewriteModal.spec.tsx` 与测试矩阵。
- 问题：生产在剧本改写选择 `DeepSeek-Flash` / MiniMax 模型时返回 502「MiniMax 服务未配置或 API Key 缺失」。核对生产 `data/config.json` 存在 `MINIMAX_API_KEY` 且平台积分模式可用；生产个人凭证仅有 DashScope 等供应商、无 MiniMax 个人凭证，浏览器处于 BYOK 模式时按契约不回退平台 Key，但原错误未说明是模式或凭证供应商不匹配。
- 实现：新增请求级原始凭证绑定读取与 `LLMAdapter.missing_credential_detail`；平台积分模式提示管理员配置平台 MiniMax Key，BYOK 模式明确提示当前个人凭证供应商（如 dashscope）与所选 MiniMax 模型不匹配，并指引在「算力中心 → 算力与凭证」选择 MiniMax 个人凭证或切换为平台积分；非 MiniMax 模型同样区分 BYOK 凭证供应商不匹配。剧本改写接口改用该提示。前端在 BYOK 模式下选择 MiniMax 模型时提前展示黄色提示与「前往算力设置」入口，切换模型时清除旧错误提示。
- 验证：隔离后端相关回归 116 项通过（新增 BYOK 不匹配提示、平台 Key 缺失提示与改写接口 502 指引用例）；前端 `ScriptRewriteModal.spec.tsx` 8 项与 `minimax-key-settings.test.tsx` 2 项通过，TypeScript 检查通过。测试使用假凭证与替身，不调用真实供应商、不产生扣费。本次修复待部署生产。

## 2026-12-20 MiniMax BYOK 凭证提示修复生产部署

- 部署提交：`9806c56`（`feature/skill-runtime-production`，`fix: 明确 MiniMax 模型 BYOK 凭证提示`）。发布目录 `/www/server/yingban-minimax-byok-release-20261220T094445Z`，包含 `backend-before/` 原 `api.py`、`llm_adapter.py`、`provider_credentials.py`，`candidate/` 候选包，在线 SQLite 备份 `platform.db.before`（956K）与 `h3-scheduler.sqlite3.before`（28K），以及 `static-before.tar.gz` 全量静态备份。未执行数据库迁移，未改写项目数据与队列。
- 根因核对：生产 `data/config.json` 存在 `MINIMAX_API_KEY`，平台积分模式下 MiniMax 模型检查为已配置；生产个人凭证仅有 DashScope / 仙宫云等供应商、无 MiniMax 个人凭证，浏览器处于 BYOK 模式并选择 DashScope 凭证时，按契约不回退平台 Key。原 502 文案仅提示「MiniMax 服务未配置或 API Key 缺失」，未说明模式或凭证供应商不匹配。
- 后端：核对生产三文件基线哈希与 `9806c56` 父提交一致后原子替换 `src/apps/comic_gen/api.py`、`src/apps/comic_gen/llm_adapter.py`、`src/core/provider_credentials.py`，保留原属主/权限；部署后三文件 SHA-256 分别为 `041f7a28…`、`794f05c4…`、`09d0f621…`，与候选一致。离线加载生产配置验证：平台积分模式 `is_model_configured("DeepSeek-Flash")=True`，BYOK 绑定 DashScope 凭证时返回 502 指引「当前算力来源为个人凭证（BYOK，dashscope），所选 MiniMax 模型需要 MiniMax 个人凭证；请在『算力中心 → 算力与凭证』选择 MiniMax 凭证，或切换为平台积分后重试」。
- 前端：在 `9806c56` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件并以 rsync 同步至 `/www/wwwroot/yingban.renban.net`；`index.html`（11,613 字节）SHA-256 `5c4d2ce7…`，含 BYOK 提示与算力设置入口标记的 chunk `/_next/static/chunks/5575.86ed96b391c09af5.js`（837,092 字节）SHA-256 `e737fa1e…`，公网 `/static/` 返回 200 且标记存在。
- 重启与读回：`lumenx.service` MainPID `872529`→`872814`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 正常（`studio_projects=26`），OpenAPI 334 条路径及两条剧本改写路由正常，重启后 journal 无 traceback/exception/error；迁移最新仍为 `033_minimax_image_pricing.sql`，MiniMax 三条媒体定价保持启用。
- 验证仅做健康、OpenAPI、静态哈希/200、SQLite 只读查询、离线凭证指引检查与日志检查；未登录写入，未调用真实 MiniMax/DashScope 接口、GPU 或付费生成，未产生真实扣费。
- 回滚方式：恢复 `backend-before/` 三个后端文件、将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net` 并重启 `lumenx.service`，保留现有数据与队列文件；本次未触发回滚。

## 2026-12-20 MiniMax 个人凭证长 API-Key 支持

- 分支和基线为 `feature/skill-runtime-production` / `5a6fdce` 工作树。责任文件：`src/apps/platform/api.py`、`frontend/src/components/platform/ComputeSettings.tsx`、`tests/test_platform_admin_api.py`、`frontend/src/components/platform/ComputeHub.spec.tsx` 与测试矩阵。
- 问题：生产日志显示用户添加 MiniMax 个性凭证时 `POST /api/platform/credentials` 连续返回 422。个人凭证请求模型 `CredentialIn.api_key` 与 `CredentialRotateIn.api_key` 原上限为 500 字符，而 MiniMax 密钥可能是长 JWT（`eyJhbGciOi...`）格式，超过 500 字符即被 FastAPI 校验拒绝，页面表现为无法保存。
- 实现：个人凭证创建与轮换的 `api_key` 校验上限提高到 8192 字符，保留 16 字符下限与其余供应商/标签校验；前端 API-Key 输入框同步 `maxLength=8192`，MiniMax 占位提示补充 `sk-cp-... 或 eyJhbGciOi...`，并在供应商为空时禁用保存按钮。
- 验证：隔离后端相关回归 61 项通过（新增 `test_personal_minimax_credential_accepts_long_jwt_api_key` 覆盖约 1.4K 字符 MiniMax JWT 创建、加密解析读回、约 1.8K 字符轮换、响应不回显明文及 8193 字符仍返回 422）；前端 `ComputeHub.spec.tsx` 4 项与 `ScriptRewriteModal.spec.tsx` 8 项通过，TypeScript 检查通过。测试使用临时 SQLite 与假 API，不调用真实 MiniMax 接口、不产生扣费。本次修复待部署生产。

## 2026-12-20 MiniMax 个人凭证长 API-Key 支持生产部署

- 部署提交：`12d8b21`（`feature/skill-runtime-production`，`fix: 支持添加长 MiniMax 个人凭证`）。发布目录 `/www/server/yingban-minimax-cred-release-20261220T095422Z`，包含 `backend-before/src/apps/platform/api.py`、`candidate/` 候选包、在线 SQLite 备份 `platform.db.before` 与 `h3-scheduler.sqlite3.before`，以及 `static-before.tar.gz` 全量静态备份。未执行数据库迁移，未改写项目数据与 H3 队列。
- 后端：核对生产 `src/apps/platform/api.py` 基线哈希与 `12d8b21` 父提交一致后原子替换该文件并保留原属主/权限；部署后 SHA-256 为 `50d79403…`，与候选一致。OpenAPI 读回 `CredentialIn.api_key` 与 `CredentialRotateIn.api_key` 均为 `minLength=16`、`maxLength=8192`，路径总数保持 334。
- 前端：在 `12d8b21` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件并以 rsync 同步至 `/www/wwwroot/yingban.renban.net`，清理 AppleDouble；`index.html`（11,613 字节）SHA-256 `5e39d8e0…`，含 `sk-cp-... 或 eyJhbGciOi...` 与 `maxLength:8192` 的 chunk `/_next/static/chunks/5546.23f9329a5c641dbd.js`（260,985 字节）SHA-256 `63729374…`，本地、线上文件与公网 `/static/` 读回哈希一致且返回 200。
- 重启与读回：`lumenx.service` MainPID `872814`→`873088`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 正常（`studio_projects=26`），重启后 journal 无 traceback/exception/error；迁移最新仍为 `033_minimax_image_pricing.sql`，H3 `batches` 保持 12 行。
- 验证仅做健康、OpenAPI、静态哈希/公网 200、SQLite 只读查询与日志检查；未登录生产写入，未调用真实 MiniMax 接口、GPU 或付费生成，未产生真实扣费。
- 回滚方式：恢复 `backend-before/src/apps/platform/api.py`、将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net` 并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 剧本改写 BYOK 提示文字对比度修复

- 分支和基线为 `feature/skill-runtime-production` / `19be577` 工作树。责任文件：`frontend/src/components/modules/ScriptRewriteModal.tsx`、`frontend/src/components/modules/__tests__/ScriptRewriteModal.spec.tsx` 与测试矩阵。
- 问题：BYOK 模式下选择 MiniMax 模型时的提示条使用固定 `text-amber-300` / `text-amber-200` 浅黄色文字与浅琥珀背景，亮色主题下对比度不足，用户反馈字体颜色看不清。
- 实现：提示条与「前往算力设置」按钮改用主题语义色 `text-status-processing-fg`、`border-status-processing-border`、`bg-status-processing-bg`，在亮色和暗色主题下分别使用高对比度前景色；保留原有文案与跳转行为。
- 验证：`ScriptRewriteModal.spec.tsx` 8 项通过（新增提示与按钮语义前景色断言），TypeScript 检查通过。本次为纯前端样式修复，待部署静态资源。

## 2026-12-20 剧本改写 BYOK 提示对比度修复生产部署

- 部署提交：`3e611cb`（`feature/skill-runtime-production`，`fix: 提高剧本改写 BYOK 提示文字对比度`）。发布目录 `/www/server/yingban-minimax-contrast-release-20261220T100310Z`，包含 `static-before.tar.gz` 全量静态备份、`static-candidate/` 候选静态与 SQLite 备份 `platform.db.before`、`h3-scheduler.sqlite3.before`。本次无后端与数据库变更，未重启 `lumenx.service`。
- 前端：在 `3e611cb` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件并以 rsync 同步至 `/www/wwwroot/yingban.renban.net`，保留 `501:wheel` 属主并清理 AppleDouble（站点 93 个文件，无 `._*`）。`index.html`（11,613 字节）SHA-256 `db13955e…`，含 `rewrite-byok-minimax-hint` 与 `text-status-processing-fg` 的 chunk `/_next/static/chunks/5575.fe2b3de1787bf0bf.js`（837,152 字节）SHA-256 `7ab4cefe…`，本地、线上文件与公网 `/static/` 读回哈希一致且返回 200。
- 读回：`lumenx.service` MainPID 保持 `873088`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机 `/health` 正常（`studio_projects=26`），journal 无 traceback/exception/error。
- 验证仅做静态哈希/公网 200、健康与日志检查；未登录生产写入，未调用真实供应商或产生扣费。
- 回滚方式：将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net` 即可；本次未触发回滚。

## 2026-12-20 BYOK 当前凭证激活与提示准确性修复

- 分支和基线为 `feature/skill-runtime-production` / `8371815` 工作树。责任文件：`frontend/src/lib/computePreference.ts`、`frontend/src/components/platform/ComputeSettings.tsx`、`frontend/src/components/modules/ScriptRewriteModal.tsx`、`frontend/src/components/platform/ComputeHub.spec.tsx`、`frontend/src/components/modules/__tests__/ScriptRewriteModal.spec.tsx` 与测试矩阵。
- 问题：用户已保存 MiniMax 个人凭证，但「选择激活的自备 API-Key」仍为仙宫云 H3，且 BYOK 卡片与改写页提示未显示当前激活凭证，用户误以为添加后即生效；同时改写页提示仅判断 BYOK 模式，即使已启用 MiniMax 凭证仍继续显示。
- 实现：偏好存储新增当前凭证供应商；`ComputeSettings` 在 BYOK 卡片展示当前激活凭证，在已保存凭证列表提供「设为当前」显式启用入口，保存偏好时记录供应商，并在读取旧偏好时补全供应商；`ScriptRewriteModal` 仅在 BYOK 且当前激活凭证供应商不是 `minimax` 时展示 MiniMax 凭证提示。
- 验证：`ComputeHub.spec.tsx` 5 项与 `ScriptRewriteModal.spec.tsx` 9 项通过（新增「设为当前」激活 MiniMax 凭证、保存偏好记录供应商及已启用 MiniMax 时隐藏提示用例），TypeScript 检查通过。本次为前端修复，待部署静态资源。

## 2026-12-20 BYOK 当前凭证激活与提示准确性修复生产部署

- 部署提交：`0db7103`（`feature/skill-runtime-production`，`fix: 明确 BYOK 当前凭证激活与 MiniMax 提示`）。发布目录 `/www/server/yingban-byok-activate-release-20261220T101622Z`，包含 `static-before.tar.gz` 全量静态备份、`static-candidate/` 候选静态与 SQLite 备份 `platform.db.before`、`h3-scheduler.sqlite3.before`。本次无后端与数据库变更，未重启 `lumenx.service`。
- 根因核对：生产 18:00:55 已成功保存个人 `minimax` 凭证（200），18:02:18 改写请求仍返回 502；用户截图显示「选择激活的自备 API-Key」仍为「仙宫云 H3（xiangongyun）」，保存 MiniMax 凭证后未显式设为当前 BYOK 凭证，且改写页提示仅按 BYOK 模式展示，未反映当前激活凭证供应商。
- 前端：在 `0db7103` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件并以 rsync 同步至 `/www/wwwroot/yingban.renban.net`，保留 `501:wheel` 属主并清理 AppleDouble（站点 93 个文件，无 `._*`）。`index.html`（11,613 字节）SHA-256 `5b98ddb5…`，含「设为当前」与供应商偏好的 chunk `/_next/static/chunks/5546.4730b532c66b0f52.js`（262,165 字节）SHA-256 `e741ee98…`，含供应商提示逻辑的 chunk `/_next/static/chunks/5575.d0bf0315f96a0772.js`（837,428 字节）SHA-256 `3ab30743…`，本地、线上文件与公网 `/static/` 读回哈希一致且返回 200。
- 读回：`lumenx.service` MainPID 保持 `873088`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机 `/health` 正常（`studio_projects=26`），journal 无 traceback/exception/error。
- 验证仅做静态哈希/公网 200、健康与日志检查；未登录生产写入，未调用真实 MiniMax 接口或产生扣费。
- 回滚方式：将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net` 即可；本次未触发回滚。

## 2026-12-20 BYOK 与仙宫云 H3 独立绑定边界澄清

- 分支和基线为 `feature/skill-runtime-production` / `ea23d5a` 工作树。责任文件：`frontend/src/components/platform/ComputeSettings.tsx`、`frontend/src/components/platform/ComputeHub.spec.tsx`、`PRODUCT-CONTRACT.md` 与测试矩阵。
- 背景：统一 BYOK 入口一次只保存一条当前凭证，但仙宫云 H3 视频通过 `platform_xiangongyun_bindings` 与 `resolve_xiangongyun_token` 独立解析，不依赖 `X-LumenX-Credential-Ref`。此前仙宫云 H3 绑定凭证也显示在统一 BYOK 列表并可选为「当前」，容易让用户误以为 MiniMax 与仙宫云 H3 互斥。
- 实现：前端将 `provider=xiangongyun` 从统一 BYOK 下拉与凭证列表中分离，不再提供「设为当前」；当检测到当前保存的是仙宫云独立绑定或失效凭证时提示重新选择；列表底部明确说明将 MiniMax 设为当前凭证不影响仙宫云 H3 生成视频。后端未改动，继续按原契约以独立绑定解析 H3 凭证。
- 验证：`ComputeHub.spec.tsx` 5 项与 `ScriptRewriteModal.spec.tsx` 9 项通过（断言仙宫云 H3 无「设为当前」按钮、提示文案存在及 MiniMax 可激活），TypeScript 检查通过。本次为前端澄清修复，待部署静态资源。

## 2026-12-20 区分仙宫云 H3 独立绑定与统一 BYOK 凭证生产部署

- 部署提交：`e5e34ef`（`feature/skill-runtime-production`，`fix: 区分仙宫云 H3 独立绑定与统一 BYOK 凭证`）。发布目录 `/www/server/yingban-byok-xiangongyun-release-20261220T103303Z`，包含 `static-before.tar.gz` 全量静态备份、`static-candidate/` 候选静态与 SQLite 备份 `platform.db.before`、`h3-scheduler.sqlite3.before`。本次无后端与数据库变更，未重启 `lumenx.service`。
- 根因核对：生产 `platform_credentials` 有 3 个 active `xiangongyun` 绑定（标记「仙宫云 H3」）与 1 个 `minimax` 凭证；H3 视频由 `platform_xiangongyun_bindings` 独立解析，不读取 `X-LumenX-Credential-Ref`。前端此前把 H3 绑定混入统一 BYOK 下拉和列表，造成只能二选一的误解。
- 前端：在 `e5e34ef` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件并以 rsync 同步至 `/www/wwwroot/yingban.renban.net`，保留 `501:wheel` 属主并清理 AppleDouble（站点 93 个文件，无 `._*`）。`index.html`（11,613 字节）SHA-256 `37563d0f…`，含「不占用当前 BYOK 凭证」说明的 chunk `/_next/static/chunks/5546.7f0deee0c87fa34e.js`（262,799 字节）SHA-256 `0eb1eac4…`，本地、线上文件与公网 `/static/` 读回哈希一致且返回 200。
- 读回：`lumenx.service` MainPID 保持 `873088`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机 `/health` 正常（`studio_projects=26`），journal 无 traceback/exception/error。
- 验证仅做静态哈希/公网 200、健康、SQLite 只读计数与日志检查；未登录生产写入，未调用真实供应商或产生扣费。
- 回滚方式：将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net` 即可；本次未触发回滚。

## 2026-12-20 多供应商统一 BYOK 凭证支持

- 分支和基线为 `feature/skill-runtime-production` / `2800df1` 工作树。责任文件：`src/core/provider_credentials.py`、`src/apps/comic_gen/api.py`、`src/apps/comic_gen/llm_adapter.py`、`frontend/src/lib/computePreference.ts`、`frontend/src/lib/appAccess.ts`、`frontend/src/components/platform/ComputeSettings.tsx`、`frontend/src/components/modules/ScriptRewriteModal.tsx`、前端回归、`tests/test_platform_multi_byok.py` 与测试矩阵。
- 背景：现有统一 BYOK 入口在浏览器和中间件只保存/解析单个 `X-LumenX-Credential-Ref`，用户需要同时使用 MiniMax 文本/图像、MuleRouter 图像或多个自定义供应商时每次都要切换当前凭证。
- 后端：请求级凭证绑定改为按供应商索引的映射，`current_provider_credential(provider)` 按需取对应供应商凭据；中间件新增 `X-LumenX-Credential-Refs`（逗号分隔凭证 ID，上限 50 个），逐个按当前登录用户校验归属、解密并绑定，保留单个 `X-LumenX-Credential-Ref` 兼容路径；缺失/不匹配提示列出已启用供应商。计费与凭证隔离契约不变，BYOK 仍不回退平台 Key。
- 前端：`computePreference` 改为 `lumenx_credential_map`（供应商 → 凭证 ID），兼容迁移旧单凭证偏好；请求拦截器与 fetch 发送 `X-LumenX-Credential-Refs`（单条时同时保留旧 header）；设置页可同时为多个供应商点击「设为当前」启用，展示已启用凭证并支持按供应商停用，保存后同时生效；仙宫云 H3 绑定仍独立过滤；改写页按是否启用 MiniMax 凭证决定提示。
- 验证：后端相关隔离回归 216 项通过（新增多凭证绑定集成测试与多供应商缺失提示）；前端 `appAccess.test.ts` 25 项、`ComputeHub.spec.tsx` 6 项、`ScriptRewriteModal.spec.tsx` 9 项通过，TypeScript 检查通过。测试使用临时 SQLite 与假 API，不调用真实供应商、不产生扣费。本次修复待部署生产。

## 2026-12-20 多供应商统一 BYOK 凭证支持生产部署

- 部署提交：`9491c20`（`feature/skill-runtime-production`，`feat: 支持按供应商同时启用多个 BYOK 凭证`）。发布目录 `/www/server/yingban-multi-byok-release-20261220T104233Z`，包含 `backend-before/` 三个后端文件、`candidate/` 候选包、`static-before.tar.gz` 全量静态备份与 SQLite 备份 `platform.db.before`、`h3-scheduler.sqlite3.before`。未执行数据库迁移，未改写项目数据与 H3 队列。
- 后端：核对生产 `src/core/provider_credentials.py`、`src/apps/comic_gen/api.py`、`src/apps/comic_gen/llm_adapter.py` 基线哈希与 `9491c20` 父提交一致后原子替换，保留原属主/权限（`501:20 644`、`root:root 600`、`501:20 644`）；部署后 SHA-256 分别为 `8ec27cf0…`、`be6db2d6…`、`37dd7a2a…`，与候选一致。生产文件含 `x-lumenx-credential-refs` 与多供应商绑定实现。
- 前端：在 `9491c20` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件并以 rsync 同步至 `/www/wwwroot/yingban.renban.net`，保留 `501:wheel` 属主并清理 AppleDouble（站点 93 个文件，无 `._*`）。`index.html`（11,613 字节）SHA-256 `08f79620…`，含 `X-LumenX-Credential-Refs` 的 chunk `/_next/static/chunks/4569-4095fb72aeb22986.js`（255,203 字节）SHA-256 `868412c8…`，含多凭证启用列表的 chunk `/_next/static/chunks/5546.cadfd9c1b6bf9672.js`（263,259 字节）SHA-256 `625a844e…`，本地、线上文件与公网 `/static/` 读回哈希一致且返回 200。
- 重启与读回：`lumenx.service` MainPID `873088`→`874038`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机 `/health` 正常（`studio_projects=26`），OpenAPI 334 条路径，重启后 journal 无 traceback/exception/error；迁移最新仍为 `033_minimax_image_pricing.sql`，H3 `batches` 保持 12 行。
- 验证仅做健康、OpenAPI、静态哈希/公网 200、SQLite 只读查询与日志检查；隔离回归覆盖多凭证绑定与请求头，未登录生产写入，未调用真实供应商或产生扣费。
- 回滚方式：恢复 `backend-before/` 三个后端文件、将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net` 并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 BYOK 默认文本调用自动使用 MiniMax 凭证修复

- 分支和基线为 `feature/skill-runtime-production` / `7f22736` 工作树。责任文件：`src/apps/comic_gen/llm_adapter.py`、`tests/test_llm_minimax.py`、`PRODUCT-CONTRACT.md` 与测试矩阵。
- 问题：生产 18:48:39 `POST /projects/75d7a0d6-55b1-4a98-94a8-f5af52280a9a/extract_preview` 返回 502，日志显示 `Parsing novel: 项羽的一生...` 后 `LLM API key not configured.`。生产用户已启用个人 `minimax` 凭证且此前 MiniMax 改写成功，但剧本提取未指定模型，`LLMAdapter` 仍按环境默认 `LLM_PROVIDER=dashscope` 检查 DashScope 个人凭证；BYOK 模式禁止回退平台 Key，因此误报未配置。
- 实现：`LLMAdapter` 在 BYOK 模式下若环境默认供应商未绑定凭证而 MiniMax 凭证已绑定，则将无模型默认调用（剧本提取、分集、风格/分镜/润色等）解析为 MiniMax 默认模型 `MiniMax-M4` 并通过请求级 MiniMax 个人凭证调用；`is_configured` 与默认模型解析同步支持该场景，显式模型仍按供应商校验，`_get_client` 与 `_chat_minimax` 保持按供应商凭证检查，不回退平台 API Key。
- 验证：隔离后端相关回归 322 项通过（新增 `test_minimax_byok_default_routes_model_less_calls_without_dashscope` 与 `test_script_processor_parse_novel_uses_enabled_minimax_byok_credential`），覆盖仅启用 MiniMax 个人凭证时无模型调用使用个人 Key、显式 DashScope 模型拒绝及 `parse_novel` 提取成功。测试使用假 OpenAI 客户端与临时上下文，不调用真实供应商、不产生扣费。本次修复待部署生产。

## 2026-12-20 BYOK 默认文本调用自动使用 MiniMax 凭证修复生产部署

- 部署提交：`a6084b0`（`feature/skill-runtime-production`，`fix: 修复 BYOK 下剧本提取未自动使用 MiniMax 凭证`）。发布目录 `/www/server/yingban-minimax-extract-release-20261220T105314Z`，包含 `backend-before/llm_adapter.py` 原文件与 `candidate/llm_adapter.py` 候选包。本次仅后端单文件变更，无数据库迁移、无前端静态变更，未改写项目数据与 H3 队列。
- 后端：核对生产 `src/apps/comic_gen/llm_adapter.py` 基线 SHA-256 `37dd7a2a…` 与 `a6084b0` 父提交一致后，备份并以临时文件原子替换，保留原属主/权限 `501:20 644`；部署后 SHA-256 为 `b7437e26…`，与候选及 `a6084b0` 工作树一致。
- 生产离线验证：使用生产 `.venv` 与 `a6084b0` 候选模块，以假 OpenAI 客户端离线执行 `ScriptProcessor.parse_novel`；BYOK 绑定 `minimax` 个人凭证且环境默认供应商为 DashScope 时，`processor.is_configured=True`，提取角色 `项羽` 成功，调用使用个人 Key `user-minimax-key` 且模型端点走 MiniMax，未调用真实供应商或产生扣费。
- 重启与读回：`lumenx.service` MainPID `874038`→`874288`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 正常（`studio_projects=26`），OpenAPI 334 条路径，重启后 journal 无 traceback/exception/error；迁移最新仍为 `033_minimax_image_pricing.sql`，H3 `batches` 保持 12 行。
- 验证仅做静态哈希、离线假客户端检查、健康、OpenAPI、SQLite 只读查询与日志检查；未登录生产写入，未调用真实 MiniMax/DashScope 接口、GPU 或付费生成，未产生真实扣费。
- 回滚方式：将 `backend-before/llm_adapter.py` 原子恢复至 `/www/server/lumenx-backend/src/apps/comic_gen/llm_adapter.py`（保留 `501:20 644`）并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 剧本分析模型可配置（支持 MiniMax DeepSeek-Flash）

- 分支和基线为 `feature/skill-runtime-production` / `b69bccd` 工作树。责任文件：`src/apps/comic_gen/models.py`、`src/apps/comic_gen/api.py`、`src/apps/comic_gen/llm.py`、`src/apps/comic_gen/pipeline.py`、`frontend/src/components/project/PromptConfigModal.tsx`、`frontend/src/lib/api.ts`、`frontend/src/store/projectStore.ts`、前端/后端回归、翻译与测试矩阵。
- 背景：此前剧本提取没有项目级模型配置，BYOK 仅启用 MiniMax 个人凭证时固定自动使用 `MiniMax-M4`，用户无法把提取/分析切换为 MiniMax 托管的 `DeepSeek-Flash`。
- 后端：`PromptConfig` 新增 `analysis_model`（空 = 系统默认），`UpdatePromptConfigRequest` 与 `Pipeline.update_prompt_config` 持久化该字段；提取预览与保存解析将项目 `analysis_model` 传入 `ScriptProcessor.parse_novel(..., model=...)`，并纳入提取缓存 key；`parse_novel` 按所选模型检查供应商配置，缺失凭证时返回可操作说明，BYOK 仍不回退平台 Key。
- 前端：项目「提示词配置」新增「剧本分析模型」下拉，支持系统默认、`DeepSeek-Flash`、`MiniMax-M4`/`MiniMax-M4-Highspeed`/`MiniMax-M3.1-Flash` 与通义模型；保存后经既有确认回读流程生效。
- 验证：后端隔离回归 323 项通过；前端 `SettingsModalReadback.spec.tsx` 14 项通过，TypeScript 检查通过。测试使用假 OpenAI 客户端、临时存储与 API 替身，不调用真实供应商、不产生扣费。本次功能待部署生产。

## 2026-12-20 剧本分析模型可配置（支持 MiniMax DeepSeek-Flash）生产部署

- 部署提交：`0c95e77`（`feature/skill-runtime-production`，`feat: 支持项目级配置剧本分析模型（含 DeepSeek-Flash）`）。发布目录 `/www/server/yingban-analysis-model-release-20261220T110051Z`，包含 `backend-before/` 四个后端文件、`candidate/` 候选包、`static-before.tar.gz` 全量静态备份与 SQLite 备份 `platform.db.before`、`h3-scheduler.sqlite3.before`。未执行数据库迁移，未改写项目数据与 H3 队列。
- 后端：核对生产 `src/apps/comic_gen/{models.py,api.py,llm.py,pipeline.py}` 基线哈希与 `b69bccd` 父提交一致后原子替换，保留原属主/权限（`501:20 644`、`root:root 600`、`501:20 644`、`root:root 600`）；部署后 SHA-256 分别为 `77e4bbef…`、`1cac6471…`、`39627aad…`、`bdfa1a13…`，与候选一致；`llm_adapter.py` 保持 `b7437e26…` 未变更。
- 前端：在 `0c95e77` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件并以 rsync 同步至 `/www/wwwroot/yingban.renban.net`，保留 `501:wheel` 属主并清理 AppleDouble（站点 93 个文件，无 `._*`）。`index.html`（11,613 字节）SHA-256 `39b1409e…`，含「剧本分析模型」下拉的 chunk `/_next/static/chunks/5575.1edb869539440611.js`（838,392 字节）SHA-256 `29dce5ce…`，本地、线上文件与公网 `/static/` 读回哈希一致且返回 200。
- 生产离线验证：使用生产 `.venv`、已部署模块与假 OpenAI 客户端离线执行 `ScriptProcessor.parse_novel(..., model="DeepSeek-Flash")`；BYOK 绑定 `minimax` 个人凭证时提取角色 `项羽` 成功，调用使用个人 Key `user-minimax-key`、端点走 MiniMax `https://api.minimaxi.com/v1` 且模型为 `DeepSeek-Flash`，未调用真实供应商或产生扣费。
- 重启与读回：`lumenx.service` MainPID `874288`→`874643`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 正常（`studio_projects=26`），OpenAPI 334 条路径且 `PromptConfig`/`UpdatePromptConfigRequest` 均包含 `analysis_model`，重启后 journal 无 traceback/exception/error；迁移最新仍为 `033_minimax_image_pricing.sql`，H3 `batches` 保持 12 行。
- 验证仅做静态哈希、离线假客户端检查、健康、OpenAPI、SQLite 只读查询与日志检查；未登录生产写入，未调用真实 MiniMax/DashScope 接口、GPU 或付费生成，未产生真实扣费。
- 回滚方式：恢复 `backend-before/` 四个后端文件、将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net` 并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 TTS 音色预览错误诊断改进

- 分支和基线为 `feature/skill-runtime-production` / `00e196c` 工作树。责任文件：`src/audio/tts.py`、`src/apps/comic_gen/audio.py`、`src/apps/comic_gen/api.py`、`tests/test_tts_error_messages.py`、`PRODUCT-CONTRACT.md` 与测试矩阵。
- 问题：生产 19:04-19:05 音色预览失败。日志显示首次请求 `voice=loongbella_v2`（CosyVoice）返回 DashScope `http_code: 44 error_name: Arrearage`（平台账户欠费/余额不足）；随后 `longxiu_v2`、`longnan_v2` 返回底层 WebSocket 连接已关闭错误，前端直接展示难以理解的 `WebSocket connection is not established...`。TTS 音色预览当前使用平台 `DASHSCOPE_API_KEY`，与用户 BYOK MiniMax 凭证无关。
- 实现：新增 `describe_tts_error`，将 DashScope 欠费/余额不足、未开通模型、凭证失效、限流、超时与 WebSocket 连接失败转换为可操作且不泄露 `request_id` 的错误说明；`/voice/preview` 与逐句音频失败状态统一使用该说明，后端日志仍保留原始错误。
- 验证：隔离后端回归 224 项通过（新增 TTS 错误映射与 `/voice/preview` 欠费响应测试，并回归 `test_tts_environment.py`、`test_tts_prepared_parameters.py`、`test_tts_sdk_parameters.py`、`test_dialogue_audio_parameters.py`、`test_dialogue_audio_state.py`、`test_voice_clone_commands.py`、`test_audio_generation_commands.py`）。测试使用假 `SpeechSynthesizer.call`，不调用真实 DashScope，不产生扣费。本次修复待部署生产。

## 2026-12-20 TTS 音色预览错误诊断改进生产部署

- 部署提交：`c1ab353`（`feature/skill-runtime-production`，`fix: 音色预览 TTS 错误返回可操作说明`）。发布目录 `/www/server/yingban-tts-error-release-20261220T110815Z`，包含 `backend-before/` 三个后端文件与 `candidate/` 候选包。本次仅后端三文件变更，无数据库迁移、无前端静态变更，未改写项目数据与 H3 队列。
- 后端：核对生产 `src/audio/tts.py`、`src/apps/comic_gen/audio.py`、`src/apps/comic_gen/api.py` 基线哈希与 `c1ab353` 父提交一致后原子替换，保留原属主/权限（`501:20 644`、`501:20 644`、`root:root 600`）；部署后 SHA-256 分别为 `6a1a2b27…`、`9edaebb2…`、`fa13ec9b…`，与候选一致。
- 生产离线验证：使用生产 `.venv`、已部署模块与假 `SpeechSynthesizer.call` 离线调用 `/voice/preview`，模拟 DashScope `Arrearage` 时返回 500 且 detail 为 `TTS generation failed: DashScope 语音服务账户欠费或余额不足（Arrearage），请为平台 DashScope 账户充值或更换有效的 DASHSCOPE_API_KEY 后重试。`，不再暴露 `WebSocket connection...` 或 `request_id`；未调用真实 DashScope 或产生扣费。
- 重启与读回：`lumenx.service` MainPID `874643`→`874886`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 正常（`studio_projects=26`），OpenAPI 334 条路径，重启后 journal 无 traceback/exception/error；迁移最新仍为 `033_minimax_image_pricing.sql`，H3 `batches` 保持 12 行。
- 根因与运营动作：平台 DashScope 账户欠费（`Arrearage`）；音色预览固定使用平台 `DASHSCOPE_API_KEY`，用户 BYOK MiniMax 凭证不能用于 CosyVoice/Qwen3 TTS。需为平台 DashScope 账户充值或更换有余额且已开通语音模型的 `DASHSCOPE_API_KEY` 后，系统音色预览与逐句音频才能恢复合成。
- 回滚方式：将 `backend-before/` 三个后端文件原子恢复至生产路径并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 MiniMax TTS 音色预览接入

- 分支和基线为 `feature/skill-runtime-production` / `06c0ccd` 工作树。责任文件：`src/audio/tts.py`、`frontend/src/lib/api.ts`、`frontend/src/components/modules/cast/VoicePickerModal.tsx`、`frontend/messages/zh.json`、`frontend/messages/en.json`、`tests/test_minimax_tts.py`、`VoicePickerMiniMax.spec.tsx`、`docs/1-api-reference/minimax-tts.md`、`PRODUCT-CONTRACT.md` 与测试矩阵。
- 背景：平台 DashScope 账户欠费期间，Studio 音色选择器仅提供 CosyVoice/Qwen3 音色，无法使用平台已配置的 MiniMax Key 或用户已启用的 MiniMax 个人凭证试听与选择系统音色。
- 后端：`src/audio/tts.py` 新增 46 个精选 MiniMax 系统音色（`MINIMAX_VOICES`，普通话/粤语/英语，默认 `speech-2.8-hd`），与 DashScope `VOICES` 分离以保持 Atelier 内置音色契约；Studio `list_voices()` 合并两组音色。`TTSProcessor` 支持 `minimax` family 的准备与执行：参数映射为 `speed`/`vol`/`pitch`，通过 `POST /v1/t2a_v2` 请求 hex 音频并写入缓存；支持 `sk-cp-` 订阅 Key 的端点回退与 `MINIMAX_BASE_URL` 覆盖；平台模式使用 `MINIMAX_API_KEY`，BYOK 模式仅使用请求级绑定的 `minimax` 个人凭证，缺失时在调用供应商前拒绝且不回退平台 Key；HTTP/业务错误转换为可操作中文说明。
- 前端：`VoiceMeta.family` 增加 `minimax`；音色选择器新增「MiniMax 语音」分组，并将推荐音色更新为 MiniMax 候选；保留既有 DashScope 分组与试听流程。
- 验证：后端隔离回归 236 项通过（新增 `test_minimax_tts.py`，覆盖音色目录、Atelier 隔离、参数映射、T2A v2 请求/缓存、BYOK 凭证隔离、错误映射、端点回退与 `/voice/preview`）；前端 `VoicePickerMiniMax.spec.tsx` 2 项通过，`npm run typecheck` 通过，生产静态构建成功；`git diff --check` 通过。测试使用假 `requests.post`、假 `SpeechSynthesizer`、假音频对象与临时目录，不调用真实 MiniMax/DashScope，不产生扣费。本次功能待部署生产。

## 2026-12-20 MiniMax TTS 音色预览接入生产部署

- 部署提交：`7dd518b`（`feature/skill-runtime-production`，`feat: 接入 MiniMax TTS 音色预览`）。发布目录 `/www/server/yingban-minimax-tts-release-20261220T111702Z`，包含 `backend-before/tts.py`、`candidate/tts.py`、`static-before.tar.gz` 全量静态备份、`static-candidate/` 与 SQLite 备份 `platform.db.before`、`h3-scheduler.sqlite3.before`。未执行数据库迁移，未改写项目数据与 H3 队列。
- 后端：核对生产 `src/audio/tts.py` 基线 SHA-256 `6a1a2b27…` 与 `7dd518b` 父提交一致后备份并原子替换，保留原属主/权限 `501:20 644`；部署后 SHA-256 `15c6d147…` 与候选一致。`src/apps/comic_gen/audio.py`、`src/apps/comic_gen/api.py` 未变更。
- 前端：在相同源码工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件并以 rsync 同步至 `/www/wwwroot/yingban.renban.net`，保留 `501:wheel` 属主并清理 AppleDouble（站点 93 个文件，无 `._*`）。`index.html`（11,613 字节）SHA-256 `0988119c…`，含「MiniMax 语音」文案的 `/_next/static/chunks/app/layout-e8d58e9de074455c.js`（320,063 字节）SHA-256 `bf487124…`，含音色选择器与 MiniMax 音色的 `/_next/static/chunks/5575.622f66568f57d96e.js`（838,638 字节）SHA-256 `45872f91…`；本地、线上文件与公网 `/static/` 读回哈希一致且返回 200。
- 生产离线验证：使用生产 `.venv` 与已部署模块，以假 `requests.post` 离线验证 `/voices` 返回 46 个 MiniMax 系统音色、Atelier 内置 78 个音色仍全部为 DashScope；`POST /voice/preview` 选择 `Chinese (Mandarin)_Gentleman` 返回 200、`cached=false` 并写入假音频，重复请求返回 `cached=true`；平台模式使用平台 Key 请求 `https://api.minimaxi.com/v1/t2a_v2`，BYOK 绑定 MiniMax 个人凭证时仅使用个人 Key 且不包含平台 Key，缺少 MiniMax 个人凭证时在 HTTP 调用前拒绝并返回「不会回退平台 Key」指引。共 3 次假供应商调用，未调用真实 MiniMax/DashScope，未产生扣费。
- 重启与读回：`lumenx.service` MainPID `874886`→`875081`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 正常（`studio_projects=26`），OpenAPI 334 条路径，重启后 journal 无 traceback/exception/error；迁移最新仍为 `033_minimax_image_pricing.sql`，H3 `batches` 保持 12 行。
- 验证边界：已确认部署、目录/静态读回与离线假传输链路；未登录生产写入，未调用真实 MiniMax 接口验证听感或真实扣费。平台模式需生产 `MINIMAX_API_KEY` 可用，BYOK 模式需用户启用 MiniMax 个人凭证；DashScope 音色仍受平台 DashScope 账户状态影响，MiniMax 语音分组独立调用。
- 回滚方式：将 `backend-before/tts.py` 原子恢复至 `/www/server/lumenx-backend/src/audio/tts.py`（保留 `501:20 644`），将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net` 并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 音色预览缓存音频播放 404 修复

- 分支和基线为 `feature/skill-runtime-production` / `b56d2cf` 工作树。责任文件：`src/apps/comic_gen/api.py`、`tests/test_minimax_tts.py`、`tests/test_media_access_boundary.py`、`PRODUCT-CONTRACT.md` 与测试矩阵。
- 现象：生产 19:21 用户实际试听 MiniMax 音色 `male-qn-qingse` 时，`POST /voice/preview` 已成功调用 MiniMax T2A v2（`trace_id=0776ed5526446148493ec2b642a85f9f`，1.14 秒，缓存文件 104,244 字节，`ffprobe` 确认为 6.408 秒 32kHz 单声道 128kbps MP3），但前端随后请求 `GET /files/cache/voice_preview/250c3f2fe066628ac09d26a427e93e95.mp3` 返回 404，导致页面无法播放。同时间 DashScope 音色 `longcheng_v2` 仍因平台账户 `Arrearage` 失败。
- 根因：`_mount_output_routes` 的 `output_prefixes` 未包含 `cache`，`ManagedMediaStaticFiles` 拒绝 `/files/cache/...` 请求；文件实际存在且权限正常。
- 修复：将 `cache` 加入 `/files` 允许的受控媒体前缀，保留媒体后缀、隐藏文件、符号链接逃逸与非媒体文件拒绝规则；测试补充 `/files/cache/voice_preview/*.mp3` 返回 200 且非媒体文件仍被拒绝，并验证 MiniMax 预览接口返回的缓存 URL 可直接通过 `/files` 读取。
- 验证：隔离回归 `tests/test_minimax_tts.py`、`tests/test_media_access_boundary.py`、`tests/test_tts_error_messages.py` 共 28 项通过；`git diff --check` 通过。本次修复待部署生产。

## 2026-12-20 音色预览缓存音频播放 404 修复生产部署

- 部署提交：`47d6e76`（`feature/skill-runtime-production`，`fix: 修复音色预览缓存音频 404`）。发布目录 `/www/server/yingban-voice-preview-files-release-20261220T112711Z`，包含 `backend-before/api.py` 与 `candidate/api.py`。本次仅后端单文件变更，无数据库迁移、无前端静态变更，未改写项目数据与 H3 队列。
- 后端：核对生产 `src/apps/comic_gen/api.py` 基线 SHA-256 `fa13ec9b…` 与 `47d6e76` 父提交一致后备份并原子替换，保留原属主/权限 `root:root 600`；部署后 SHA-256 `bf539961…` 与候选一致。
- 生产效果核验：19:21 用户实际试听产生的 MiniMax 缓存音频 `/www/server/lumenx-backend/data/output/cache/voice_preview/250c3f2fe066628ac09d26a427e93e95.mp3` 经 `ffprobe` 确认为有效 MP3（6.408 秒、32kHz、单声道、128kbps、104,244 字节）；部署前 `GET /files/cache/voice_preview/...mp3` 返回 404，部署后公网读回 HTTP 200、`Content-Type: audio/mpeg`、104,244 字节且 SHA-256 `e8c67846…` 与磁盘文件一致，本机 Range 请求返回 206，首字节为 `ID3`。前端刷新后重新点击 ▶ 即可播放已缓存预览音频。
- 重启与读回：`lumenx.service` MainPID `875081`→`876268`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 正常（`studio_projects=26`），OpenAPI 334 条路径，重启后 journal 无 traceback/exception/error；迁移最新仍为 `033_minimax_image_pricing.sql`，H3 `batches` 保持 12 行。
- 验证边界：本页仅核验生产实际生成文件的格式/大小及缓存音频公网可播放性，未由本机再次调用真实 MiniMax 或 DashScope，未额外产生扣费；DashScope 音色仍受平台账户 `Arrearage` 影响，MiniMax 音色已可正常合成与播放。
- 回滚方式：将 `backend-before/api.py` 原子恢复至 `/www/server/lumenx-backend/src/apps/comic_gen/api.py`（保留 `root:root 600`）并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 Qwen3 音色预览空响应错误可操作化

- 分支和基线为 `feature/skill-runtime-production` / `aceeb4f` 工作树。责任文件：`src/audio/tts.py`、`frontend/src/lib/api.ts`、`tests/test_tts_error_messages.py`、`frontend/src/__tests__/voicePreviewError.test.ts`、`PRODUCT-CONTRACT.md` 与测试矩阵。
- 现象：生产 19:29 用户试听 Qwen3 音色 `Mia` 时，`POST /voice/preview` 返回 500，页面显示 `Voice preview failed: 500 {"detail":"TTS generation failed: Qwen3 TTS returned an empty response"}`。生产日志同时显示 DashScope CosyVoice 音色仍因平台账户 `Arrearage` 失败。
- 根因：DashScope 账户欠费时 `MultiModalConversation.call` 返回带 `status_code`/`code`/`message` 的失败响应但无 `output`，`_execute_qwen3` 仅判断 `output` 为空并抛出通用 `Qwen3 TTS returned an empty response`，未把服务端错误码交给 `describe_tts_error`；前端又直接拼接 `response.status` 与原始响应文本。
- 修复：`_execute_qwen3` 读取失败响应的状态码/错误码/错误信息并构造不包含 `request_id` 的错误，`describe_tts_error` 将其映射为欠费、凭证、模型权限或通用的 Qwen3 未返回音频说明；无详情的空响应同样返回可操作指引；`api.previewVoice` 解析后端 `detail` 并去掉 `TTS generation failed:` 前缀，界面不再显示 500 JSON 包装。
- 验证：后端隔离回归（`test_tts_error_messages.py`、`test_tts_prepared_parameters.py`、`test_tts_environment.py`、`test_minimax_tts.py`、`test_media_access_boundary.py`、`test_tts_sdk_parameters.py`）86 项通过；前端 `voicePreviewError.test.ts` 1 项通过，`npm run typecheck` 通过，静态构建 93 个文件成功。测试使用假 `MultiModalConversation.call` 与离线环境，不调用真实 DashScope。本次修复待部署生产。

## 2026-12-20 Qwen3 音色预览空响应错误可操作化生产部署

- 部署提交：`b7df74d`（`feature/skill-runtime-production`，`fix: 优化 Qwen3 音色预览错误提示`）。发布目录 `/www/server/yingban-qwen3-tts-error-release-20261220T113111Z`，包含 `backend-before/tts.py`、`candidate/tts.py`、`static-before.tar.gz` 全量静态备份、`static-candidate/` 与 SQLite 备份 `platform.db.before`、`h3-scheduler.sqlite3.before`。未执行数据库迁移，未改写项目数据与 H3 队列。
- 根因：生产 19:29 Qwen3 `Mia` 预览失败，`MultiModalConversation.call` 返回 `status_code=400`、`code=Arrearage` 失败响应且无 `output`；平台 DashScope 账户仍处于欠费状态（同时 CosyVoice `longcheng_v2` 亦报 `Arrearage`）。旧实现丢弃服务端错误码并抛出通用空响应，前端直接展示 500 JSON。
- 后端：核对生产 `src/audio/tts.py` 基线 SHA-256 `15c6d147…` 与提交父版本一致后备份并原子替换，保留原属主/权限 `501:20 644`；部署后 SHA-256 `5300898b…` 与候选一致。
- 前端：在 `b7df74d` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件并 rsync 同步至 `/www/wwwroot/yingban.renban.net`，保留 `501:wheel` 属主并清理 AppleDouble（站点 93 个文件，无 `._*`）。`index.html`（11,613 字节）SHA-256 `ed90ceac…`，含预览错误解析的 `/_next/static/chunks/4569-746272d4d06b7e9d.js`（255,245 字节）SHA-256 `6814eb67…`，本地、线上文件与公网 `/static/` 读回哈希一致且返回 200。
- 生产离线验证：使用生产 `.venv` 与已部署模块，以假 `MultiModalConversation.call` 返回 `Arrearage` 失败响应，直接执行与 `POST /voice/preview`（`Mia`）均返回可操作说明 `TTS generation failed: DashScope 语音服务账户欠费或余额不足（Arrearage），请为平台 DashScope 账户充值或更换有效的 DASHSCOPE_API_KEY 后重试。`，不包含 `empty response` 或 `request_id`；无详情空响应返回 Qwen3 未返回音频的通用指引；未调用真实 DashScope 或产生扣费。
- 重启与读回：`lumenx.service` MainPID `876268`→`876426`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 正常（`studio_projects=26`），OpenAPI 334 条路径，重启后 journal 无 traceback/exception/error；迁移最新仍为 `033_minimax_image_pricing.sql`，H3 `batches` 保持 12 行；MiniMax 已缓存预览音频公网仍返回 200（`audio/mpeg`，104,244 字节）。
- 运营说明：Qwen3/CosyVoice 依赖平台 DashScope 账户，需充值或更换有余额且已开通语音模型的 `DASHSCOPE_API_KEY` 才能恢复合成；期间可使用已可正常合成与播放的「MiniMax 语音」分组。前端刷新后错误提示不再显示原始 500 JSON。
- 回滚方式：将 `backend-before/tts.py` 原子恢复至 `/www/server/lumenx-backend/src/audio/tts.py`（保留 `501:20 644`），将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net` 并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 MiniMax 音色库扩展

- 分支和基线为 `feature/skill-runtime-production` / `4ce0319` 工作树。责任文件：`src/audio/minimax_voice_catalog.py`、`src/audio/tts.py`、`src/apps/comic_gen/audio.py`、`frontend/src/lib/api.ts`、`frontend/src/components/modules/cast/VoicePickerModal.tsx`、`frontend/messages/zh.json`、`frontend/messages/en.json`、`tests/test_minimax_tts.py`、`VoicePickerMiniMax.spec.tsx`、`docs/1-api-reference/minimax-tts.md`、`PRODUCT-CONTRACT.md` 与测试矩阵。
- 背景：用户希望在 DashScope 账户欠费期间仍能通过 MiniMax 使用更丰富的音色。MiniMax T2A v2 不能直接使用 DashScope voice_id 或复刻其原始音色，改为扩展 MiniMax 系统音色库。
- 后端：使用生产配置的只读 `POST https://api.minimaxi.com/v1/get_voice`（`{"voice_type":"system"}`）捕获 327 个系统音色，合并既有 5 个精选条目生成 `src/audio/minimax_voice_catalog.py`，共 332 个唯一 MiniMax 系统音色（46 个 `featured: true`，286 个音色库条目），保留语言/方言与性别元数据；`src/audio/tts.py` 改为导入该目录，`AudioGenerator.get_available_voices()` 返回 `featured` 字段。非精选音色沿用同一 T2A v2 请求、凭证隔离、预览缓存与错误映射；Atelier 内置音色仍仅 DashScope。
- 前端：「系统音色」页的「MiniMax 语音」分组仅展示 46 个精选音色；新增「MiniMax 音色库」标签页展示全部 332 个 MiniMax 音色，支持按名称/ID/性别搜索、按语言（中文/粤语/英语/日语/韩语/西班牙语/葡萄牙语等）筛选，并每次分页展示 60 个；音色预览失败时保留目录可见并在下次预览前清除错误提示。补全中英文文案。
- 验证：后端隔离回归 250 项通过（`test_minimax_tts.py`、`test_media_access_boundary.py`、`test_tts_error_messages.py`、`test_tts_prepared_parameters.py`、`test_tts_environment.py`、`test_tts_sdk_parameters.py`、`test_dialogue_audio_parameters.py`、`test_dialogue_audio_state.py`、`test_voice_clone_commands.py`、`test_audio_generation_commands.py`）；前端 `VoicePickerMiniMax.spec.tsx` 4 项通过，`npm run typecheck` 通过，`LUMENX_BUILD_CACHE=0 npm run build` 静态构建 93 个文件成功；`git diff --check` 通过。测试使用假 `requests.post`、假音频对象与临时目录，不调用真实 MiniMax/DashScope，不产生扣费。本次功能待部署生产。

## 2026-12-20 MiniMax 音色库扩展生产部署

- 部署提交：`3ce891a`（`feature/skill-runtime-production`，`feat: 扩展 MiniMax 音色库`）。发布目录 `/www/server/yingban-minimax-voice-library-release-20261220T114510Z`，包含 `backend-before/tts.py`、`backend-before/audio.py`、`candidate/` 三个后端文件、`static-before.tar.gz` 全量静态备份、`static-candidate/`、`platform.db.before`、`data/output/.h3-scheduler.sqlite3` 的备份 `h3-scheduler.sqlite3.before` 与离线验证脚本。未执行数据库迁移，未改写项目数据与 H3 队列。
- 后端：核对生产基线 `src/audio/tts.py` SHA-256 `5300898b…` 与 `src/apps/comic_gen/audio.py` `9edaebb2…` 后备份并原子替换，新增 `src/audio/minimax_voice_catalog.py`，均保留 `501:20 644`；部署后 SHA-256 分别为 `5ce786fc…`、`083309c0…`、`51debc9e…`，与候选一致。
- 前端：在 `3ce891a` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件并 rsync 同步至 `/www/wwwroot/yingban.renban.net`，保留 `501:wheel` 属主并清理 AppleDouble（站点 93 个文件，无 `._*`）。`index.html`（11,613 字节）SHA-256 `8f2262a2…`，含「MiniMax 音色库」文案的 `/_next/static/chunks/app/layout-83e4b02113404ff8.js` SHA-256 `6d1e738c…`，含音色库 UI 的 `/_next/static/chunks/5575.ea9d0be6f55f8a60.js`（841,611 字节）SHA-256 `7f401e84…`；本地、线上文件与公网 `/static/` 读回哈希一致且返回 200。
- 生产离线验证：使用生产 `.venv` 与已部署模块，以假 `requests.post` 离线验证 `/voices` 返回 332 个 MiniMax 音色、46 个 `featured`、`Portuguese_SentimentalLady` 为 `featured=false` 且 `lang_primary=pt`，Atelier 内置 78 个音色仍全部为 DashScope；`POST /voice/preview` 选择该非精选音色返回 200、`cached=false`、写入假音频且 `/files/{缓存路径}` 返回 200，重复请求返回 `cached=true`、假供应商调用仍为 1 次；仅调用假传输，未调用真实 MiniMax/DashScope，未产生扣费。
- 生产实时只读读回：本机 `GET /voices` 返回 200，统计 MiniMax 332 个、`featured` 46 个、葡萄牙语 73 个。
- 重启与读回：`lumenx.service` MainPID `876426`→`876779`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 正常（`studio_projects=26`），OpenAPI 334 条路径，重启后 journal 无 traceback/exception/error；迁移最新仍为 `033_minimax_image_pricing.sql`，H3 `batches` 保持 12 行。
- 验证边界：已确认部署、静态读回、实时只读 `/voices` 与离线假传输预览链路；未登录生产写入，未调用真实 MiniMax/DashScope 接口验证新增音色听感或产生真实扣费。DashScope 音色仍受平台账户 `Arrearage` 影响，MiniMax 音色与音色库独立调用。
- 回滚方式：将 `backend-before/tts.py`、`backend-before/audio.py` 原子恢复至生产路径并删除 `/www/server/lumenx-backend/src/audio/minimax_voice_catalog.py`（保留 `501:20 644`），将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net` 并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 显式模型选择直用与明确凭证提示

- 分支和基线为 `feature/skill-runtime-production` / `d866495` 工作树。责任文件：`src/apps/comic_gen/api.py`、`src/apps/comic_gen/pipeline.py`、`src/apps/comic_gen/llm_adapter.py`、`frontend/src/lib/api.ts`、`frontend/src/components/project/PromptConfigModal.tsx`、`frontend/src/components/modules/ScriptRewriteModal.tsx`、`tests/test_script_rewrite_api.py`、`tests/test_setting_commands.py`、`frontend/src/components/modules/__tests__/ScriptRewriteModal.spec.tsx`、`frontend/src/components/project/__tests__/SettingsModalReadback.spec.tsx`、`PRODUCT-CONTRACT.md` 与测试矩阵。
- 背景：此前端在项目提示词配置中选择润色模型后，`PUT /projects/{id}/prompt_config` 不接收 `polish_model`，`pipeline.update_prompt_config` 也固定保留旧值，导致前端选择被静默忽略；剧本改写只在显式 MiniMax 模型时校验 `is_model_configured`，BYOK 仅启用 MiniMax 凭证时显式选择 DashScope 模型会通过 `is_configured` 检查后才在后续失败，错误信息也未指出所选模型与当前已启用凭证供应商。
- 实现：项目提示词配置请求模型新增可选 `polish_model` 与 `analysis_model`，使用 `exclude_none=True` 提交；`pipeline.update_prompt_config` 持久化两个模型字段，未提交或 `None` 时保留已保存值，并继续校验设置值。剧本改写对所有显式提交的模型统一按 `is_model_configured` 校验其所需供应商，通过后原样转发所选模型。`LLMAdapter.missing_credential_detail` 在 BYOK 供应商不匹配时包含所选模型名与当前启用供应商，平台缺失时明确提示 `OPENAI_API_KEY`、`DASHSCOPE_API_KEY` 或选择已配置的 MiniMax 模型；前端改写弹窗提示列出当前已启用的个人凭证供应商。
- 验证：后端隔离回归 176 项通过（`test_script_rewrite_api.py`、`test_setting_commands.py`、`test_llm_minimax.py`、`test_long_project_commands.py`、`test_polish_http_contract.py`、`test_platform_multi_byok.py`、`test_committed_api_reads.py`）；前端 UI 测试 `ScriptRewriteModal.spec.tsx` 与 `SettingsModalReadback.spec.tsx` 共 24 项通过；前端 `tsc --noEmit -p tsconfig.json` 通过；`git diff --check` 通过。测试均使用替身、假凭证与临时存储，不调用真实供应商，不产生扣费。本次修复待部署生产。

## 2026-12-20 显式模型选择直用与明确凭证提示生产部署

- 部署提交：`e2041f0`（`feature/skill-runtime-production`，`fix: 使用前端选择的模型并明确凭证提示`）。发布目录 `/www/server/yingban-model-selection-release-20261220T115747Z`，包含 `backend-before/` 三个后端文件、`candidate/` 候选包、`static-before.tar.gz` 全量静态备份、`static-candidate/`、`platform.db.before`（987,136 字节）与 `h3-scheduler.sqlite3.before`。未执行数据库迁移，未改写项目数据与 H3 队列。
- 后端：核对生产基线 `api.py` SHA-256 `bf539961…`、`llm_adapter.py` `b7437e26…`、`pipeline.py` `bdfa1a13…` 与 `e2041f0` 父提交一致后备份并原子替换；部署后 SHA-256 分别为 `1c7879ab…`、`a8f53344…`、`b9f1a60e…`，与候选一致，属主/权限保持 `root:root 600`（`api.py`、`pipeline.py`）与 `501:20 644`（`llm_adapter.py`）。OpenAPI 334 条路径，`PromptConfig` 与 `UpdatePromptConfigRequest` 均包含 `analysis_model`、`polish_model`。
- 前端：在 `e2041f0` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件并以 rsync 同步至 `/www/wwwroot/yingban.renban.net`，保留 `501:wheel` 属主并清理 AppleDouble（站点 93 个文件，全部 `501:wheel 644`，无 `._*`）。`index.html`（11,613 字节）SHA-256 `c592d690…`，含当前启用凭证提示与润色模型标记的 `/_next/static/chunks/5575.6542f81fdfa96b3b.js`（841,803 字节）SHA-256 `d2f9410f…`，布局 chunk `/_next/static/chunks/app/layout-83e4b02113404ff8.js`（321,644 字节）SHA-256 `6d1e738c…`；本地与生产文件一致，经 `--resolve yingban.renban.net:80:39.97.238.118` 读回 `/static/` 返回 200 且哈希一致。
- 重启与读回：`lumenx.service` MainPID `876779`→`877189`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与生产直连 `/health` 返回 200（`studio_projects=26`），OpenAPI 334 条路径，重启后 journal 无 traceback/exception/error；迁移最新仍为 `033_minimax_image_pricing.sql`，H3 调度库 `batches` 保持 12 行。
- 验证边界：已确认部署文件/静态哈希、服务健康、OpenAPI 字段与日志；未登录生产写入，未调用真实供应商或产生扣费。
- 回滚方式：将 `backend-before/` 三个后端文件原子恢复至生产路径并保持原属主/权限，将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net`（`501:wheel`、清理 `._*`）并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 音色预览历史 404 缓存导致个别音色无法播放修复

- 分支和基线为 `feature/skill-runtime-production` / `b024c23` 工作树。责任文件：`src/apps/comic_gen/api.py`、`tests/test_minimax_tts.py`、`tests/test_media_access_boundary.py`、`PRODUCT-CONTRACT.md` 与测试矩阵。
- 现象：生产用户点击「MiniMax 语音」分组中的「青涩青年音色」时提示 `Failed to load because no supported source was found.`，大多数其他音色可正常试听。
- 根因：该音色（`male-qn-qingse`）的预览缓存在 19:21 首次生成时，`/files/cache/voice_preview/250c3f2f...mp3` 因旧边界返回 404；`add_runtime_cache_headers` 中间件对所有 `/files/` 响应（包括 404）都设置 `Cache-Control: public, max-age=86400`，用户浏览器缓存了该 404。19:27 修复 `/files/cache` 后，20:08 再次点击时 `/voice/preview` 返回缓存命中 URL，但浏览器直接复用本地缓存的 404、未发出 `/files` 请求，`audio.play()` 抛出 `NotSupportedError: Failed to load because no supported source was found.`。
- 修复：`/files/` 中间件仅对成功响应（200/206/304）设置 `public, max-age=86400`，缺失/拒绝等错误响应改为 `Cache-Control: no-store`；`/voice/preview` 返回的音频 URL 追加稳定缓存版本参数 `?v=2`，使已缓存旧无参数 404 的浏览器重新请求并获取现已存在的音频。
- 验证：后端隔离回归（`test_minimax_tts.py`、`test_media_access_boundary.py`、`test_tts_error_messages.py`、`test_app_access_boundary.py`）62 项通过；`git diff --check` 通过。测试使用假供应商、假音频与临时目录，不调用真实 MiniMax，不产生扣费。本次修复待部署生产。

## 2026-12-20 音色预览历史 404 缓存修复生产部署

- 部署提交：`71a34e0`（`feature/skill-runtime-production`，`fix: 避免音色预览缓存历史 404`）。发布目录 `/www/server/yingban-voice-preview-cache-release-20261220T121325Z`，包含 `backend-before/api.py` 与 `candidate/api.py`。本次仅后端单文件变更，无前端静态变更、无数据库迁移，未改写项目数据与 H3 队列。
- 后端：核对生产 `src/apps/comic_gen/api.py` 基线 SHA-256 `1c7879ab…` 与 `71a34e0` 父提交一致后备份并原子替换，保留 `root:root 600`；部署后 SHA-256 `c17d0df3…` 与候选一致。
- 生产验证：缓存命中的 `POST /voice/preview`（`male-qn-qingse`）返回 `{"url":"cache/voice_preview/250c3f2fe066628ac09d26a427e93e95.mp3?v=2","cached":true}`，未触发供应商合成；带 `?v=2` 的音频经生产 nginx 读回 HTTP 200、`Content-Type: audio/mpeg`、104,244 字节、`Cache-Control: public, max-age=86400`；缺失音频返回 HTTP 404 且 `Cache-Control: no-store`，浏览器不再缓存错误响应。该新 URL 可绕过此前已缓存的旧无参数 404。
- 重启与读回：`lumenx.service` MainPID `877189`→`877791`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；`/health` 正常（`studio_projects=26`），OpenAPI 334 条路径，重启后 journal 无 traceback/exception/error。
- 验证边界：仅验证缓存命中预览接口、媒体响应头与公开读回，未调用真实供应商或产生扣费。
- 回滚方式：将 `backend-before/api.py` 原子恢复至 `/www/server/lumenx-backend/src/apps/comic_gen/api.py`（保留 `root:root 600`）并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 Studio 旧生图入口 MiniMax 个人凭证支持

- 分支和基线为 `feature/skill-runtime-production` / `705204d` 工作树。责任文件：`src/apps/comic_gen/api.py`、`src/apps/comic_gen/assets.py`、`src/apps/comic_gen/storyboard.py`、`src/models/minimax_image.py`、`tests/test_minimax_image_byok_legacy.py`、`PRODUCT-CONTRACT.md` 与测试矩阵。
- 问题：用户在角色生图工作台选择 MiniMax 模型并切换到个人凭证模式后，提示「此生图入口不支持个人凭证，请使用支持个人凭证的入口或手动切换算力来源。」旧单资产/批量/分镜生图入口统一拒绝 BYOK，但 MiniMax 适配器已支持请求级个人凭证，导致 MiniMax 个人凭证无法在旧入口生图。
- 实现：将旧生图入口的 BYOK 守卫改为按实际有效模型校验：仅当所有将使用的图像模型均路由到 MiniMax 且请求绑定了有效 MiniMax 个人凭证时允许使用个人凭证；其余模型、缺失或供应商不匹配凭证、独立 Series 的 DashScope/Wan 派生路径继续以原 422 语义拒绝。`MinimaxImageModel` 在 BYOK 模式下只读取绑定个人凭证，缺少时不回退 `MINIMAX_API_KEY` 或实例默认 Key；平台积分模式计费与调用行为保持不变。
- 验证：后端隔离回归 490 项通过（`test_minimax_image_byok_legacy.py`、`test_minimax_image.py`、`test_platform_minimax_billing.py`、`test_studio_gpt_reference_sheet_core.py`、`test_storyboard_image_*`、`test_asset_image_*`、`test_asset_generation_*`、`test_studio_core_image_*`、`test_studio_scene_prop_api.py`、`test_legacy_generation_contracts.py`、`test_media_access_boundary.py`）；`git diff --check` 通过。测试使用假 HTTP 传输与临时 SQLite，不调用真实供应商，不产生扣费。本次修复待提交/部署生产。

## 2026-12-20 Studio 旧生图入口 MiniMax 个人凭证支持生产部署

- 部署提交：`8f87d77`（`feature/skill-runtime-production`，`fix: 支持旧生图入口使用 MiniMax 个人凭证`）。发布目录 `/www/server/yingban-minimax-legacy-byok-release-20261220T122629Z`，包含四个原后端文件 `backend-before/` 与 `candidate/`。本次仅后端四个 Python 文件变更，无前端静态变更、无数据库迁移，未改写项目数据与 H3 队列。
- 后端：核对生产基线 SHA-256（`api.py c17d0df3…`、`assets.py 85669b5a…`、`storyboard.py 40f466c4…`、`minimax_image.py 6b086f05…`）与 `8f87d77` 父提交一致后备份并原子替换，保留原属主/权限（`api.py` root:root 600，其余 501:20 644）；部署后 SHA-256 分别为 `a96c461c…`、`6bcc8bf9…`、`b182e148…`、`e78fd995…`，与候选一致。
- 重启与读回：`lumenx.service` MainPID `877791`→`878117`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 返回 200（`studio_projects=26`），OpenAPI 334 条路径，重启后 journal 无 error/traceback/exception。
- 验证边界：已确认部署文件哈希、权限、服务健康与公开读回；未登录生产写入，未调用真实供应商或产生扣费。
- 回滚方式：将 `backend-before/` 四个后端文件原子恢复至 `/www/server/lumenx-backend` 对应路径并保持原属主/权限，重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 Studio 五步工作流模型手动选择生产部署

- 部署提交：`6fe0bdc`（`feature/skill-runtime-production`，`feat: 支持五步工作流手动选择模型`；基线 `8f87d77`）。责任文件：`src/apps/comic_gen/models.py`、`src/apps/comic_gen/api.py`、`src/apps/comic_gen/pipeline.py`、`src/apps/comic_gen/llm.py`、前端 `src/components/shared/StepModelSelect.tsx`、`src/lib/stepModelSettings.ts`、`src/lib/llmModels.ts`、`ScriptProcessor.tsx`、`ArtDirection.tsx`、`Cast.tsx`、`StoryboardR2V.tsx`、`src/lib/api.ts`、`src/store/projectStore.ts`、中英文消息、相关后端/前端测试，以及 `PRODUCT-CONTRACT.md` 与本矩阵。发布目录 `/www/server/yingban-step-model-release-20261220T125609Z`，包含 `backend-before/` 四个后端文件、`candidate/` 候选包、`static-before.tar.gz` 全量静态备份、`static-candidate/`、SQLite 在线备份 `platform.db.before`（987,136 字节）与 `h3-scheduler.sqlite3.before`（28,672 字节）。未执行数据库迁移，未改写项目数据与 H3 队列。
- 实现：步骤 1 页头手动选择 `analysis_model`（切换前先保存未提交剧本草稿）；步骤 2 选择 `style_model`，后端风格分析路由按已提交分集→系列配置解析并透传显式模型（保存推进版本后按原艺术指导未变重基草稿）；步骤 3 选择项目默认 `t2i_model`；步骤 4 选择 `storyboard_model`、`i2i_model` 与当前工作流的 `r2v_model`/`i2v_model`，分镜生成/精修/润色读取 `storyboard_model` 并在依赖签名中包含该值；步骤 5 成片合成没有 AI 模型选择，未添加虚假选择器。所有步骤选择均通过写回执与项目读回验证后更新显示，保存失败或读回值不一致会提示且不伪报成功。显式 LLM 模型在缺失对应供应商凭证时返回可操作说明且不调用供应商。
- 回归验证：后端隔离回归 284 项通过（`test_committed_api_reads.py`、`test_setting_commands.py`、`test_long_project_commands.py`、`test_frame_refinement_commands.py`、`test_storyboard_processor_errors.py`）；前端 UI 回归 10 个文件 185 项通过（含新增 `StepModelSelection.spec.tsx`、`StoryboardR2VStepModels.spec.tsx` 与既有剧本/风格/分镜/素材/成片/设置读回用例）；`tsc --noEmit` 通过。测试使用替身与临时存储，不调用真实 LLM/图像/视频供应商，不产生扣费。
- 前端部署：在 `6fe0bdc` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件，清理候选中的 AppleDouble 后同步至 `/www/wwwroot/yingban.renban.net`，保持 `501:wheel` 属主与 `755`/`644` 权限。`index.html`（11,613 字节）SHA-256 `4f9671b3…`；含步骤选择器的 `/_next/static/chunks/6458.675365aa4c41a96d.js`（849,207 字节）SHA-256 `f5cf66c8…`，含模型文案的 `/_next/static/chunks/app/layout-efb7d2f670c6041c.js`（322,291 字节）SHA-256 `3430cbd8…`；本地、生产文件与公网 `/static/` 读回哈希一致且返回 200，站点 93 个文件、无 `._*`、无错误属主。
- 后端部署：核对生产四个后端文件 SHA-256 与 `8f87d77` 一致后原子替换并保留原属主/权限（`api.py` root:root 600、`llm.py`/`models.py` 501:games 644、`pipeline.py` root:root 600）；部署后 SHA-256 为 `api.py 6ed9608c…`、`llm.py a1b32b5a…`、`models.py 3a38391a…`、`pipeline.py ed339602…`，与候选一致。
- 重启与读回：`lumenx.service` MainPID `878117`→`878766`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 返回 200（`studio_projects=26`），OpenAPI 334 条路径且 `PromptConfig`/`UpdatePromptConfigRequest` 均包含 `style_model` 与 `storyboard_model`，重启后 journal 无 error/traceback/exception；`platform.db` 43 张表、H3 调度库 `batches` 仍为 12 行。
- 回滚方式：将 `backend-before/` 四个后端文件原子恢复至 `/www/server/lumenx-backend/src/apps/comic_gen/` 并保持原属主/权限，将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net`（`501:wheel`、清理 `._*`）并重启 `lumenx.service`；本次未触发回滚。
- 验证边界：已确认部署文件/静态哈希、权限、服务健康、OpenAPI 字段与公开读回；未登录生产写入，未调用真实供应商或产生扣费。

## 2026-12-20 分镜创作步骤模型选择框灰显修复

- 分支和基线为 `feature/skill-runtime-production` / `71a5032` 工作树。责任文件：`frontend/src/components/modules/StoryboardR2V.tsx`、`frontend/src/components/shared/StepModelSelect.tsx`、`frontend/src/components/modules/__tests__/StoryboardR2VStepModels.spec.tsx` 与本矩阵。
- 问题：用户反馈分镜创作步骤页头模型选择框呈灰色不可用。步骤 4 的 `stepModelDisabled` 额外绑定了未保存帧编辑、生成/细化进度、分镜图片/视频任务在途等宽泛条件，任一条件成立都会让三个选择器整体灰显；共享选择器也缺少明确的下拉标识。
- 修复：分镜页头模型选择器仅保留项目未加载、结构命令处理中或保存读回待确认时禁用；选择模型前先刷出尚未发出的帧编辑（工作台、提示词、结构化字段待保存队列），若刷出失败或仍有保留草稿则中止并提示，避免保存模型配置推进项目版本后与帧编辑冲突。共享 `StepModelSelect` 增加主色边框、悬停态与下拉箭头。既有结构操作仍需等待在途任务结束的规则保持不变。
- 验证：前端 UI 回归 12 个文件 262 项通过（含新增在途任务下三个分镜模型选择器保持可用、未保存帧编辑先于模型保存刷出的用例）；`tsc --noEmit` 通过。测试使用 API 替身与本地组件渲染，不调用真实供应商，不产生扣费。本次修复随后完成生产部署（见下节）。

## 2026-12-20 分镜创作步骤模型选择框灰显修复生产部署

- 部署提交：`fc46186`（`feature/skill-runtime-production`，`fix: 修复分镜步骤模型选择器灰显不可用`；基线 `71a5032`）。发布目录 `/www/server/yingban-storyboard-selector-fix-release-20261220T131215Z`，包含 `static-before.tar.gz` 全量静态备份、`static-candidate/` 候选静态与 SQLite 在线备份 `platform.db.before`（987,136 字节）、`h3-scheduler.sqlite3.before`（28,672 字节）。本次仅前端静态与文档变更，无后端变更、无数据库迁移、未重启 `lumenx.service`。
- 前端部署：在 `fc46186` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件，清理候选 AppleDouble 后同步至 `/www/wwwroot/yingban.renban.net`，保持 `501:wheel` 属主与 `755`/`644` 权限，站点 93 个文件、无 `._*`、无错误属主。`index.html`（11,613 字节）SHA-256 `f7ae7ef1…`；含分镜模型选择器修复与待保存编辑刷出逻辑的 `/_next/static/chunks/6458.227c8b91215288c3.js`（850,147 字节）SHA-256 `0de8c2fe…`；布局 chunk `/_next/static/chunks/app/layout-efb7d2f670c6041c.js`（322,291 字节）SHA-256 `3430cbd8…`。本地、生产文件与 `https://yingban.dajilin.net/static/`、`http://yingban.renban.net/static/` 公网读回哈希一致且返回 200。
- 读回：`lumenx.service` MainPID 保持 `878766`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；`/health` 返回 200。部署前已备份运行库并完成文件哈希与权限核对，未改写项目数据与 H3 队列。
- 回滚方式：将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net`（`501:wheel`、清理 `._*`）即可；本次未触发回滚。
- 验证边界：已确认部署文件哈希、权限、服务状态与两域名公开读回；未登录生产写入，未调用真实供应商或产生扣费。

## 2026-12-20 H3 个人入口实例筛选原因提示

- 分支和基线为 `feature/skill-runtime-production` / `a6d5378` 工作树。责任文件：`src/apps/comic_gen/api.py`、`tests/test_xiangongyun_staging_admission.py`、`docs/1-api-reference/xiangongyun-h3.md` 与本矩阵。
- 问题：用户在分镜创作点击「前往 H3 48G 批次」时显示 `个人仙宫云账号没有符合机房、镜像和硬件要求的已关机实例`，无法判断是未准备实例、镜像不匹配还是实例被其他入口保留。只读核对生产个人仙宫云绑定发现账号有 4 台浙江一区已关机单卡 RTX 4090 D 48G 实例：3 台镜像不是预装 H3 镜像 `4750495f-12bf-4bd7-93f4-f05b20dcbb77`，唯一镜像匹配的实例被正式/灰度入口保留。
- 修复：个人 H3 48G 状态检查在筛选时分别统计镜像匹配但被正式/灰度入口保留的实例数、镜像不匹配数；个人入口阻塞提示改为给出对应原因和数量，并提示准备使用预装镜像的关机实例。实例筛选、保留隔离、库存校验、准入与提交行为不变。
- 验证：后端隔离回归 `tests/test_xiangongyun_staging_admission.py` 54 项通过（含新增保留实例与镜像不匹配诊断用例）；`python3 docs/agents/tools/check_lumenx_refactor_docs.py` 通过。测试使用假供应商与临时队列，不调用真实供应商，不启动实例，不产生扣费。本次改动待部署生产。

## 2026-12-20 H3 个人入口实例筛选原因提示生产部署

- 部署提交：`1de74ca`（`feature/skill-runtime-production`，`fix: 明确 H3 个人入口实例阻塞原因`）。发布目录 `/www/server/yingban-h3-personal-diagnostic-release-20261220T132536Z`，包含 `backend-before/api.py`、`candidate/api.py` 与 SQLite 在线备份 `platform.db.before`（987,136 字节）、`h3-scheduler.sqlite3.before`（28,672 字节）。本次仅后端单文件与文档变更，无前端静态变更、无数据库迁移，未改写项目数据与 H3 队列。
- 后端：核对生产 `src/apps/comic_gen/api.py` 基线 SHA-256 `6ed9608c…` 与 `1de74ca` 父提交 `a6d5378` 一致后备份并原子替换，保留 `root:root 600`；部署后 SHA-256 `3720520e…`（410,923 字节）与本地候选一致。
- 重启与读回：`lumenx.service` MainPID `878766`→`879557`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 返回 200（`studio_projects=26`），OpenAPI 334 条路径，`platform.db` 43 张表、H3 调度库 `batches` 仍为 12 行；重启后 journal 无 error/traceback/exception；站点 `/` 返回 302（登录跳转），静态资源未变更。
- 验证边界：已确认部署文件哈希、权限、服务健康、公开读回与数据计数；未登录生产写入，未重新扫描用户实例，未调用真实供应商或产生扣费。用户刷新页面后，原有个人 H3 48G 状态轮询会显示新版诊断提示。
- 回滚方式：将 `backend-before/api.py` 原子恢复至 `/www/server/lumenx-backend/src/apps/comic_gen/api.py`（保留 `root:root 600`）并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 H3 个人入口确认创建实例（方案 A）

- 分支和基线为 `feature/skill-runtime-production` 工作树。责任文件：`src/models/xiangongyun_manager.py`、`src/apps/comic_gen/xiangongyun_scheduler.py`、`src/apps/comic_gen/api.py`、`frontend/src/lib/api.ts`、`frontend/src/components/modules/storyboard-r2v/XiangongyunBatchBar.tsx`、`tests/test_xiangongyun_manager.py`、`tests/test_xiangongyun_staging_admission.py`、`frontend/src/components/modules/__tests__/XiangongyunBatchDuration.spec.tsx`、H3 API 文档与本矩阵。
- 问题：个人 H3 48G 正式入口原先只接受已有合规关机实例，新注册用户没有实例时始终被阻塞，无法完成首次视频生成。
- 实现：状态接口在无可用实例时返回 `capability.personal_provisioning` 只读报价（GPU、镜像、机房、小时价、余额），开放机房库存且余额至少覆盖 1 小时费用时才可创建；调度台展示费用并强制用户勾选确认；提交支持 `formal_mode: "personal"` + `auto_provision: true` + 幂等键，后端按账号/项目/幂等键持久化 `provisions` 记录、生成确定性实例名，确认后调用供应商部署接口创建实例并复用既有开机、推理、写回和自动释放流程。已有合规实例优先复用；结果未知时按实例名只读核对，不重放创建请求，再次提交返回待确认提示。预览支持 `auto_provision` 且仍保持只读。
- 验证：后端隔离回归四套 157 项通过（`tests/test_xiangongyun_staging_admission.py` 61 项、`tests/test_xiangongyun_manager.py` 69 项、`tests/test_xiangongyun_comfyui.py`、`tests/test_xiangongyun_scheduler.py`）；前端 `XiangongyunBatchDuration.spec.tsx` 21 项通过；`tsc --noEmit` 通过。测试使用假供应商、假部署/临时 SQLite 和合成素材，不调用真实供应商、不创建真实实例、不产生扣费。提交 `cafb18f` 后已生产部署，见下节。

## 2026-12-20 H3 个人入口确认创建实例生产部署

- 部署提交：`cafb18f`（`feature/skill-runtime-production`，`feat: 支持 H3 个人入口确认创建实例`；基线 `051371e`）。发布目录 `/www/server/yingban-h3-personal-provision-release-20261220T135037Z`，包含三个后端文件 `backend-before/` 与 `candidate/`、`static-before.tar.gz`（44,955,990 字节）、`static-candidate/`（93 个文件），以及 SQLite 在线备份 `platform.db.before`（987,136 字节）与 `h3-scheduler.sqlite3.before`（28,672 字节）。无数据库迁移，未改写项目数据与 H3 队列。
- 后端：核对生产三个文件 SHA-256 与 `051371e` 基线一致后备份并原子替换，保留原属主/权限（均为 `root:root 600`）；部署后 SHA-256：`api.py d47837f1…`、`xiangongyun_scheduler.py b7440378…`、`xiangongyun_manager.py b37230f4…`，均与本地候选一致。H3 调度库启动后包含 `batches` 与新增 `provisions` 表，原 `batches` 仍为 12 行且无在途批次；`platform.db` 43 张表。
- 前端静态：在 `cafb18f` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件，同步至 `/www/wwwroot/yingban.renban.net` 并保持 `501:wheel`、清理 AppleDouble；站点 93 个文件、无 `._*`。`index.html`（11,613 字节）SHA-256 `c0881ec1…`，包含实例创建确认文案与 `auto_provision` 的 chunk `/_next/static/chunks/6458.81baa7c80f75607d.js`（851,575 字节）SHA-256 `db8c0094…`，本地、生产文件与 `https://yingban.dajilin.net/static/` 公网读回哈希一致且返回 200。
- 重启与读回：`lumenx.service` MainPID `879557`→`880047`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机 `/health` 与 `https://yingban.dajilin.net/health` 返回 200（`studio_projects=26`），OpenAPI 334 条路径且 `XiangongyunBatchGenerateRequest`、`XiangongyunBatchPreviewRequest` 均包含 `auto_provision`；重启后 journal 无 error/traceback/exception。
- 验证边界：已确认部署文件/静态哈希、权限、服务健康、OpenAPI 字段、队列表结构与公开读回；未登录生产写入，未调用真实供应商部署或生成接口，未创建真实实例、未开机、未产生扣费。H3 个人入口自动创建仍需后续按需真机验收。
- 回滚方式：将 `backend-before/` 三个后端文件原子恢复至 `/www/server/lumenx-backend` 对应路径（保留 `root:root 600`），将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net`（`501:wheel`、清理 `._*`）并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 H3 分镜参考图无法选择修复

- 分支和基线为 `feature/skill-runtime-production` 工作树。责任文件：`frontend/src/components/modules/StoryboardR2V.tsx`、`frontend/src/components/modules/storyboard-r2v/XiangongyunBatchBar.tsx`、`frontend/src/components/modules/storyboard-r2v/shot-panel/T2ISubsection.tsx`、`frontend/src/components/modules/storyboard-r2v/shot-panel/ShotReferenceImages.tsx`（新增）、`frontend/messages/zh.json`、`frontend/messages/en.json`、`src/apps/comic_gen/api.py`、`frontend/src/components/modules/__tests__/StoryboardR2VSubmit.spec.tsx` 与 H3 API 文档/测试矩阵。
- 问题：用户截图中 H3 48G 批次提交按钮因「参考图 0 张」禁用。该镜头引用的角色尚未生成资产图，直接 R2V 镜头展开面板又没有参考图上传入口，用户无法在界面补齐每镜必需的参考图；同时批次栏解析参考图时始终走提示词标签解析，忽略镜头已显式保存的参考图。
- 修复：抽离共享 `ShotReferenceImages` 控件并在直接 R2V 镜头展开面板提供上传、移除与 H3 专属提示；上传后以 `local_url` 保存到帧 `reference_image_urls`。H3 批次栏与前端解析优先使用已保存的显式参考图，无显式参考图时才回退提示词标签解析；后端保持显式参考图优先并更新 `reference_required` 提示文案，引导在分镜卡片添加并保存参考图。
- 验证：后端隔离四套 157 项通过；前端 `StoryboardR2VSubmit.spec.tsx` 58 项、`T2IReferenceImages.spec.tsx` 2 项、`XiangongyunBatchDuration.spec.tsx` 21 项共 81 项通过；`tsc --noEmit`、文档检查与 `git diff --check` 通过。测试使用假上传与假供应商，不创建真实实例、不调用真实生成或产生扣费。提交 `3e05b81` 后已生产部署，见下节。

## 2026-12-20 H3 分镜参考图无法选择修复生产部署

- 部署提交：`3e05b81`（`feature/skill-runtime-production`，`fix: 支持 H3 分镜添加和优先使用已保存参考图`；基线 `92da9ff`）。发布目录 `/www/server/yingban-h3-reference-release-20261220T143136Z`，包含 `backend-before/api.py`（419,742 字节）、`candidate/api.py`、`static-before.tar.gz`（44,955,646 字节）、`static-candidate/`（93 个文件），以及 SQLite 在线备份 `platform.db.before`（987,136 字节）与 `h3-scheduler.sqlite3.before`（36,864 字节）。无数据库迁移，未改写项目数据与 H3 队列。
- 后端：核对生产 `src/apps/comic_gen/api.py` 基线 SHA-256 `d47837f1…` 与 `92da9ff` 一致后备份并原子替换，保持 `root:root 600`；部署后 SHA-256 `9f7ca667…`（419,790 字节）与本地候选一致。
- 前端静态：在 `3e05b81` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件，清理候选中的 `._*`/`.DS_Store` 后同步至 `/www/wwwroot/yingban.renban.net`，保持 `501:wheel`、目录 `755`/文件 `644`；站点 93 个文件、无 `._*`。`index.html`（11,613 字节）SHA-256 `ebc6962e…`；包含 H3 参考图文案的 `/_next/static/chunks/app/layout-57b97847afbe5d1d.js`（322,522 字节）SHA-256 `4f27807a…`。本地、生产文件与 `https://yingban.dajilin.net/static/` 公网读回哈希一致且返回 200。
- 重启与读回：`lumenx.service` MainPID `880047`→`880716`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机 `/health` 与 `https://yingban.dajilin.net/health` 返回 200，OpenAPI 334 条路径；`platform.db` 43 张表、H3 调度库 `batches` 仍为 12 行；重启后 journal 无 error/traceback/exception。
- 验证边界：已确认部署文件/静态哈希、权限、服务健康、OpenAPI 与数据计数及两域名公开读回；未登录生产写入，未调用真实上传、供应商或生成接口，未创建实例、未开机、未产生扣费。用户刷新页面后可在直接 R2V 镜头展开面板上传并保存参考图。
- 回滚方式：将 `backend-before/api.py` 原子恢复至 `/www/server/lumenx-backend/src/apps/comic_gen/api.py`（保留 `root:root 600`），将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net`（`501:wheel`、清理 `._*`）并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 H3 参考图入口可见性与 DashScope 欠费提示修复

- 分支和基线为 `feature/skill-runtime-production` / `1fabb81` 工作树。责任文件：`frontend/src/components/modules/storyboard-r2v/ShotCard.tsx`、`frontend/src/components/modules/StoryboardR2V.tsx`、`frontend/src/components/modules/__tests__/StoryboardR2VSubmit.spec.tsx`、`frontend/src/components/modules/__tests__/ShotCardGenerationFeedback.spec.tsx`、`src/apps/comic_gen/api.py`、`tests/test_api_key_verification.py` 与 H3 API 文档/测试矩阵。
- 线上诊断：截图中的用户浏览器仍在使用部署前的旧前端包。生产访问日志显示该浏览器最后一次加载页面与旧 `layout-efb7d2f670c6041c.js` 在 21:00/22:16，本分支 22:32 部署后只出现 `wait` 状态轮询及 23:04 的 `batch_preview` 请求（后端新提示已生效），未加载新 `layout-57b97847afbe5d1d.js`；截图右下角「验证异常：Error code: 400 ... overdue-payment」来自 19:11 设置页 `POST /config/test-key` 的粘性错误 Toast，不是参考图上传或 H3 接口报错。
- 修复：把直接 R2V 的参考图上传/移除控件从折叠工作台下移到 `ShotCard` 编辑区（提示词与资产标签下方、操作栏上方），展开镜头即可直接看到「H3 参考图」和「添加参考图」；`POST /config/test-key` 对 DashScope `Access denied`／`overdue-payment` 返回账户欠费或余额不足的可操作说明，不再只显示原始英文报错。
- 验证：后端 `tests/test_api_key_verification.py` 11 项通过；前端 `StoryboardR2VSubmit.spec.tsx` 58 项、`ShotCardGenerationFeedback.spec.tsx` 6 项、`T2IReferenceImages.spec.tsx` 2 项、`XiangongyunBatchDuration.spec.tsx` 21 项共 87 项通过；`tsc --noEmit`、文档检查与 `git diff --check` 通过。使用假 OpenAI 客户端、假上传与临时数据，未调用真实供应商或产生扣费。提交 `d709037` 后已生产部署，见下节。

## 2026-12-20 H3 参考图入口可见性与 DashScope 欠费提示修复生产部署

- 部署提交：`d709037`（`feature/skill-runtime-production`，`fix: 将 H3 参考图上传移入分镜卡片编辑区并明确欠费提示`；基线 `1fabb81`）。发布目录 `/www/server/yingban-h3-reference-visible-release-20261220T151119Z`，包含 `backend-before/api.py`（419,790 字节）、`candidate/api.py`、`static-before.tar.gz`（44,959,177 字节）、`static-candidate/`（93 个文件），以及 SQLite 在线备份 `platform.db.before`（987,136 字节）与 `h3-scheduler.sqlite3.before`（36,864 字节）。无数据库迁移，未改写项目数据与 H3 队列。
- 后端：核对生产 `src/apps/comic_gen/api.py` 基线 SHA-256 `9f7ca667…` 与 `1fabb81` 一致后备份并原子替换，保持 `root:root 600`；部署后 SHA-256 `712fb41a…`（420,368 字节）与本地候选一致。
- 前端静态：在 `d709037` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件，清理候选中的 `._*`/`.DS_Store` 后同步至 `/www/wwwroot/yingban.renban.net`，保持 `501:wheel`、目录 `755`/文件 `644`；站点 93 个文件、无 `._*`。`index.html`（11,613 字节）SHA-256 `e6043cd4…`；包含编辑区参考图槽位的 `/_next/static/chunks/7885.198acd0807b3c0bc.js`（852,304 字节）SHA-256 `56acca5f…`。本地、生产文件与 `https://yingban.dajilin.net/static/` 公网读回哈希一致且返回 200。
- 重启与读回：`lumenx.service` MainPID `880716`→`881394`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机 `/health` 返回 200，OpenAPI 334 条路径；`platform.db` 43 张表、H3 调度库 `batches` 仍为 12 行；重启后 journal 无 error/traceback/exception。
- 验证边界：已确认部署文件/静态哈希、权限、服务健康、OpenAPI 与数据计数及公网读回；未登录生产写入，未调用真实上传、供应商或生成接口，未创建实例、未开机、未产生扣费。用户需重新加载页面获取新前端；DashScope 欠费提示仅用于设置页密钥测试，平台阿里云百炼账户仍需充值或更换有效 Key 才能恢复文本模型调用。
- 回滚方式：将 `backend-before/api.py` 原子恢复至 `/www/server/lumenx-backend/src/apps/comic_gen/api.py`（保留 `root:root 600`），将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net`（`501:wheel`、清理 `._*`）并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 H3 个人入口创建实例部署请求字段修复

- 分支和基线为 `feature/skill-runtime-production` / `1a1ad26` 工作树。责任文件：`src/models/xiangongyun_manager.py`、`tests/test_xiangongyun_manager.py` 与本矩阵。
- 线上诊断：用户在 H3 参考图保存成功后点击提交，`POST /xiangongyun/batch_generate` 返回 422，页面提示 `仙宫云创建实例拒绝: 最少需要部署1张GPU`。本次请求被供应商直接拒绝，未创建实例、未开机、未产生 GPU 费用。
- 根因：`XiangongyunClient.deploy_instance` 仍使用旧字段 `gpu_used: 1` 与 `image_id`，仙宫云当前 `/open/instance/deploy` 参数表要求 `gpu_count: 1`、`image`，并要求 `storage`、`storage_mount_path`、`system_disk_expand`、`system_disk_expand_size`；服务端未读到 GPU 数量，因此报至少部署 1 张 GPU。
- 修复：按仙宫云官方 API Playground 当前部署参数表重写请求体：`gpu_model`、`gpu_count: 1`、`data_center_id`、`image`（映射原 `image_id`）、`image_type: "community"`、`storage: false`、`storage_mount_path: "/root/cloud"`、`system_disk_expand: false`、`system_disk_expand_size: 0`、`name`。方法签名、实例名确定性、幂等与不确定结果处理不变。
- 验证：后端隔离回归 `tests/test_xiangongyun_manager.py` 与 `tests/test_xiangongyun_staging_admission.py` 共 130 项通过（部署请求测试改为校验完整官方字段）；使用假 HTTP 回执与临时队列，不调用真实供应商、不创建实例、不产生扣费。本次改动随后已生产部署，见下节。

## 2026-12-20 H3 个人入口创建实例部署请求字段修复生产部署

- 部署提交：`cff5fb5`（`feature/skill-runtime-production`，`fix: 修正仙宫云 H3 实例部署请求字段`；基线 `1a1ad26`）。发布目录 `/www/server/yingban-h3-deploy-fields-release-20261220T152950Z`，包含 `backend-before/xiangongyun_manager.py`、`candidate/xiangongyun_manager.py`，以及 SQLite 在线备份 `platform.db.before`、`h3-scheduler.sqlite3.before`。本次仅后端单文件与文档变更，无前端静态变更、无数据库迁移，未改写项目数据与 H3 队列。
- 后端：核对生产 `src/models/xiangongyun_manager.py` 基线 SHA-256 `b37230f4…`（33,809 字节）与 `1a1ad26` 一致后备份并原子替换，保持 `root:root 600`；部署后 SHA-256 `1447fa36…`（33,969 字节）与本地候选一致。
- 重启与读回：`lumenx.service` MainPID `881394`→`881890`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机 `/health` 与 `https://yingban.dajilin.net/health` 返回 200；OpenAPI 334 条路径，`platform.db` 43 张表、H3 调度库 `batches` 仍为 12 行；重启后 journal 无 error/traceback/exception。
- 验证边界：已确认部署文件哈希、权限、服务健康、公开读回与数据计数；未代替用户调用真实供应商部署接口，未创建真实实例、未开机、未产生扣费。部署后用户重新点击提交即可验证真实创建实例链路。
- 回滚方式：将 `backend-before/xiangongyun_manager.py` 原子恢复至 `/www/server/lumenx-backend/src/models/xiangongyun_manager.py`（保留 `root:root 600`）并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-20 H3 个人入口创建实例镜像费与余额门禁修复

- 分支和基线为 `feature/skill-runtime-production` / `4fe0217` 工作树。责任文件：`src/models/xiangongyun_manager.py`、`src/apps/comic_gen/api.py`、`frontend/src/lib/api.ts`、`frontend/src/components/modules/storyboard-r2v/XiangongyunBatchBar.tsx`、相关后端/前端测试与 H3 API 文档/测试矩阵。
- 线上诊断：部署请求字段修复后，用户再次提交进入供应商创建实例流程，`POST /projects/.../xiangongyun/batch_generate` 仍返回 422，供应商提示 `仙宫云创建实例拒绝: 账户余额不足`。只读查询用户绑定仙宫云账户确认余额 ¥3.39353297；RTX 4090 D 48G ¥3.29/小时；H3 社区镜像「Pinngoo H3 真人电影感 采样+高清化」镜像费 ¥0.40/小时；合计 ¥3.69/小时，余额确实不足以覆盖 1 小时合计费用。
- 根因：个人创建报价仅取 GPU 单价，未计入社区镜像费，余额预检按 ¥3.29 放行，界面也只展示 ¥3.29/小时，导致用户误以为 ¥3.39 足够。
- 修复：`XiangongyunClient.get_image_price_per_hour` 读取 `/open/image/{id}` 的镜像小时费；个人创建报价返回 `gpu_price_per_hour`、`image_price_per_hour` 与合计 `price_per_hour`，余额门禁与提示均按 GPU + 镜像合计计算，并在读取失败时安全阻塞；调度台显示合计价及 GPU/镜像明细。
- 验证：后端隔离回归 `test_xiangongyun_manager.py`、`test_xiangongyun_staging_admission.py` 共 131 项通过，相关 `test_studio_phase1_integration.py`、`test_xiangongyun_h3.py`、`test_xiangongyun_scheduler.py` 共 32 项通过；前端 `XiangongyunBatchDuration.spec.tsx` 21 项通过；`tsc --noEmit`、`git diff --check` 通过。测试使用假 HTTP 回执、假供应商与临时队列，不调用真实部署接口、不创建实例、不产生扣费。本次改动随后已提交并生产部署，见下节。

## 2026-12-20 H3 个人入口创建实例镜像费与余额门禁修复生产部署

- 部署提交：`1cbe18d`（`feature/skill-runtime-production`，`fix: 将 H3 社区镜像费计入创建报价与余额门禁`；基线 `4fe0217`）。发布目录 `/www/server/yingban-h3-image-fee-release-20261220T153726Z`，包含 `backend-before/api.py`、`backend-before/xiangongyun_manager.py`、`candidate/`、`static-before.tar.gz`、`static-candidate/`（93 个文件），以及 SQLite 在线备份 `platform.db.before`、`h3-scheduler.sqlite3.before`。无数据库迁移，未改写项目数据与 H3 队列。
- 后端：核对生产两个文件 SHA-256（`api.py 712fb41a…`、`xiangongyun_manager.py 1447fa36…`）与 `4fe0217` 一致后备份并原子替换，保持 `root:root 600`；部署后 SHA-256 为 `api.py 6975d839…`（421,278 字节）、`xiangongyun_manager.py a7362390…`（35,474 字节），均与本地候选一致。
- 前端静态：在 `1cbe18d` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件，清理 AppleDouble 后同步至 `/www/wwwroot/yingban.renban.net`，保持 `501:wheel`、目录 `755`/文件 `644`；站点 93 个文件、无 `._*`。`index.html`（11,613 字节）SHA-256 `946c49fe…`；含合计价与 GPU/镜像明细的 `/_next/static/chunks/7885.77a296bbddfa8f44.js`（852,509 字节）SHA-256 `62bbf4ff…`。本地、生产文件与公网 `https://yingban.dajilin.net/static/` 读回哈希一致，新 chunk 返回 200，旧 chunk `7885.198acd0807b3c0bc.js` 返回 404。
- 重启与读回：`lumenx.service` MainPID `881890`→`882267`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 返回 200；OpenAPI 334 条路径，`platform.db` 43 张表、H3 调度库 `batches` 仍为 12 行；重启后 journal 无 error/traceback/exception。
- 验证边界：已确认部署文件/静态哈希、权限、服务健康、公开读回与数据计数；未代替用户调用真实供应商部署接口，未创建实例、未开机、未产生扣费。用户需重新加载页面获取新前端；仙宫云账户仍需充值到至少覆盖 1 小时 GPU + 镜像合计费用（当前账户 ¥3.39，合计约 ¥3.69/小时）后再提交。
- 回滚方式：将 `backend-before/api.py` 与 `backend-before/xiangongyun_manager.py` 原子恢复至 `/www/server/lumenx-backend` 对应路径（保留 `root:root 600`），将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net`（`501:wheel`、清理 `._*`）并重启 `lumenx.service`；本次未触发回滚。

## 2026-12-21 H3 自动创建实例异步启动竞态修复

- 分支 `feature/skill-runtime-production`，部署提交 `63c5d78`（`fix: 处理 H3 自动创建实例异步启动竞态`；基线 `86ec187`）。责任文件：`src/models/xiangongyun_manager.py`、`src/apps/comic_gen/api.py`、`src/apps/comic_gen/xiangongyun_scheduler.py`、`tests/test_xiangongyun_manager.py`、`tests/test_xiangongyun_staging_admission.py`、H3 API 文档与测试矩阵。
- 问题：仙宫云部署接口为异步返回且会自动启动新实例；原逻辑在 `deploy_instance` 返回后立即执行接纳 `preflight`，新建实例仍处 `deploying` 等过渡状态时被 `formal_48g_preflight` 以 `H3 48 GB 要求浙江一区原单卡实例已关机` 拒绝，约 16 秒后实例转为 `running` 并开始计费，但批次未进入队列，且不同幂等键重试可能再次部署。
- 实现：新增 `is_formal_48g_starting_instance` 识别 `booting/starting/deploying/creating` 过渡态，要求机房匹配且已知型号/卡数不冲突；自动创建接纳在确认实例 ID 与镜像后允许启动过渡态入队，复用筛选也包含启动中实例以避免重复部署；调度器对个人正式批次启动过渡态不调用开机、不提交生成，保持排队等待至 `running` 后再执行严格规格复核并进入既有 ComfyUI 推理/写回/释放流程，启动失败或超过就绪上限时走既有失败与自动释放收尾。
- 验证：H3 后端相关五套测试共 186 项通过（`tests/test_xiangongyun_manager.py`、`tests/test_xiangongyun_scheduler.py`、`tests/test_xiangongyun_comfyui.py`、`tests/test_xiangongyun_staging_admission.py`、`tests/test_xiangongyun_h3.py`）；文档检查与 `git diff --check` 通过。测试使用假供应商与临时队列，不调用真实部署或关机接口，不创建实例或产生扣费。本次改动随后已生产部署，见下节。

## 2026-12-21 H3 自动创建实例异步启动竞态修复生产部署

- 部署提交：`63c5d78`（`feature/skill-runtime-production`；基线 `86ec187`）。发布目录 `/www/server/yingban-h3-async-start-release-20261220T190807Z`，包含 `backend-before/api.py`、`backend-before/xiangongyun_scheduler.py`、`backend-before/xiangongyun_manager.py`、`candidate/`，以及 SQLite 在线备份 `platform.db.before`（987,136 字节）与 `h3-scheduler.sqlite3.before`（36,864 字节）。本次仅后端三文件与文档变更，无前端静态变更、无数据库迁移、未改写项目数据与 H3 队列。
- 后端：核对生产三个文件 SHA-256（`api.py 6975d839…`、`xiangongyun_scheduler.py b7440378…`、`xiangongyun_manager.py a7362390…`）与上次部署版本一致后备份并原子替换，保持 `root:root 600`；部署后 SHA-256 为 `api.py 1afea21c…`（421,637 字节）、`xiangongyun_scheduler.py 2331948c…`（64,684 字节）、`xiangongyun_manager.py 60a2e8ac…`（36,401 字节），均与本地候选一致。
- 重启与读回：`lumenx.service` MainPID `882267`→`886039`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机与公网 `/health` 返回 200；OpenAPI 334 条路径，`platform.db` 43 张表，H3 调度库 `batches` 仍为 12 行、`provisions` 3 行（最新创建记录仍指向 `4t1rjot4vwj8g162`）；重启后 journal 无 error/traceback/exception。本次无前端变更，页面无需更新静态资源。
- 验证边界：已确认部署文件哈希、权限、服务健康与数据计数；未调用真实供应商部署、开机或关机接口。此前提交失败时创建的实例 `4t1rjot4vwj8g162` 仍为 `running`（约 ¥3.69/小时），本次未在未确认的情况下释放；用户在页面刷新后重试提交将复用该可用实例，若暂不生成需手动释放以免继续计费。
- 回滚方式：将 `backend-before/api.py`、`backend-before/xiangongyun_scheduler.py`、`backend-before/xiangongyun_manager.py` 原子恢复至 `/www/server/lumenx-backend` 对应路径（保留 `root:root 600`）并重启 `lumenx.service`；本次无前端与数据库变更，未触发回滚。


## 2026-12-21 H3 推理超时与人工释放入口

- 分支 `feature/skill-runtime-production`。责任文件：`src/apps/comic_gen/xiangongyun_scheduler.py`、`src/apps/comic_gen/api.py`、`frontend/src/lib/api.ts`、`frontend/src/components/modules/storyboard-r2v/XiangongyunBatchBar.tsx`、后端/前端相关测试、H3 API 文档与测试矩阵。
- 实现：ComfyUI 推理增加逐镜截止时间，配置项 `XIANGONGYUN_H3_COMFYUI_INFERENCE_TIMEOUT_SEC` 默认 1800 秒、上限 7200 秒、0 关闭，非法值回退默认值；回执持久化进入 `comfy_reading` 时写入 `inference_deadline`，超时后最后一次读取原回执仍未完成则将当前镜头标记推理超时、后续镜头标记未派发，并走既有自动释放流程，不重发 `/prompt`。`POST /projects/{script_id}/xiangongyun/server/shutdown` 支持 `batch_id`，正式批次按 `formal_48g=True` 释放；活跃调度行仍返回 409，仅允许 `warm`、`release_unconfirmed` 或 `release_failed` 且归属与凭证匹配的正式行人工释放，结果未知保留未确认并允许再次显式重试。前端在保温、释放未确认/失败状态显示「立即释放 GPU」/「手动释放 GPU」按钮。
- 验证：H3 后端五套测试共 195 项通过（`tests/test_xiangongyun_manager.py`、`tests/test_xiangongyun_scheduler.py`、`tests/test_xiangongyun_comfyui.py`、`tests/test_xiangongyun_staging_admission.py`、`tests/test_xiangongyun_h3.py`）；前端 `XiangongyunBatchDuration.spec.tsx`、`StoryboardR2VSubmit.spec.tsx` 共 80 项通过；`tsc --noEmit`、文档检查与 `git diff --check` 通过。测试使用假供应商与临时队列，不调用真实释放接口或产生扣费。本次改动随后已提交并生产部署，见下节。

## 2026-12-21 H3 推理超时与人工释放入口生产部署

- 部署提交：`e1bcddd`（`feature/skill-runtime-production`，`feat: 补充 H3 推理超时与人工释放入口`；基线 `b1c0e21`）。发布目录 `/www/server/yingban-h3-timeout-manual-release-release-20261221T001113Z`，包含 `backend-before/api.py`、`backend-before/xiangongyun_scheduler.py`、`candidate/`、`static-before.tar.gz`、`static-candidate/`（93 个文件），以及 SQLite 在线备份 `platform.db.before`（987,136 字节）与 `h3-scheduler.sqlite3.before`（40,960 字节）。无数据库迁移，未改写项目数据与 H3 队列。
- 后端：核对生产两个文件 SHA-256（`api.py 1afea21c…`、`xiangongyun_scheduler.py 2331948c…`）与上次部署版本一致后备份并原子替换，保持 `root:root 600`；部署后 SHA-256 为 `api.py 3a52125f…`（423,203 字节）、`xiangongyun_scheduler.py e0092e19…`（75,162 字节），均与本地候选一致；OpenAPI 确认 `XiangongyunShutdownRequest` 新增 `batch_id` 字段。
- 前端静态：在 `e1bcddd` 工作树执行 `LUMENX_BUILD_CACHE=0 npm run build`，静态导出 93 个文件，清理 AppleDouble 后同步至 `/www/wwwroot/yingban.renban.net`，保持 `501:wheel`、目录 `755`/文件 `644`；站点 93 个文件、无 `._*`。`index.html`（11,613 字节）SHA-256 `b56fa839…`；含手动释放入口的 `/_next/static/chunks/7885.6e9a85e5cc4935ba.js`（853,780 字节）SHA-256 `cc6fa313…`。本地、生产文件与公网 `https://yingban.dajilin.net/static/` 读回哈希一致，新 chunk 返回 200，旧 chunk `7885.77a296bbddfa8f44.js` 返回 404。
- 重启与读回：`lumenx.service` MainPID `886039`→`891018`，`ActiveState=active`、`SubState=running`、`ExecMainStatus=0`；本机 `/health` 与公网 `https://yingban.dajilin.net/health` 返回 200；OpenAPI 334 条路径，`platform.db` 43 张表，H3 调度库 `batches` 13 行、`provisions` 3 行，部署前无在途批次；重启后 journal 无 error/traceback/exception（仅既有 OpenAPI 重复 Operation ID 警告）。
- 验证边界：已确认部署文件/静态哈希、权限、服务健康、公开读回、OpenAPI 字段与数据计数；未调用真实供应商部署、开机或关机接口。用户需强制刷新页面加载新前端静态资源；推理超时默认 1800 秒，可通过 `XIANGONGYUN_H3_COMFYUI_INFERENCE_TIMEOUT_SEC` 调整（0 关闭）。
- 回滚方式：将 `backend-before/api.py` 与 `backend-before/xiangongyun_scheduler.py` 原子恢复至 `/www/server/lumenx-backend/src/apps/comic_gen/` 对应路径（保留 `root:root 600`），将 `static-before.tar.gz` 解包同步回 `/www/wwwroot/yingban.renban.net`（`501:wheel`、清理 `._*`）并重启 `lumenx.service`；本次无数据库变更，未触发回滚。

## 2026-12-21 H3 Gateway G0 合同与边界切片

- 状态：已完成 G0 合同、错误码和离线 Mock，未实现真实 Gateway 服务、PostgreSQL 状态机、远程后端或生产接入。现有 Local Xiangongyun H3 Backend 未改变。
- 责任文件：`src/core/h3_gateway_contract.py`、`src/core/h3_gateway_mock.py`、`tests/test_h3_gateway_contract.py`、`docs/1-api-reference/h3-gateway-v1.openapi.json`、`docs/1-api-reference/h3-gateway-v1.schema.json`、`docs/agents/context/lumenx-first-principles/adr/0007-h3-gateway-contract-and-state-ownership.md`、[H3 Gateway 演进实施计划](../../deliverables/h3-gateway-evolution-plan.md)。
- 实现：新增严格的 `contract_version=1` H3 创建、查询、取消、输出、费用、能力和错误合同；冻结 `generation_status`、`release_status`、`phase` 三组状态；请求指纹基于完整冻结请求计算；错误返回安全 code/message/retryable 结构。Gateway 不接收实例 ID、GPU 型号、ComfyUI 地址、工作流 JSON、供应商管理凭证或自动释放策略。
- Mock：`H3GatewayMock` 只在内存中运行，不发 HTTP、不读取供应商凭证、不创建 GPU、不修改 LumenX 项目。它覆盖同租户幂等重放、同键冲突、租户隔离、准备/就绪/提交/推理、提交结果未知、输出持久化校验、取消、释放确认、`release_unconfirmed` 实例复用阻断，以及 JSON 快照重启恢复。
- 验证：`.venv/bin/python -S scripts/run_tests_isolated.py --python /Users/aqua/workspace/lumenx/.venv/bin/python -- tests/test_h3_gateway_contract.py -q`，10 项通过；覆盖合同严格字段、未知费用不得写成 0、幂等、状态转移、输出持久化前置条件、提交未知不重发、释放未确认阻断实例复用、取消和重启恢复。`python3 docs/agents/tools/check_lumenx_refactor_docs.py` 通过；`git diff --check` 通过。
- 验证边界：本切片只证明合同和 Mock 的离线行为，不证明真实仙宫云 H3 模型、硬件、供应商 API、网络、费用或生产释放流程可用。未调用真实供应商，未创建、开机、推理或释放 GPU，未改生产服务和 H3 队列。
- 下一步：G1 实现 `H3ExecutionBackend`、LumenX Remote Gateway Backend、Gateway Token 配置、任务回执持久化、状态轮询、输出导入 managed media 和离线恢复接线。G1 仍须先通过 Mock 合同测试，不能直接连接真实 GPU。

## 2026-12-21 H3 Gateway G1 LumenX Core 适配层

- 状态：已完成 Core 适配层、远程 Gateway HTTP transport、LumenX 任务回执、状态查询/取消、输出证明校验和 managed media 导入的离线实现。未接入 Studio/Atelier 产品路由，未实现 Gateway 服务端，未改变现有 H3Queue。
- 责任文件：`src/core/h3_execution_backend.py`、`tests/test_h3_execution_backend.py`、`src/core/h3_gateway_mock.py`；计划同步更新 `docs/agents/deliverables/h3-gateway-evolution-plan.md`。
- 实现：新增 `H3ExecutionBackend` 协议、`RemoteH3GatewayBackend`、`LocalXiangongyunH3Backend` 兼容包装器、HTTPS `H3GatewayHttpClient` 和无密钥回执存储。提交前先写入 LumenX accepted 回执，复用同一幂等键查询原 Gateway task，不因未知结果重发；成功输出必须先校验 Gateway 哈希/大小，再以 no-overwrite 写入 managed media，并在写入前保存 prepared proof。
- 验证：`.venv/bin/python -S scripts/run_tests_isolated.py --python /Users/aqua/workspace/lumenx/.venv/bin/python -- tests/test_h3_gateway_contract.py tests/test_h3_execution_backend.py -q`，13 项通过；`git diff --check` 通过。
- 验证边界：测试仅使用 `H3GatewayMock` 和临时本地目录，不证明真实 Gateway HTTP、仙宫云 H3、GPU、费用、网络或生产释放行为。Gateway token 只在 HTTP client 进程内存中使用，没有写入回执。后续接入见下方 Atelier 条目。

## 2026-12-21 H3 Gateway G1 Atelier 执行台账与产品路由

- 分支 `feature/skill-runtime-production`，基线 `d7e7c51`，工作树离线验证。复用 [Atelier 视频候选接口](../../../1-api-reference/atelier-h3-gateway.md)，由 `create_app` 显式注入单租户运行时。默认关闭，开放范围为手动单候选、单参考图、768p、默认 5 秒。未修改前端、Studio 队列或 Agent 授权。
- 责任文件为 `src/apps/atelier/` 下的 `h3_record.py`、`h3_execution.py`、`models.py`、`generation_commands.py`、`generation_preview.py`、`generation_admission.py`、`generation_api.py`、`generation_execution.py`、`generation_dispatcher.py`、`generation_ledger.py`、`generation_selection.py` 和 `candidate_branch.py`，另涉及 `src/apps/comic_gen/api.py` 的组合入口、`src/core/h3_execution_backend.py`、`src/utils/media_probe.py` 和 `tests/test_atelier_h3_gateway.py`。测试映射见 F30、F35。
- 单一项目 ledger 保存冻结请求、绑定摘要、Gateway task、费用、进度、释放状态和本地发布证明。提交前先持久化 `submitting`。缺回执只标记待确认，已有任务只查询原 ID。输出经 ffprobe、哈希和大小校验后以不可覆盖方式发布，重启复核，手动采纳。任务终态仍可更新释放观察。
- 隔离验证 `.venv/bin/python -S scripts/run_tests_isolated.py --python "$PWD/.venv/bin/python" -- tests/test_atelier*.py tests/test_frozen_media_probe.py tests/test_h3*.py tests/test_xiangongyun_h3.py tests/test_core_dependency_boundaries.py -q --tb=short` 共 1457 项通过，含 14 项 Atelier H3 用例。已存在的多进程付费接纳测试触发 4 条 Python 多线程 fork 弃用警告。文档检查和 `git diff --check` 通过。
- Mock 与模拟 HTTP 响应验证了应用装配、接纳重放、版本冲突、未知提交、原任务恢复、取消、输出发布中断和释放跟踪。未连接真实 Gateway 或供应商，未执行 GPU、付费或生产操作。H3 分支仅复制成片，暂不恢复生成配方。

## 2026-12-21 H3 Gateway G2 离线状态机

- `feature/skill-runtime-production`，基线 `d7e7c51`，工作树离线验证。[独立服务和启动说明](../../../../services/h3_gateway/README.md) 位于 `services/h3_gateway/`，包括 `schema.sql`、`store.py`、`api.py`、`worker.py`、`mocks.py`、`__main__.py`、`requirements.txt`。另更新 `scripts/run_tests_isolated.py`、`tests/test_h3_gateway_service.py`、Gateway v1 OpenAPI、演进计划、重构计划和 F30/F35 映射。
- FastAPI 提供六个 v1 入口。PostgreSQL 保存租户幂等键、请求、事件、租约、模拟外部回执与输出。行锁领取任务，跨提交的会话锁保护提交和释放意图。模拟外部操作已发生但本地回执未保存时，恢复只标记不确定并保留租约。释放仅在确认 shutdown 后允许复用。输出经过 FFprobe、大小和摘要复核后，与成功状态在同一事务提交。
- `.venv/bin/python -S scripts/run_tests_isolated.py --postgres --python "$PWD/.venv/bin/python" -- tests/test_h3*.py tests/test_atelier_h3_gateway.py tests/test_test_isolation*.py tests/test_core_dependency_boundaries.py tests/test_xiangongyun_h3.py -q --tb=short` 共 155 项通过，含 16 项 G2 新测试。默认无 `--postgres` 运行 H3 和 Atelier H3 测试为 28 项通过、1 个 PostgreSQL 模块跳过。Ruff 服务与新增测试检查、OpenAPI JSON 解析、文档检查和 `git diff --check` 通过。
- 初次在测试进程直接启动 initdb 被隔离守卫拒绝。改由运行器显式创建临时 Unix socket 集群，固定 UTC，未放宽测试进程的子进程和网络限制。测试结束确认集群停止。端到端使用 Atelier、G1 multipart 客户端、进程内 ASGI、真实本地 PostgreSQL 和合成 MP4。故障测试用工作连接中断和重新构造 worker/API 验证恢复，不涵盖主机掉电、独立 HTTPS 部署或真实 GPU。未调用真实仙宫云、ComfyUI、OSS、计费和生产服务。

## 2026-12-21 H3 Gateway G3 仙宫云 runtime 接入

- 分支 `feature/skill-runtime-production`，基线 `d7e7c51`。责任范围为 [Gateway](../../../../services/h3_gateway/README.md) 的 `runtime.py`、`worker.py`、`schema.sql`、`store.py`、`api.py`、`__main__.py`、依赖和说明，[运行时](../../../../services/xiangongyun_h3/README.md) 的 ComfyUI 启动及 SSH 隧道模板、服务测试、演进计划、重构计划及 F30/F35 映射。
- 真实 worker 显式启用，限定专用既有实例、5 秒单图带音频，校验镜像、库存、小时报价及余额。任务冻结版本绑定，开机、提交、释放先写意图。原 prompt 查询、超时隔离、输出解码与 PostgreSQL 事务存储分别验证。模型列表暂空，未切换 Studio。
- `.venv/bin/python -S scripts/run_tests_isolated.py --postgres --python "$PWD/.venv/bin/python" -- tests/test_h3*.py tests/test_atelier_h3_gateway.py tests/test_test_isolation*.py tests/test_core_dependency_boundaries.py tests/test_xiangongyun*.py -q --tb=short` 退出 0，368 项通过，含 11 项 G3。首次解码被隔离器拦截，已按要求对每个输入紧邻指定协议和格式白名单，未修改隔离器。Ruff、脚本语法、CLI 帮助及差异空白检查通过。
- 使用临时 PostgreSQL、真实工作流文件、HTTP 替身及合成 MP4。没有部署、连接仙宫云、启用 GPU 或付费。隧道、镜像内启动参数、实际权重、出片、计费、日志与释放读回仍待 G4 单实例验收。

## 2026-12-21 H3 Gateway G4 单实例预发布配置预检

- `feature/skill-runtime-production`，基线 `d7e7c51`。责任文件位于 `services/h3_gateway/`，包括 `preflight.py`、`__main__.py`、`runtime.py`、`store.py`、`schema.sql`、`worker.py`、`g4-evidence.sql` 和 [操作说明](../../../../services/h3_gateway/README.md)，另更新服务测试、演进计划、重构计划和测试矩阵。
- 先复现两个并发请求可同时排队，现通过专库唯一索引限制一个未释放真实任务，保留原键重放。旧库必须先排空并迁移。按角色执行 `preflight --backend xiangongyun --role api` 和 `--role worker` 均为 `blocked`，退出 2。工作流摘要、工具、回环模板、付费关闭检查通过。环境缺少 `H3_XGY_DSN`、`H3_XGY_INSTANCE`、`H3_XGY_MAX_CNY_HOUR`、API 租户与令牌、worker 管理凭证。未执行远端检查、迁移、部署、开机、推理或释放。
- 沿用 G3 的完整隔离命令，372 项通过，退出 0。含 31 项 Gateway 服务测试。临时 PostgreSQL 已关闭。Ruff 和格式检查通过。只读查询保留实际 POST 次数及人工介入为空，待现场补录。G4 真机验收未通过前保持模型隐藏。

## 2026-12-21 H3 Gateway G4 本机 API 检查环境

- `feature/skill-runtime-production`，基线 `d7e7c51`。更新 `services/h3_gateway/__main__.py`、`api.py`、[使用说明](../../../../services/h3_gateway/README.md)、`tests/test_h3_gateway_service.py` 和测试矩阵。专库、登录会话启动器及独立 API 凭证保存在仓库外。
- PostgreSQL 16 本机专库已完成初始化与重启验证。API 以 `--probe-only` 监听 `127.0.0.1:8098`。实测健康检查 200，缺失及错误凭证 401，跨租户 403，认证成功后模型为空，生成、取消、下载路由均为 404。专库任务、租约、媒体均为零。
- 隔离运行器 `--postgres` 执行 `test_h3_gateway_service.py`、`test_h3_gateway_contract.py`、`test_h3_execution_backend.py`、`test_atelier_h3_gateway.py`，61 项通过。未启动 worker，未调用云端、开机或推理。完整预检仍缺实例、报价上限及管理凭证。

## 2026-12-21 H3 Gateway G4 独立绑定核对

- 核对本机 Studio 平台数据：`output/platform.db` 仅有 1 条个人仙宫云绑定，保存的实例元数据为关机、RTX 4090 D 48G、浙江一区；G4 不复用个人/Studio 凭证或实例，未解密或调用供应商。
- 在本机私有目录新增独立绑定模板 `~/.local/share/lumenx-h3-g4/g4-binding.env.template` 并在 [Gateway 说明](../../../../services/h3_gateway/README.md) 明确专用凭证、实例和费用上限要求。重新执行两侧 `--remote-readonly` 仍为 `blocked`，退出 2；仅缺实例、费用上限及 worker 管理凭证。未开机、未启动 worker、未改生产。

- 2026-12-21 经用户明确授权，使用内存中解密的现有 Studio 仙宫云绑定执行一次远端只读预检：仙宫云三个 GET 接口均返回 HTTP 200、`success=false`、`code=1000`、`未找到访问令牌`；推测绑定令牌已失效。标准 worker 远端只读预检 `database_idle=pass`、`stopped_instance_stock_budget=fail`、总状态 `blocked`，未取得实例、库存、价格、余额，未调用写接口，未保存或修改绑定。

## 2026-12-21 H3 Gateway G4 远端只读预检（生产现有绑定一次性授权）

- 背景：本机 `output/platform.db` 的仙宫云绑定仍为 2026-11-01 旧记录；用户截图显示生产 LumenX「算力与凭证 → 仙宫云 H3 GPU 算力」已在 2026/12/21 13:11:37（UTC 05:11:37）重新绑定，余额 ¥21.96、5 个关机实例。经只读 SSH 核对生产 `/www/server/lumenx-backend/output/platform.db`，匹配绑定的 `checked_at` 为 `2026-12-21T05:11:37.767835+00:00`、凭证状态 active，实例列表与截图一致；仅读取非敏感元数据。
- 执行：经用户明确授权，在一次内存进程中只读解密该生产绑定令牌，以 `H3_XGY_INSTANCE=4t1rjot4vwj8g162`（`LumenX-H3-P-c86ae64fc866`，镜像 `4750495f-12bf-4bd7-93f4-f05b20dcbb77`，浙江一区 RTX 4090 D 48G 单卡，当前 shutdown）、`H3_XGY_MAX_CNY_HOUR=4.0`、本机 G4 专库 DSN、`H3_XGY_ALLOW_PAID=0` 执行标准 worker 远端只读预检。仅调用仙宫云 GET `/open/instances`、`/open/gpus`、`/open/image/{id}`、`/open/balance`；令牌未打印、未落盘、未写入仓库或本机绑定文件，也未修改生产绑定。
- 结果：首次运行因 `stopped_instance_stock_budget=fail` 返回 `blocked`，随后逐步复核该只读分支通过，两次标准预检复跑均为 `status=readonly_pass`，全部检查 `pass`，`hardware_verified=false`。只读快照：目标实例 shutdown 且镜像匹配；浙江一区 48G 单卡库存 `available=1`；GPU ¥3.29/小时 + 镜像 ¥0.40/小时 = ¥3.69/小时（不超过 ¥4.0 上限）；余额 ¥21.96287339（不低于两小时 ¥7.38）；本机专库 `database_idle=pass`，无任务与租约。
- 边界：本次仅完成 G4 不开机只读预检；未调用部署、开机、关机、推理或释放接口，未启动 worker，未修改生产服务、数据或 H3 队列，未产生费用，未执行真机验收。目标实例属于现有平台账号且由个人/Studio 流程创建，虽当前不在生产 Studio 正式配置（正式配置仍指向 `wtk4sbzl1iq2apfk`），G4 真机验收前仍须人工确认其专用于 Gateway、停用其它调度并使用独立凭证；本次授权复用不改变独立绑定要求。

## 2026-12-21 H3 Gateway G4 专用实例、独立凭证与首轮真机证据

- 配置：本机私有目录 `~/.local/share/lumenx-h3-g4` 的 `g4-binding.env`、`g4_api_binding.env`、`api-auth.env`、`g4_worker.env`、`g4_api.env`、`g4_paid.env` 等 0600 文件已配置专用实例 `4t1rjot4vwj8g162`（浙江一区 RTX 4090 D 48G 单卡、固定 Pinngoo 镜像、当前 `shutdown`）、小时上限 ¥4.0 与关闭付费。独立仙宫云 Access Token 与生产平台全部有效仙宫云凭证及本机 `output/platform.db` 凭证均不重复，属于同一仙宫云账号下的独立令牌；未记入仓库或日志。API 租户/令牌与 worker 管理凭证分开存放。
- Studio 隔离：确认生产 H3 调度库无在途批次后，备份并更新生产 `/www/server/lumenx-backend/data/config.json` 与 `.env`（备份 `*.before-g4-dedicated-20261221T065624Z`），保持 `XIANGONGYUN_H3_COMFYUI_PILOT_ENABLED=0` 与 Studio 正式实例 `wtk4sbzl1iq2apfk` 不变，将已禁用的 `XIANGONGYUN_H3_COMFYUI_PILOT_INSTANCE` 设为 `4t1rjot4vwj8g162`，使 Studio 个人自动创建入口排除该专用实例。复核 `personal_formal_48g_instance_allowed(4t1)=False`、`(wtk4)=False`，Studio 正式实例池仍只有 `wtk4`。生产 `lumenx.service` 已重启，健康检查 200，日志无异常。后续启用 Studio 灰度前必须先把 `PILOT_INSTANCE` 改回灰度实例。
- 预检：使用该专用配置执行 API 远端只读预检为 `readonly_pass`；worker 仅因浙江一区 48G 当前 `available=0` 返回 `blocked`（`stopped_instance_stock_budget=fail`），实例状态、镜像、报价及余额读回均正常，非配置或凭证错误。本次未开机。
- 首轮真机证据复核：本机专库中的真实单任务 `succeeded` / `released`，实例确认 `shutdown`；`g4-evidence.sql` 的哈希一致、下载窗口、持久化先于释放、关机确认均为 `true`；释放后经授权输出接口下载字节哈希一致，媒体实测 H.264 1344×768 5.166667 秒、AAC 音轨，1,035,265 字节。日志不含令牌或 Prompt 内容。实际 `/prompt` POST 次数与人工介入仍按证据 SQL 保持 NULL，待操作员补录；费用保持 `unknown`，余额差额约 ¥0.62 仅作账户观测。未新增第二次付费任务，未开启模型展示或生产切换。

## 2026-12-21 H3 Gateway G4 独立绑定真机复验与恢复路径验证

- 代码（工作树，未提交/未部署）：`services/h3_gateway/runtime.py` 在 `Management` 中区分供应商明确开机拒绝（HTTP 200 且 `success=false`）与回执丢失/状态不明，并调整 `preflight` 为库存优先、随后复核实例、镜像费、小时上限和余额；`services/h3_gateway/worker.py` 对明确拒绝且实例读回仍为 `shutdown` 的开机立即关闭租约并标记 `failed` / `released`，仅对回执丢失或状态不确定保留 1800 秒观察；`tests/test_h3_gateway_service.py` 新增 `test_g3_explicit_boot_rejection_releases_slot`；[Gateway 说明](../../../../services/h3_gateway/README.md) 同步开机拒绝与观察边界。
- 隔离回归：`.venv/bin/python -S scripts/run_tests_isolated.py --postgres --python "$PWD/.venv/bin/python" -- tests/test_h3_gateway_service.py tests/test_h3_gateway_contract.py tests/test_h3_execution_backend.py tests/test_atelier_h3_gateway.py -q`，62 项通过；最终代码状态复跑仍为 62 项通过。临时 PostgreSQL 已关闭；未调用真实供应商执行隔离测试。
- 真机复验：在本机独立 PostgreSQL、Gateway API、回环转发、专用实例和独立凭证下，浙江一区 48G 库存多次出现短时 `available=1` 后立即归零；多次尝试在预检阶段以 `instance_unavailable` 失败并立即释放，无租约残留、无开机、无 Prompt 提交。一次任务通过预检并提交开机意图后，实例持续 `shutdown` 且启动时间戳未变化，达到 1800 秒观察上限后按合同进入 `uncertain` / `unconfirmed`；人工核对实例 `shutdown`、余额未因该任务变化、无 `prompt_id` 和输出后，在专库保存并关闭租约、将任务收敛为 `failed` / `released`，保留事件记录并补记人工介入，未重建数据库、未重发 `/prompt`。后续一次明确开机拒绝由新分支立即释放；随后一次单图 5 秒 768p 带音频任务完成 `instance_ready`、推理、输出落盘、确认 `shutdown` 后释放，最终 `succeeded` / `released`。
- 本轮成功任务证据：释放后通过授权输出接口读回 933,013 字节 MP4，SHA-256 `5a5f143fcf9dfdf65f6d66f6be0dc8f174b4da74b80694bcecc22d30ab5079b8` 与持久化证明及 `g4-evidence.sql` 的 `stored_hash_matches` 一致；`download_window_open`、`persisted_before_release`、`shutdown_confirmed` 均为 `true`。实际 `ffprobe` 为 H.264 1344×768、5.166667 秒，含 AAC 5.088 秒音轨。日志未包含令牌、Prompt 或参考图摘要。账户余额观测由 `21.30875784` 降至 `21.03712335`（期间含库存尝试及账户活动，非逐项账单，费用保持 `unknown`）。`actual_prompt_posts` 与 `manual_intervention` 仍保持 NULL 待操作员补录。
- 收尾状态：本机转发与 worker/watcher 已停止，专库无活跃租约和在途真实任务，专用实例读回 `shutdown`。G4 仍未开启模型展示、未切换 Studio/Atelier 产品路由、未修改生产调度或部署 Gateway。

## 2026-12-21 H3 Gateway G4 后续生产部署准备（仅模板与只读核对，未部署）

- 状态：已准备生产部署模板、只读部署核验脚本与操作说明；未部署 Gateway、未创建生产数据库/角色/系统用户、未安装 systemd 单元、未修改生产 Nginx、`.env`、项目数据或 H3 调度库，未安装付费开关、未启动真实 worker、未产生费用。模型展示和产品路由保持关闭，生产默认仍为本地后端。
- 责任文件：[deploy/h3-gateway](../../../../deploy/h3-gateway/README.md)（API/worker systemd 模板、独立 HTTPS Nginx 模板、分角色环境变量模板、付费开关模板、最小 PostgreSQL 授权 SQL）、[verify_h3_gateway_deployment.py](../../../../scripts/verify_h3_gateway_deployment.py)、[test_h3_gateway_production_prep.py](../../../../tests/test_h3_gateway_production_prep.py)、[Gateway 说明](../../../../services/h3_gateway/README.md)、演进计划、重构计划与本测试矩阵。
- 生产只读核对：在不修改任何文件、服务、数据库或配置的前提下核对生产主机：Alibaba Cloud Linux、Python 3.11.6、venv Python 3.11.6、FFmpeg 7.0.2 与 ffprobe 可用；PostgreSQL 15.19 在 `127.0.0.1:5432` 监听且仅允许本机连接（local peer、localhost md5）；Nginx 1.30.7 正常运行，现有 `lumenx.service` 为 active 且仅监听 `127.0.0.1:17177`；系统尚无 `h3-gateway` 专用用户、`/etc/h3-gateway`、Gateway 专用数据库或独立 Gateway HTTPS 站点。核对未读取或输出任何生产密钥、令牌或快捷配置值。
- 模板边界：API 固定回环 `8098`，worker 使用独立系统用户和环境文件且缺少 `/etc/h3-gateway/paid.env` 时不启动；API/worker 环境不得互换令牌；运行时数据库角色只授予对应 DML 与事件序列权限，无 DDL、任务/输出删除或 truncate；Nginx 模板要求独立 HTTPS origin、上传上限 21m 且只转发回环；模板中的域名、证书、DSN、实例与令牌均为占位符。部署说明明确发布目录符号链接回滚、先停 worker 核查租约、保留数据库与审计记录，以及私有回环转发方式、G5 白名单/路由和监控告警仍待现场或后续切片。
- 验证：`.venv/bin/python -S scripts/run_tests_isolated.py --python "$PWD/.venv/bin/python" -- tests/test_h3_gateway_production_prep.py -q`，5 项通过；覆盖模板与授权 SQL 的静态边界、只读核验脚本的 origin 校验、只发 GET、模型默认为空以及假 HTTP 响应用例。另在临时 PostgreSQL 16 中应用 `schema.sql` 与 `postgres-grants.sql`，确认 API/worker 角色可读目标表且 `DELETE`/`TRUNCATE` 被拒绝；临时集群已停止并清理。文档检查与 `git diff --check` 通过。未调用真实供应商、生产主机写接口或任何付费接口。
- 下一步：实际生产部署仍需单独授权并先完成生产域名/TLS 证书、专用数据库与 OS 用户、固定提交发布目录及现场私有转发方式准备；随后以付费关闭方式安装并只读核验 API，最后才评估 G5 产品白名单/路由、监控告警与真实 worker 激活。部署准备本身不构成生产验收。

## 2026-12-21 H3 Gateway 生产后端部署准备（未启用，未计费）

- 状态：补充 Pinngoo 平台容器入口到回环 `127.0.0.1:18188` 的转发模板与测试；在生产主机以固定提交准备发布目录、独立系统用户、PostgreSQL 专库/角色/schema/最小授权、分角色环境文件和未启用的 systemd 单元。未安装 Nginx 站点或 TLS 证书，未启动常驻 API/worker/转发服务，未安装 `paid.env`，未调用供应商写接口，未产生费用，未开启模型展示或 G5 产品路由切换。
- 责任文件与提交：`da6f1c8` 新增 [h3-gateway-ingress-forward.service](../../../../deploy/h3-gateway/h3-gateway-ingress-forward.service)、[ingress-forward.js](../../../../deploy/h3-gateway/ingress-forward.js)、[tunnel.env.template](../../../../deploy/h3-gateway/tunnel.env.template)，仅监听 `127.0.0.1:18188`，上游主机只由专用实例 ID 按固定后缀推导，不接受任意地址；预检兼容 SSH 隧道或该入口转发模板。[Gateway 说明](../../../../services/h3_gateway/README.md)、[部署模板说明](../../../../deploy/h3-gateway/README.md)、[容器入口说明](../../../../services/xiangongyun_h3/README.md) 同步更新。`e014254` 修复 API 只读预检在最小授权角色没有 `instance_leases` 查询权限时的错误阻断，同时保留 worker 对租约空闲的检查，并新增受限角色回归测试。
- 生产后端准备：固定提交 `e0142544df47a76fd1138cd430803be8189e0c04` 发布到 `/opt/lumenx-h3-gateway/releases/` 并建立 `current` 符号链接，上一准备版本 `da6f1c8c47e2958f47fd09a9b17171e55fdf298c` 保留用于回滚；独立 `.venv` 已安装 Gateway 依赖。创建无登录用户 `h3_gateway_api`、`h3_gateway_worker`、`h3-tunnel`，专用数据库 `h3_gateway_prod`（owner `postgres`）及同名登录角色，应用 `schema.sql` 和最小 DML 授权。Unix socket peer 认证实测通过：任务与租约均为空，API 角色不能读取 `instance_leases` 或删除任务，worker 角色不能删除或 truncate 任务。`/etc/h3-gateway/api.env`、`worker.env`、`tunnel.env` 分别归对应服务用户只读（目录 `0711`、文件 `0400`），未输出或提交密钥；`/etc/h3-gateway/paid.env` 不存在。API、worker、入口转发 systemd unit 已安装但未 enable/start（API/worker disabled/inactive，转发 static/inactive）。
- 验证：`.venv/bin/python -S scripts/run_tests_isolated.py --postgres -- tests/test_h3_gateway_production_prep.py tests/test_h3_gateway_service.py -q` 共 41 项通过；临时 PostgreSQL 已停止。生产主机分角色本地预检为 `local_pass`，`--remote-readonly` 预检为 `readonly_pass`、`hardware_verified=false`（仅只读查询数据库与供应商状态/库存/报价/余额）。临时以 API 用户启动回环自检：健康检查 200、无令牌 401、认证后模型列表为空、未知任务 404，随后停止并确认 `8098` 关闭。现有 `lumenx.service`、Nginx、PostgreSQL 均保持 active，监听端口未新增 `8098`/`18188`。未调用供应商开机、推理或释放接口。
- 边界与下一步：专用生产域名/TLS 证书、Nginx HTTPS 站点安装与重载、入口转发启用及对端确认、常驻 API、真实 worker 激活、G5 白名单/路由与监控告警仍需操作员或后续切片完成；生产仍默认本地后端，部署准备与只读预检不等于生产验收或计费授权。

## 2026-12-21 H3 Gateway G5 暂停决策

- 决策：用户明确暂停 G5 产品路由与白名单实现，不启用生产 Gateway；生产后端保持 inactive，不配置生产 HTTPS 入口，不启动 API/worker/入口转发，不安装付费开关，不切换 Studio/Atelier 产品后端。
- 当前状态复核：生产 `h3-gateway-api.service` 与 `h3-gateway-worker.service` 为 disabled/inactive，`h3-gateway-ingress-forward.service` 为 static/inactive；`/etc/h3-gateway/paid.env` 不存在；无 Gateway 进程；`/etc/nginx/conf.d/h3-gateway.conf` 不存在；`current` 仍指向 `e0142544df47a76fd1138cd430803be8189e0c04`。现有 `lumenx.service`、Nginx 与 PostgreSQL 未改动，产品默认本地后端不变。
- 恢复条件：如后续重新考虑生产 Gateway，需重新确认访问方式（公网独立 HTTPS 或同机/内网 HTTPS）、白名单与回滚门禁、监控告警及单独计费授权；不得因已准备生产后端而自动启用。
