# LumenX H3 Gateway 演进实施计划

> 状态：G0 合同与离线 Mock 已实现，G1 Core 适配层与离线回执/媒体导入已实现，G1 Atelier 手动视频候选已接入，G2 PostgreSQL 离线状态机已实现，G3 真实适配器已通过离线验证，G4 已完成专用实例/独立凭证配置、首轮真实单任务证据复核与生产主机未启用后端准备（HTTPS 入口与付费 worker 未启用），G5 已按用户决策暂停、生产后端保持 inactive，完整验收记录与 G5–G6 待执行
> 适用范围：LumenX Core、Studio H3 运行时、仙宫云 H3 Gateway
> 关联规范：[产品契约](../context/lumenx-first-principles/PRODUCT-CONTRACT.md)、[架构责任](../context/lumenx-first-principles/ARCHITECTURE-DRAFT.md)、[ADR-0005](../context/lumenx-first-principles/adr/0005-recover-submitted-work-without-resubmission.md)、[ADR-0006](../context/lumenx-first-principles/adr/0006-converge-execution-with-product-owned-state.md)、[仙宫云 H3 API 参考](../../1-api-reference/xiangongyun-h3.md)

## 1. 计划结论

LumenX 将 H3 执行能力逐步收敛为两个可替换后端：

```text
Studio / Atelier
       │
       ▼
LumenX Core H3 Execution Contract
       │
       ├── Local Xiangongyun H3 Backend
       │     现有本地 H3 调度器和仙宫云管理 API
       │
       └── Remote Gateway Backend
             H3 Gateway
```

Gateway 是可选的远程执行后端，不取代 LumenX 的产品状态，也不立即取代现有本地调度器。

目标是让本地执行和远程 Gateway 共享以下语义：

- 参数和能力校验
- 幂等接纳
- 任务回执
- 已提交任务恢复
- 输出持久化
- 生成状态和 GPU 释放状态分离
- 释放未确认时禁止实例复用
- 费用未知不显示为 0
- Gateway 或 LumenX 重启后继续处理原任务

## 2. “本地 H3”术语边界

本计划中的“本地 H3”不是“运行在用户电脑本地 GPU 上的任意 H3 模型”。它专指：

> **LumenX 进程或 LumenX 服务本地持有调度队列和任务回执，并通过仙宫云管理 API 连接仙宫云 H3 实例的执行后端。**

因此，当前计划中的 Local Xiangongyun H3 Backend 对应的是仙宫云 H3 路径。实际 GPU 通常仍在仙宫云实例上，LumenX 本地负责调度、状态保存、ComfyUI/原生 H3 调用和释放确认。

需要区分以下三种情况：

| 名称 | 是否对应仙宫云 H3 | 说明 |
|---|---:|---|
| Local Xiangongyun H3 Backend | 是 | LumenX 本地运行调度器，连接仙宫云 H3 实例或其 ComfyUI 服务 |
| `services/xiangongyun_h3` runtime | 是 | 面向仙宫云 GPU 实例的 MiniMax H3 Ref2VA 内部 runtime，不是 Studio Gateway |
| `XIANGONGYUN_SIMULATE=1` 或离线替身 | 否 | 只复制 fixture 或模拟供应商行为，不产生真实 H3 推理 |

当前代码中的 `xiangongyun-h3-i2v`、`xiangongyun-h3-r2v`、`h3` 等模型别名会进入仙宫云 H3 适配路径，但实际是否产生真实推理仍取决于 endpoint、管理凭证、已验证实例、协议配置和是否启用模拟模式。别名本身不能证明已经连接真实仙宫云 H3。

`services/xiangongyun_h3/README.md` 已明确说明该目录是内部 runtime 层，不是 Studio-facing Gateway。它绑定 SGLang 到 loopback，当前不应直接暴露公网。Gateway 是后续独立建设的认证和持久化服务。

## 3. 范围和非目标

### 3.1 首期范围

首期只承接当前已验证或明确接纳的 H3 正式范围：

```text
模型       xiangongyun-h3-r2v
模式       reference-to-video
参考图     每镜 1 张
时长       5 秒或 15 秒
分辨率     768p，1344 × 768
并发       默认单实例串行
释放       自动释放
取消       停止后续调度，不承诺立即中止已提交推理
```

Gateway 首期只接收经过 LumenX 校验后的业务参数，不接受底层执行参数。

禁止客户端传入：

- 实例 ID
- GPU 型号
- ComfyUI 地址
- 工作流 JSON
- 供应商管理 API 地址
- 自动关机策略
- 费用门禁参数

### 3.2 暂不纳入

- Gateway 取代本地 H3 调度器
- Gateway 直接修改 Studio 或 Atelier 数据
- 个人仙宫云 Connector
- 多 Gateway 故障转移
- Kafka 或其他复杂分布式消息系统
- 15 秒、1080p、多参考图的自动开放
- 实时 WebSocket 进度
- 复杂供应商账单结算

## 4. 状态所有权

状态所有权必须在实现前固定，避免 LumenX 和 Gateway 形成两套任务事实源。

| 状态 | 所有者 |
|---|---|
| Studio 项目、分镜、候选 | LumenX Studio |
| Atelier 节点、候选、采纳 | LumenX Atelier |
| 用户权限、批准和产品接纳 | LumenX |
| Provider attempt 和查询身份 | LumenX Core |
| Gateway task 和 Gateway 执行阶段 | Gateway |
| ComfyUI prompt ID | Gateway |
| GPU 实例生命周期和释放租约 | Gateway |
| Gateway 临时输出对象 | Gateway |
| LumenX 最终媒体身份 | LumenX managed media |
| 用户最终采纳结果 | 对应产品域 |

跨系统关联字段：

```text
lumenx_request_id
lumenx_attempt_id
gateway_task_id
provider_task_id
instance_id
prompt_id
```

其中 `prompt_id` 只属于 Gateway 内部执行细节。LumenX 只需要保存 `gateway_task_id`、执行合同版本和查询所需的远程身份。

## 5. 目标数据流

```text
1. LumenX 校验参数、权限、素材、能力和预算
2. LumenX 持久化 request 和 attempt
3. LumenX 调用 Gateway 创建任务
4. Gateway 用 Idempotency-Key 持久化任务
5. Gateway 返回 gateway_task_id
6. Gateway 调度兼容的仙宫云 H3 实例
7. Gateway 等待实例和 ComfyUI 就绪
8. Gateway 上传参考图
9. Gateway 提交工作流并保存 prompt_id
10. Gateway 只查询原 prompt_id
11. Gateway 下载 MP4 到持久存储
12. Gateway 校验输出并记录媒体元数据
13. LumenX 查询 Gateway 任务并取回输出
14. LumenX 写入 managed media
15. LumenX 确认本地媒体身份
16. Gateway 请求释放 GPU
17. Gateway 独立确认实例已关机
18. LumenX 分别展示生成结果和释放状态
```

第 12 步之前不能报告生成成功。第 15 步之前，LumenX 不能把 Gateway URL 当成正式项目资产。第 17 步之前，Gateway 不能复用实例。

## 6. 统一 Gateway API 合同

所有接口携带：

```json
{
  "contract_version": "1"
}
```

### 6.1 创建任务

```http
POST /v1/video/generations
Idempotency-Key: <stable-request-key>
Authorization: Bearer <gateway-token>
Content-Type: multipart/form-data
```

首期请求字段：

```text
contract_version=1
model=xiangongyun-h3-r2v
mode=reference-to-video
prompt=<text>
reference_image=<file>
duration_sec=5
resolution=768p
aspect_ratio=16:9
generate_audio=true
lumenx_request_id=<id>
lumenx_attempt_id=<id>
```

响应：

```json
{
  "contract_version": "1",
  "task_id": "xgy_task_xxx",
  "generation_status": "queued",
  "phase": "admission",
  "release_status": "pending",
  "cost": {
    "status": "unknown",
    "currency": "CNY",
    "amount": null,
    "source": "provider_instance_time"
  }
}
```

Gateway 返回响应前必须持久化：

```text
tenant_scope
idempotency_key
request_fingerprint
gateway_task_id
normalized_parameters
input_media_digest
created_at
```

同一租户下相同幂等键和相同指纹返回原任务。相同幂等键和不同指纹返回 `409 idempotency_conflict`。

### 6.2 查询任务

```http
GET /v1/video/generations/{task_id}
```

任务响应至少包含：

```json
{
  "contract_version": "1",
  "task_id": "xgy_task_xxx",
  "generation_status": "succeeded",
  "phase": "output_persisted",
  "release_status": "releasing",
  "progress": {
    "kind": "completed_items",
    "completed": 1,
    "total": 1
  },
  "output": {
    "output_id": "xgy_output_xxx",
    "mime_type": "video/mp4",
    "sha256": "...",
    "size_bytes": 12345678,
    "width": 1344,
    "height": 768,
    "duration_sec": 5.16,
    "has_audio": true,
    "expires_at": "2027-01-01T00:00:00Z"
  },
  "cost": {
    "status": "unknown",
    "currency": "CNY",
    "amount": null,
    "source": "provider_instance_time"
  },
  "error": null
}
```

### 6.3 输出下载

```http
GET /v1/video/generations/{task_id}/output
```

要求：

- 只有 `output_persisted` 后才允许下载
- 使用 Gateway Token 或短时签名
- 禁止任意重定向
- 返回受控 `Content-Type` 和大小
- 输出过期返回结构化错误
- 下载失败不改变生成状态

### 6.4 取消

```http
POST /v1/video/generations/{task_id}/cancel
```

取消只表示停止后续调度。已经保存 `prompt_id` 的任务继续查询原任务，并继续完成 GPU 释放。Gateway 不承诺立即中止已经提交到 ComfyUI 的推理，也不自动承诺退款。

### 6.5 能力查询

```http
GET /v1/models
```

响应示例：

```json
{
  "contract_version": "1",
  "models": [
    {
      "id": "xiangongyun-h3-r2v",
      "release_stage": "verified",
      "supported_modes": ["reference-to-video"],
      "durations": [5, 15],
      "resolutions": ["768p"],
      "dimensions": {
        "768p": {
          "width": 1344,
          "height": 768
        }
      },
      "max_input_images": 1,
      "audio_status": "unverified"
    }
  ]
}
```

Gateway 能力只表示执行端能力。LumenX 仍需根据产品阶段、账户权限和真实验收结果决定是否向用户开放。

## 7. Gateway 状态机

### 7.1 生成状态

```text
queued
preparing
running
succeeded
failed
cancelled
uncertain
```

`uncertain` 表示无法确认远程生成结果。它不能被自动当作失败，也不能自动重新生成。

### 7.2 释放状态

```text
pending
allocating
active
releasing
released
unconfirmed
failed
```

### 7.3 执行阶段

```text
admission
instance_boot
instance_ready
input_upload
comfyui_submit
inference
output_fetch
output_persisted
release_requested
release_confirming
```

### 7.4 转移规则

```text
admission → queued
```

只有幂等记录、请求指纹、输入摘要和权限检查成功后才能进入 `queued`。

```text
comfyui_submit → inference
```

只有 `prompt_id` 已持久化后才能进入 `inference`。提交响应丢失时进入 `uncertain`，不能再次调用 `/prompt`。

```text
inference → output_fetch → output_persisted → succeeded
```

只有文件写入、hash 和媒体规格验证全部通过才能进入 `succeeded`。

```text
succeeded / failed / cancelled
  → release_requested
  → release_confirming
  → released
```

释放请求响应丢失时进入 `unconfirmed`。`unconfirmed` 任务禁止实例复用，并触发告警或人工处理。

## 8. Gateway 数据模型

首期建议使用 PostgreSQL 保存 Gateway 状态。首期不引入 Kafka，使用数据库状态表加 worker，通过行锁领取任务。

### 8.1 `generation_tasks`

```text
id
tenant_id
lumenx_request_id
lumenx_attempt_id
idempotency_key
request_fingerprint
contract_version
model_id
mode
normalized_request_json
input_manifest_json
generation_status
phase
release_status
gateway_task_id
provider_task_id
prompt_id
instance_id
error_code
error_message_safe
created_at
updated_at
started_at
inference_started_at
output_persisted_at
release_started_at
released_at
```

约束：

```text
unique(tenant_id, idempotency_key)
unique(gateway_task_id)
```

### 8.2 `task_outputs`

```text
id
task_id
object_key
mime_type
size_bytes
sha256
width
height
duration_sec
has_video
has_audio
probe_version
expires_at
created_at
```

### 8.3 `task_events`

```text
id
task_id
event_type
phase
generation_status
release_status
safe_metadata_json
created_at
```

事件用于任务时间线、恢复、指标和告警。日志和事件禁止保存 Prompt 原文、参考图内容、API Key、管理凭证和原始供应商响应体。

### 8.4 `instance_leases`

```text
id
instance_id
task_id
lease_status
tenant_id
acquired_at
released_at
last_observed_status
last_observed_at
```

实例只有同时满足以下条件才能再次分配：

```text
没有 active lease
最近任务 release_status = released
实例状态明确为 shutdown
```

## 9. LumenX 侧改造边界

### 9.1 新增中性执行接口

建议在 Core 或模型执行层增加中性接口，由本地后端和远程 Gateway 后端分别实现：

```python
class H3ExecutionBackend(Protocol):
    def health(...)
    def models(...)
    def create(...)
    def get(...)
    def cancel(...)
    def download_output(...)
```

Local Backend 包装当前 `H3Queue`、`XiangongyunClient` 和 `ComfyH3Client`。Remote Backend 只负责调用 Gateway，不直接修改 Studio 或 Atelier 状态。

### 9.2 LumenX 必须保存

```text
lumenx_request_id
lumenx_attempt_id
gateway_task_id
contract_version
request_fingerprint
model
normalized_parameters
input_media_digests
submitted_at
last_polled_at
output_media_ref
output_sha256
generation_status
release_status
```

这些信息不能只保存在 Studio 分镜节点中。

### 9.3 远程输出写回

LumenX 下载 Gateway 输出后必须：

1. 写入临时文件
2. 限制最大文件大小
3. 校验 MIME 和 MP4 文件头
4. 使用 `ffprobe` 检查视频流、分辨率、时长和音轨
5. 校验 Gateway 返回的 SHA-256
6. 写入 LumenX managed media
7. 原子生成 `media_ref`
8. 写回 Studio 任务或 Atelier 候选
9. 保存输出版本和来源 attempt

如果写回失败，LumenX 不报告本地媒体成功。Gateway 任务仍保持可查询，后续可以继续取回同一输出。

## 10. 分阶段实施路线

### G0：合同和边界冻结

**目标**：固定 Gateway 是执行后端，不是第二个 LumenX 产品状态服务。

**交付物**：

- Gateway ADR
- 状态所有权表
- OpenAPI
- JSON Schema
- 错误码表
- 状态机图
- 字段映射表
- Gateway Mock
- 正常和失败状态样例

**必须覆盖**：

- 正常排队
- 实例开机中
- ComfyUI 未就绪
- prompt 已提交
- prompt 响应丢失
- 推理失败
- 输出下载失败
- 输出校验失败
- 输出已持久化但释放未确认
- 释放响应丢失
- 取消前未提交
- 取消时已提交
- 幂等重放和幂等冲突
- Gateway 重启恢复

**验收门禁**：

- 每个状态都能分别解释生成和释放
- `unknown` 不序列化为金额 0
- 不接受实例 ID、ComfyUI 地址和工作流 JSON
- Mock 可供 LumenX 离线调用

### G1：LumenX 适配层

**目标**：LumenX 可以调用 Mock Gateway，不连接真实 GPU。

**状态**：Core 适配层和 [Atelier 手动视频候选](../../1-api-reference/atelier-h3-gateway.md) 已接入。应用显式注入运行时后可用。

**交付物**：

- `H3ExecutionBackend` 接口
- Local Backend 兼容包装器，保持现有 H3 调度器为委托方
- Remote Gateway Backend 和 HTTPS Gateway HTTP client
- Gateway token 仅保存在进程内，不进入回执或项目 JSON
- 任务回执持久化
- 状态查询、取消和原任务恢复
- 输出下载、哈希/大小校验和 managed media 导入
- 输出写回前的 prepared proof

Atelier 使用 G1 GatewayClient，由项目 ledger 独占 attempt、任务身份和发布证明。独立 JSON 回执存储不参与 Atelier 执行。Studio 路由、真实供应商和 Gateway 服务端未切换。

**验收门禁**：

- 同一幂等键只产生一个 Gateway task
- LumenX 重启后可以继续查询
- `running` 状态不会重复创建
- 输出校验失败不会写入正式项目媒体
- Local Backend 既有回归不受影响
- Studio 和 Atelier 不互相依赖

### G2：Gateway 离线状态机

**目标**：不依赖真实仙宫云实现 Gateway API、worker 和持久化状态机。

**状态**：已完成[独立离线服务](../../../services/h3_gateway/README.md)。G2 把版本、请求与 attempt ID、模型、输入摘要和参数保存在 `normalized_request_json`，输出证明保存在 `task_outputs.metadata`。单实例管理、ComfyUI 和对象存储均为 PostgreSQL 支持的本地替身。`unconfirmed` 保留租约并写入事件，等待人工核对。

**交付物**：

- PostgreSQL schema
- Gateway API
- worker
- 实例租约
- 幂等实现
- ComfyUI mock
- 仙宫云管理 API mock
- 受控对象存储 mock
- 故障注入测试
- Gateway 重启恢复测试

**验收门禁**：

- `/prompt` 响应未知不会重复提交
- 释放响应未知不会盲目重放
- `release_unconfirmed` 实例不能再次领取
- 输出未持久化不能进入 `succeeded`
- 两个 worker 不能同时执行一个任务
- 异常统一映射为结构化安全错误

### G3：真实 H3 runtime 接入

**状态**：已实现[真实适配器与内部部署配置](../../../services/h3_gateway/README.md)，仅做隔离验证。固定单实例 Pinngoo ComfyUI 和 SSH 回环隧道，首批限定单图 5 秒 768p 带音频。PostgreSQL 持久化输出和版本绑定，未知操作不重放。真实连接、GPU 出片与费用释放待 G4。

**目标**：Gateway 连接真实仙宫云 H3 runtime，但暂不开放普通用户。

**交付物**：

- `services/xiangongyun_h3` 部署配置
- Gateway 到 runtime 的受控内网或 loopback 连接
- 实例和 ComfyUI 就绪探测
- 版本化 workflow profile
- 持久化输出目录或对象存储
- ffmpeg/ffprobe 校验
- 管理 API 白名单
- runtime、工作流和 Gateway 版本绑定

**运行约束**：

- runtime 不暴露公网
- Gateway 不接受外部传入 runtime 地址
- 未通过硬件验收的 profile 不进入 `/v1/models`
- H3 模型和工作流版本可追溯

**验收门禁**：

- `/v1/health` 不开机、不创建实例
- 输出 hash 与实际文件一致
- 单镜任务不重复提交
- 释放状态可以独立读回
- 日志不包含密钥、Prompt 和参考图内容

### G4：单实例预发布

**状态**：已实现[不开机预检、单任务约束和验收记录](../../../services/h3_gateway/README.md)。本机 PostgreSQL 专库、Gateway API 与独立凭证/专用实例配置已就绪，生产 Studio 已排除该专用实例；一次真实单任务已 `succeeded`/`released`，输出哈希、媒体规格、释放确认与脱敏日志复核通过。实际 POST 次数与人工介入待补录，费用保持未知；库存不足时预检保持 `blocked`，模型展示与生产切换未开启。2026-12-21 已补充 G4 后续生产部署模板（[deploy/h3-gateway](../../../deploy/h3-gateway/README.md)，包括 systemd、Nginx、Pinngoo 容器入口回环转发、分角色环境模板、最小数据库授权）与只读 HTTPS 部署核验脚本；生产主机已部署固定提交发布目录、专用用户、数据库角色/schema/最小授权、分开的环境文件及未启用的 systemd 单元，两侧本地与只读远端预检通过，临时回环 API 健康/鉴权/模型隐藏/未知任务探针后已停止。生产 HTTPS 域名/TLS、Nginx 站点、入口转发启用、常驻 API、付费 worker 与 G5 路由/告警仍未启用，生产默认仍为本地后端。

**限制**：

```text
白名单账号
单个实例
单任务在途
单镜或少量镜头
一张参考图
5 秒
768p
自动释放
```

每批记录：

```text
LumenX request ID
LumenX attempt ID
Gateway task ID
ComfyUI prompt ID
实例 ID
实际提交次数
输出 hash
输出媒体规格
生成、持久化和释放耗时
费用状态
人工介入情况
```

**必须验证**：

1. 幂等重放不会创建第二个任务
2. 创建响应丢失可以恢复原任务
3. prompt 响应丢失不会重新提交
4. LumenX 重启后可以继续查询
5. Gateway 重启后可以继续执行
6. 输出持久化完成后才释放 GPU
7. 释放后输出仍可下载
8. 释放未确认阻止实例复用
9. 费用未知不会显示为 0
10. 日志无密钥、Prompt 和参考图泄露

### G5：受控生产切换

2026-12-21 已完成 G4 后续生产部署模板、只读核验脚本和生产主机未启用后端准备（发布目录、专库/角色、系统用户、环境文件与未启用 unit）。用户已明确暂停 G5，生产 API/worker/入口转发保持 inactive，不配置生产 HTTPS 入口，不启用 G5 产品路由配置、白名单、监控告警与回滚演练；生产仍默认本地后端。后续如需恢复，须重新确认访问方式、门禁与计费授权。

生产默认仍使用本地后端，通过显式配置选择 Gateway：

```text
XIANGONGYUN_EXECUTION_BACKEND=local
XIANGONGYUN_EXECUTION_BACKEND=gateway
```

也可以按账号和项目配置白名单。生产门禁包括：

- 连续多批无重复提交
- 已提交任务均可按原 ID 恢复
- 所有输出有 hash 和规格记录
- 释放结果可确认或进入告警
- Gateway 和 LumenX 重启恢复通过
- 已完成回滚演练

回滚只切换执行后端路由：

```text
gateway → local
```

已有 Gateway 任务继续允许查询和取回，不能通过回滚删除或重置任务。

### G6：能力扩展

只有 G5 稳定后，才逐项考虑：

```text
15 秒
1080p
多参考图
多实例并发
实例池
个人账号 Connector
```

每项规格必须单独完成能力声明、参数校验、费用语义、媒体校验、释放验证、故障注入和真实小批量验收。

## 11. 重试和恢复规则

### 可以重试

- Gateway 明确返回 `retryable=true`
- 429
- 尚未接纳的 503
- 创建请求网络失败，但沿用同一个幂等键
- 查询请求的短暂网络失败
- 输出下载的可重试网络错误

### 不得自动重试

- 已提交推理后的创建请求
- 已知 `prompt_id` 但 history 查询暂时失败
- 释放请求结果未知
- 输出结果未知
- 参数校验失败
- 预算或库存不足
- `release_unconfirmed`
- 无法确认实例是否启动

### Gateway worker 恢复

```text
queued
  恢复调度

instance_boot
  查询实例状态，不能凭旧快照重新开机

instance_ready
  重新探测服务，不重复创建实例

comfyui_submit
  prompt_id 不存在时进入提交不确定状态
  已有可靠回执时继续查询

inference
  只按 provider_task_id 或 prompt_id 查询

output_fetch
  检查临时文件和输出对象，必要时续传

output_persisted
  保留成功输出，继续释放 GPU

release_requested / release_confirming
  继续确认，失败则进入 unconfirmed
```

## 12. 观测和告警

应记录以下指标：

```text
task_admitted_total
idempotency_replay_total
idempotency_conflict_total
task_uncertain_total
instance_boot_duration_seconds
comfyui_ready_duration_seconds
inference_duration_seconds
output_fetch_duration_seconds
output_persist_duration_seconds
release_request_duration_seconds
release_confirm_duration_seconds
release_unconfirmed_total
duplicate_submit_blocked_total
gateway_restart_recovery_total
output_validation_failed_total
```

必须对以下情况告警：

- `release_unconfirmed` 持续增加
- 单个实例长时间无法确认释放
- 同一任务出现多个 provider submit 记录
- 任务长时间停留在 `instance_boot` 或 `inference`
- 输出持久化失败率上升
- 数据库与对象存储状态不一致
- 查询身份缺失

日志允许包含任务 ID、attempt ID、阶段、状态、安全错误码和耗时。禁止包含 Prompt、参考图内容、API Key、管理凭证、原始供应商响应和完整工作流 JSON。

## 13. 推荐提交切片

下表 C 编号仅用于拆分提交，阶段验收沿用第 10 节 G0–G6。

| 切片 | 内容 | 主要验收 |
|---|---|---|
| C0 | ADR、OpenAPI、状态机、错误码 | 文档检查和 Mock 样例 |
| C1 | H3 外部任务合同投影 | 本地 H3 状态不变 |
| C2 | `H3ExecutionBackend` 和本地包装 | 本地回归通过 |
| C3 | Remote Gateway Mock Backend | 离线创建、查询、取消、下载 |
| C4 | LumenX 回执和恢复 | 不重复创建、不重复提交 |
| C5 | Cateway API 和 PostgreSQL schema | 幂等、租约、状态持久化 |
| C6 | Cateway worker | 故障注入和重启恢复 |
| C7 | 输出对象和媒体校验 | hash、ffprobe、managed media |
| C8 | 真实 runtime 连接 | 单实例灰度 |
| C9 | 白名单生产 | 连续批次和回滚演练 |
| C10 | 能力扩展 | 每个规格独立验收 |

## 14. 最终完成标准

- LumenX 本地仙宫云 H3 路径仍可独立运行
- Gateway 可作为可选远程执行后端
- 两条路径使用一致的生成和释放语义
- Gateway 不拥有 Studio 或 Atelier 产品状态
- 同一幂等键不会创建第二个付费任务
- 已知提交任务恢复时不会重新提交
- 输出持久化后才允许报告生成成功
- 输出导入 LumenX 前经过大小、格式、hash 和媒体规格校验
- 生成成功和 GPU 释放确认分别展示
- `release_unconfirmed` 阻止实例复用并触发告警
- Gateway 和 LumenX 重启后都能恢复原任务
- 费用未知显示为未知，不显示为 0
- Gateway 不暴露实例、ComfyUI 和供应商管理细节
- 所有异常路径有离线测试
- 生产切换可以通过路由配置回滚
- 未经过硬件验证的规格不会因为 Gateway 能力声明而自动开放产品能力

本计划是架构和实施文档，不代表 Gateway 已实现，也不代表 `services/xiangongyun_h3` 已通过完整硬件或生产验收。
