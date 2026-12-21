---
status: accepted
date: 2026-12-21
reviewed: 2026-12-21
decision_source: H3 Gateway G0 实施切片；遵循 ADR-0005 与 ADR-0006
---

# H3 Gateway 作为远程执行后端，保留 LumenX 产品状态所有权

规范职责：定义 H3 Gateway G0 的合同和边界。实现状态见 [执行台账](../EXECUTION-STATUS.md)，完整演进计划见 [H3 Gateway 演进实施计划](../../../deliverables/h3-gateway-evolution-plan.md)。`accepted` 表示架构决定已采纳，不表示所有后续 Gateway 能力已经实现或通过真实 H3 验收。

## 决定

LumenX 为 H3 定义版本化的远程执行合同。Gateway 负责远程任务、ComfyUI/provider 回执、GPU 实例租约、输出暂存和释放确认。LumenX Studio、Atelier 和 Core 继续拥有产品任务、用户权限、候选采纳、执行 attempt 以及最终 managed media 身份。

Gateway 是可选的远程执行后端。现有本地仙宫云 H3 后端继续保留，不要求先迁移或关闭本地路径。

```text
LumenX product state
        │
        ▼
Core H3 execution contract
        │
        ├── Local Xiangongyun H3 backend
        └── Remote H3 Gateway backend
```

## 状态边界

- LumenX 保存 `lumenx_request_id`、`lumenx_attempt_id`、`gateway_task_id`、合同版本、请求指纹、输入媒体摘要、输出媒体身份和产品写回状态。
- Gateway 保存远程执行阶段、`provider_task_id`、ComfyUI `prompt_id`、实例租约、远程输出对象和释放确认状态。
- Gateway 不直接写 Studio/Atelier 项目，不替代产品候选采纳，也不把远程 URL 直接变成 LumenX 永久媒体身份。
- `prompt_id` 不作为 LumenX 产品合同字段。LumenX 只通过 `gateway_task_id` 查询远程任务。

## 可靠性规则

- 同一租户下相同幂等键和相同请求指纹返回原任务。
- 相同幂等键和不同请求指纹返回 `idempotency_conflict`。
- 已提交或无法排除已提交的推理只查询原任务，不自动重发。
- 输出在 Gateway 持久化并完成 hash/媒体规格校验前不能报告生成成功。
- 生成状态和 GPU 释放状态分开表达。
- `release_unconfirmed` 阻止实例复用并触发告警。
- 未知费用使用 `unknown` 和空金额，不用 `0` 伪造确定账单。
- 取消只停止后续调度。已提交的推理继续按原任务查询并完成释放收尾。

## 取舍

先建设独立 Gateway，再改造 LumenX Provider 会形成第二套任务事实源，并削弱本地优先路径。因此 G0 先在 LumenX Core 落地纯合同和离线 Mock，再实现 LumenX Remote Backend，最后才连接真实仙宫云 runtime。

首期不引入 Kafka 或完整分布式调度平台。Gateway 的生产实现可以使用 PostgreSQL、状态表和隔离 worker，等实际并发和多租户需求超过单机约束后再评估消息系统和多 Gateway 故障转移。

## G0 范围

G0 交付：

- `src/core/h3_gateway_contract.py` 中的严格版本化合同、状态、错误码和请求指纹
- `src/core/h3_gateway_mock.py` 中的无网络、无供应商、无 GPU Mock
- `docs/1-api-reference/h3-gateway-v1.openapi.json`
- `docs/1-api-reference/h3-gateway-v1.schema.json`
- 合同、幂等、提交未知、输出持久化、释放未确认、取消和重启快照恢复测试

G0 不包含：

- 真实 HTTP Gateway 服务
- PostgreSQL schema 或 worker
- 仙宫云 API 调用
- ComfyUI 调用
- GPU 创建、开机、推理或释放
- Studio/Atelier 业务接线

## 验证边界

G0 的通过证据只能证明合同和 Mock 的离线行为。它不能证明真实仙宫云 H3 模型、硬件、供应商接口、网络、费用或生产释放流程可用。真实 runtime 接入必须在后续切片单独验收。
