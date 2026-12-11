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

- 2026-12-09 H3 预发布接纳（`feature/skill-runtime-production` / `09cbd72` 基线）：`api.py`、`xiangongyun_scheduler.py` 和 `test_xiangongyun_staging_admission.py` 新增默认关闭的独立接纳入口和不可派发队列；替身验证同项目在原批确认终结和释放后接受第二批，原有 pilot 仍限一次。隔离 H3、调度、管理端、ComfyUI 及预发布套件共 82 项通过。新增单批/日预算超限拒绝、释放后顺序重复接纳和预算拒绝不写入任务的回归。预发布队列仍停在 `admission_held`，未验证第二次真实生成。未部署、未改生产、未调用真实供应商、未开机。

- H3 预发布顺序执行离线切片（`feature/skill-runtime-production` / `b03cc90` 基线）：`xiangongyun_scheduler.py` 增加显式注入替身的隔离调度入口，`api.py` 在缺少实际金额时保留当日已结束批次的估算占用。`test_xiangongyun_staging_admission.py` 验证双批顺序执行、原回执恢复、停止新接纳后继续追踪、确认释放前拒绝第二批、未知提交不重发及库存变化时不启动。隔离 H3 回归 85 项通过。未接真实预发布算力、未改生产、未启动 GPU。

- H3 Studio 预发布离线接线（`5aa1c83` / `276cb14`）：隔离应用启停预发布 worker，Studio 可接纳单镜、读取原批次并跟踪释放；替身验证同项目两批顺序完成和响应不明时不重发。H3 后端定向离线回归 86 项通过。未部署、未调用真实供应商、未启动 GPU。

- 2026-12-09 新项目生产限定灰度收尾（北京时间）：项目 `edbdccc3-65c5-45a8-af64-ab6de31c88c6` 的 `frame_ab28b124` 仅提交一次 H3 R2V（单镜 5 秒、768p、已保存参考图、自动释放），HTTP 200；批次 `be8eccec-a26f-4e65-a6e0-d82890b2b60b`，影伴任务 `84c07974-c2f5-436d-a6b4-c19ebaed4408`，完成 1/1。原始 MP4 `data/output/video/video_h3_84c07974-c2f5-436d-a6b4-c19ebaed4408.mp4` 为 531543 字节，SHA-256 `d7528efdaaef811b0c10d047b2523c7be82fb6120c5d7395b410b2708ab11d22`；ffprobe 确认 H.264、1344×768、5.166667 秒、24 fps、124 帧及 AAC 音轨。项目修订 7 已持久化分镜关联的已完成任务与候选视频；分镜 `selected_video_id` 和 `video_url` 仍为空，未自动选片。本次验收覆盖单镜生成、候选写回和自动释放，不覆盖自动选片、15 秒或预发布同项目重复执行。
- 同次释放及费用核对：19:22:12 实例 `wtk4sbzl1iq2apfk` 仍为 `shutdown_backing_up`；19:27:59 仙宫云独立读回 `shutdown`，影伴原批次 `done/released`，确认 GPU 已释放。随后只关闭限定灰度开关（`data/config.json` 与 `.env`），保留原绑定，预发布保持关闭；重启后运行进程确认生效，回环及公网 `/health` 均 HTTP 200。试跑前余额 ¥12.56207158，释放、关闭灰度后 19:30:37 复核余额 ¥12.40881468，**账户净扣款 ¥0.15325690**（按余额差计算，未取得供应商逐项账单，不能核定单批费用构成）。未重发生成或关机请求。

- 2026-12-10 H3 48 GB 生产出片：按本次授权在生产候选 `PILOT_48G_SWITCH` 路径免除价格门槛，复用原 Pinngoo H3 镜像和浙江一区实例 `wtk4sbzl1iq2apfk`，一次开机指定单张 RTX 4090 D 48G，推理前供应商读回确认。四套本地隔离 H3 回归 81 项通过，生产候选开机参数及错绑拒绝经过离线替身验证。从影伴项目 `31de732f-a91e-456c-a027-f68dc1e576c7` 的 `frame_8f619602` 提交一次 15 秒／768p R2V，使用一张已保存参考图及自动释放。原批次 `399f5623-655f-449d-a987-349c9bce74ad`，影伴任务 `e01ae1de-618b-4328-ada6-40f6ed47d0ab`，ComfyUI 任务 `62d3c488-160a-4e7e-ac88-90218d521a31`。在线监视读到 history HTTP 200，成片以持久回执、项目写回及原文件核验为准。
- 原始 MP4 `data/output/video/video_h3_e01ae1de-618b-4328-ada6-40f6ed47d0ab.mp4`，4,015,842 字节，SHA-256 `9be7910e556bf30c0fd03a34ff7a84ddb8f77c4212c853ee411d4c19877a400c`。完整解码通过，H.264、1344×768、24 fps、362 帧、视频流 15.083333 秒、AAC 15.008 秒。任务 `completed`，分镜已自动选用该任务的 MP4。登录浏览器验证授权媒体 Range HTTP 206，浏览器实际解码并开始播放。画面连续性未做目视验收。
- 原批次 `done/released`，供应商由 `shutdown_backing_up` 进入 `shutdown`，关机读回仍显示最后选定的 48 GB 规格。余额 ¥11.68493812 → ¥11.05650514，差 ¥0.62843298，为余额观测值，逐项账单未核对。已校验并恢复试验前配置及 API、scheduler、manager 三处生产源码并重启 `lumenx.service`。回环和公网健康 HTTP 200，登录后状态与原回执 HTTP 200，项目无试验协议或试验实例，原媒体 Range HTTP 206。一次提交，一条回执。

- 2026-12-10 普通账号 H3 48 GB 正式批次（`feature/skill-runtime-production`，`ed5c419` 基线工作树）：`api.py`、`xiangongyun_scheduler.py`、`xiangongyun_comfyui.py`、`xiangongyun_manager.py` 与 Studio 分镜／批次栏新增默认关闭的个人正式路径。普通账号用本人的仙宫云绑定选择已有实例，单镜 15 秒／768p R2V、一张已保存项目参考图及自动释放。双账号替身验证凭证、实例和回执隔离，停接与重开仍查询原回执，备份和凭证变化期间保留占用，原实例关机后下一账号可提交。隔离后端六套 157 项、Studio 前端四套 75 项、TypeScript 类型检查、文档链接及 `git diff --check` 通过。该轮本地验证未修改生产或实际绑定，未调用真实仙宫云、开机或提交真机生成。

- 2026-12-10 15:32（北京时间）普通账号 H3 48 GB 正式上线。四个后端文件基于已校验的生产源码合入，Studio 静态包基于 `ed5c419` 构建。生产候选隔离定向 31 项通过，两个本次未发布的 15 秒灰度用例排除。扩大回归范围后 59 项通过、19 项失败，原生产基线复现了这 19 项。本次保留部署前的后端、运行配置与静态站点备份。上线后核验公网及回环健康、固定入口状态接口、发布的 HTML 与 JavaScript。用已有登录账号在非固定项目只读验证个人入口及禁用提交状态，页面提示该账号没有符合要求的已关机实例。15:32:15 浙江一区 RTX 4090 D 48G 库存读回为 0。部署后生产队列仍有 7 条历史记录、0 条个人正式批次，本轮未提交生成或启动 GPU。 从干净的 `ed5c419` 提取本次提交范围后，隔离后端四套 114 项和前端三套 69 项通过。

## 2026-12-11 影伴「算力与凭证」供应商凭证分层

- 分支/基线：`feature/skill-runtime-production` / `b95ac52` 工作树。
- 代码结论（先分析后改动）：管理后台「供应商凭证」对应 `/config/env`，读取 `request.app.state.runtime_environment.snapshot()` 这一进程级运行时环境，保存写入服务端配置文件并整进程重新发布，属全站共享的平台兜底密钥；后端以 `require_platform_config_admin` 强制 401/403。普通用户的供应商凭证是另一层：`platform_credentials` 按 `user_id` AES-GCM 加密保存，经 `credential_ref` 与 ContextVar 按请求注入，BYOK 模式下缺失时拒绝、不回落平台密钥。
- 改动：`ComputeHub` 按角色分层——所有登录用户可见「供应商凭证（我的）」（个人 BYOK），管理员额外可见「供应商凭证（平台）」（全站兜底密钥）与「系统全局密钥（管理员）」（算力中心端点、积分换算与发放）；非管理员经深链也只会落到个人标签页。`PlatformPortal` 传入 `isAdmin` 并按角色解析 `#/providers` 深链；管理后台同名标签改为「供应商凭证（平台）」；个人页文案说明两层归属。
- 验证：`AdminComputeTabs.spec.tsx` 覆盖普通用户不见平台级标签、管理员四项标签可见，`vitest` 4 项通过，TypeScript 类型检查通过。真实页面复测：隔离后端（临时 SQLite）+ 前端 3008，真实管理员账号登录后可见四个标签并能加载脱敏的全局密钥表单；真实普通账号登录只见「供应商凭证（我的）」与「仙宫云 H3 GPU 算力」，平台级标签不出现。验证用账号与临时库均在隔离目录，未改动生产数据。
