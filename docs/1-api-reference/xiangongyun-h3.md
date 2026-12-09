# 仙宫云 H3 (MiniMax H3 Self-Hosted) API Reference

- **Source URL**: `https://api.xiangongyun.com/open`
- **Capture Date**: `2026-11-24`
- **Provider**: `xiangongyun` (仙宫云)
- **Family**: `xiangongyun`
- **Model**: `h3-video` / `xiangongyun-h3-i2v` / `xiangongyun-h3-r2v`

## 1. Overview
仙宫云是按小时租赁的私有 GPU 算力云平台（提供 RTX 4090 / 4090D 等算力节点）。
MiniMax H3 自部署量化版（`minimax_h3_selfhost`）部署于仙宫云 GPU 实例上，作为 LumenX 算力分层中的草稿层与对白音画一体试产工具。

## 2. Supported Capabilities
- **I2V (Image-to-Video)**: 首帧驱动视频生成，支持原生音画对白生成。
- **R2V (Reference-to-Video)**: 支持 1~9 张角色/场景多参考图驱动视频生成。
- **Resolutions**: 768p (默认原生分辨率), 1080p
- **Durations**: 3 ~ 15 秒（默认 5 秒）
- **Audio**: 原生立体声及对白口型同步

## 3. OpenAPI Authentication & Instance Management
- **Base URL**: `https://api.xiangongyun.com`
- **Auth**: `Authorization: Bearer <XIANGONGYUN_ACCESS_TOKEN>`
- **Endpoints**:
  - `GET /open/whoami`: 查询账户昵称、手机号及 UUID
  - `GET /open/balance`: 查询账户余额
  - `GET /open/instances`: 查询 GPU 实例池状态（`name`, `gpu_model`, `status: running/stopped`, `price_per_hour`）

## 2026-12-09 生产限定灰度验收通过

仅通过生产影伴 Studio 提交一次 `POST /projects/{id}/xiangongyun/batch_generate`，返回 HTTP 200。逐镜分辨率修复上线后，单镜请求使用 `xiangongyun-h3-r2v`、5 秒、`768p`、已保存分镜参考图、自动释放和客户端幂等键。未使用 Pinngoo 网站提交，也未重发生成或关机请求。

| 核对项 | 生产实测结果 |
| --- | --- |
| 接纳与完成 | 批次 `0d602ef2-66cf-4539-bbea-5d371a54f450` 完成 1/1，无错误；影伴任务 `8dd9408f-3c52-406b-97b0-c007c1663558`，ComfyUI 原任务 `d506b14a-a1ef-49fe-900a-36e925eae6da`。 |
| 原始 MP4 | 保留 `video_h3_8dd9408f-3c52-406b-97b0-c007c1663558.mp4`。`ffprobe` 实测 H.264、1344×768、5.166667 秒、124 帧，含 AAC 音轨。 |
| 分镜写回 | 持久化项目修订 22 中，镜头 `frame_aa10ccd0` 的视频路径和 `selected_video_id` 均指向本次结果。 |
| GPU 释放 | 影伴原批次为 `done` / `released`；仙宫云独立读回既有单卡 RTX 4090 D 24 GB 实例 `wtk4sbzl1iq2apfk` 为 `shutdown`。 |
| 费用 | 验收前余额 ¥12.93417784；确认释放并关闭灰度后余额 ¥12.78166696，净扣款 ¥0.15251088。此数值为账户余额差额，不是供应商逐项账单或未来报价。 |
| 收尾 | 限定灰度已关闭，服务重启后健康检查通过，无遗留定时巡检。 |

这次验收只覆盖既有实例上的单镜 5 秒 ComfyUI R2V，不代表其他时长、分辨率、多参考图、并发或原生 Ref2VA 已通过生产验收。完整取证见[执行台账](../agents/context/lumenx-first-principles/EXECUTION-STATUS.md)。

## 预发布顺序执行（离线验收）

预发布接纳仍将新批次写入隔离队列，并保存在 `admission_held`。`H3Queue.tick_staging` 由离线测试显式调用，并注入算力和 ComfyUI 替身。默认调度及应用启动流程都不会派发这类记录。关闭接纳开关后，已接纳的原批次仍可按原回执收尾。

离线验证了同一项目的两批顺序执行。第一批保存 ComfyUI 回执后重开 SQLite，继续读取原任务并模拟写回；下一批须等原实例独立读回 `shutdown`。供应商提交结果不明时保留原批次及预算占用，不重复发送。库存变化导致明确未启动时，记录零费用并解除阻塞。已结束批次在当日账单金额缺失时仍按估算额计入日预算；这项占用不代表已核对真实费用。

相关隔离回归 85 项通过。该切片没有接入真实预发布算力或应用 worker，原片、实际费用和关机仍需另行真机验收。

## 预发布重复接纳与预算门禁（已实现，离线验证；未接生产）

预发布接纳现在支持同一项目的顺序重复接纳。第一批必须处于 `done` 且 `release_status=released`，第二批才会接受；释放未确认、批次仍在途或接纳记录不完整时拒绝新批次。相同幂等键和指纹继续返回原回执，同键异参继续冲突。预发布队列仍停在 `admission_held`，禁止启动 worker，因此这里验证的是可重复接纳状态和门禁，不是第二次真实生成。

接纳前要求显式配置单批预算、日预算和本批估算费用。预算按未完成批次的预留额及当天已记录的实际扣款累计，超出任一门槛即拒绝，且在项目任务提交前返回。离线替身覆盖单批超限、日预算超限和预算拒绝时不写入任务。预算字段只存在预发布配置，生产灰度和旧入口不读取。

离线回归共 **82 项通过**，覆盖重复接纳、释放前拒绝、预算门禁、幂等、并发、恢复、正式 pilot 一次性约束，以及现有 H3、调度、管理端和 ComfyUI 回归。验证命令：`.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_xiangongyun_staging_admission.py tests/test_xiangongyun_h3.py tests/test_xiangongyun_scheduler.py tests/test_xiangongyun_manager.py tests/test_xiangongyun_comfyui.py -q`。本切片未改生产、未启用预发布配置、未调用真实供应商、未开机、未提交生成请求。
