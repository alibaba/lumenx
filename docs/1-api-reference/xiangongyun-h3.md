# 仙宫云 H3 (MiniMax H3 Self-Hosted) API Reference

- **Source URL**: `https://api.xiangongyun.com/open`
- **Capture Date**: `2026-11-24`
- **Provider**: `xiangongyun` (仙宫云)
- **Family**: `xiangongyun`
- **Model**: `h3-video` / `xiangongyun-h3-i2v` / `xiangongyun-h3-r2v`

## Native Ref2VA rebuild — 2026-12-04

This is a new inference runtime for Xiangongyun, not a new catalog entry or a verification of the older integration below. It does not change defaults, routing, or UI visibility. The first scope is image-reference R2V at 768p (short edge), 4–15 s, served by SGLang; no 1080p or 3-second support is claimed for this route.

- **Weights:** [official model metadata](https://huggingface.co/api/models/MiniMaxAI/MiniMax-H3) reported revision `12253298adb81e36757eabebb81d2ba1c0cc70cc`. The [pinned Ref2VA directory](https://huggingface.co/MiniMaxAI/MiniMax-H3/tree/12253298adb81e36757eabebb81d2ba1c0cc70cc/Ref2VA) includes a 13-shard transformer, 14-shard text encoder, audio/video VAEs, and tokenizer/processor files. File names verified from metadata; weight bytes were not downloaded or checked.
- **Runtime:** [SGLang v0.5.23](https://github.com/sgl-project/sglang/releases/tag/v0.5.23) identifies the NVIDIA CUDA 13 image; [Docker Hub manifest metadata](https://hub.docker.com/v2/repositories/lmsysorg/sglang/tags/v0.5.23) identifies `linux/amd64` digest `sha256:f7876bef696ccf9cf75a2bf7ccb82970f5fac577f082fb8ca95c9a59d2160eb5`. The [versioned cookbook](https://github.com/sgl-project/sglang/blob/v0.5.23/docs/cookbook/diffusion/MiniMax/MiniMax-H3.mdx) and [MiniMax launch example](https://github.com/MiniMax-AI/MiniMax-H3/blob/199b7d0e1fd95e7b3eafa8c15eca692534142427/README.md) document the native variant and 768p pipeline. The official launch example uses four GPUs, and its reference request is 5 s; it is not evidence for this project's 15 s target on a single 4090 D 48 GB.
- **License:** [MiniMax H3 Community License Agreement, pinned to the weight revision](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/12253298adb81e36757eabebb81d2ba1c0cc70cc/LICENSE), dated 2026-08-02. Sections I–II and V exclude the EU, UK, Republic of Korea and US; V.4 also restricts use, reproduction, modification, distribution and display of outputs outside the applicable territory. Section IV requires prominent “MiniMax H3” labeling in the commercial UI and prior written authorization when yearly revenue from commercial products/services exceeds US$20 million (or equivalent). Section III requires providing the agreement to downstream recipients/users, marking modified files, and a `NOTICE` for distributions other than Hosted Services. Section V and Exhibit A require downstream binding use terms, notice to users, safeguards, a reporting mechanism and a response process for third-party generation services. Do not infer global redistribution or service rights from the location of the GPU.
- **Project boundary:** build a runtime without weights and bind the inference server to loopback. Keep Studio disabled pending the authenticated gateway, production license/compliance checks and hardware acceptance. External source archive and Context Hub sync were not performed.

## Historical integration (not the native Ref2VA contract)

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

## 预装 WebUI 实测（手动流程，不是 API）

[MiniMax H3 影视工作台 WebUI 版](https://www.xiangongyun.com/image/detail/4fb5b2d9-8d75-469c-bd24-47f657993f15) 已用单张 RTX 4090 D 48 GB 直接生成一条 15 秒正式文生视频，无需安装运行时。该次约 43 分钟，控制台报价 ¥3.49/小时，不代表性能或费率承诺。推荐 768p 档裁成 1344×756；原片视频流 15.000 秒、24 fps、360 帧，自动场景检测未见疑似硬切，尚缺目视确认。测试 GPU 已释放。未验证此镜像的原生推理 API、无 ComfyUI 后端或 15 秒 Ref2VA。Studio 手动入口可导入原片作为候选，但不会自动部署、转发素材、点击生成或改用该镜像的私有接口。

## ComfyUI 托管批次（显式启用，生产限定单镜已验收）

默认仍使用旧路线。设置 `XIANGONGYUN_H3_BATCH_PROTOCOL=comfyui` 并通过 `XIANGONGYUN_H3_COMFYUI_PROFILE` 指向服务端只读 JSON；可选 `XIANGONGYUN_H3_COMFYUI_TOKEN` 为独立推理凭证。`profile` 包含 `image_id`、`port`、API 格式 `workflow`、`slots`（`prompt`、`seconds`、有序 `references` 及 `short_edge` 或 `width`/`height`）、`durations`、`resolutions`（档位对应的短边像素）、`output_node`、`output_key`。尺寸分两槽时以 `dimensions` 配置每档的宽高。批次仅接纳已保存的本地 R2V 参考图，且必须开启自动释放。未配置 `min_references` 时，参考图数量须等于槽位数。

[同镜像候选配置](../../config/xiangongyun/h3_comfyui_pinngoo.json) 源自「Pinngoo H3 真人电影感 采样+高清化」预装工作流的 API 导出。端口为 8188；候选接纳 1–6 张参考图及 5 秒、15 秒的 1344×768 请求。使用标准 `LoadImage` 读取影伴上传文件，剪除未使用的参考节点与连线，由 VHS 节点 `270` 的 `gifs` 条目读回 MP4。配置默认不启用；该配置已通过下文的一次生产单镜 5 秒 R2V 验收，旧的本地替身回归不作为生产证据。未由此验收 15 秒、多参考图或并发。

标准 ComfyUI 请求链为 `/object_info`、`/upload/image`、`/prompt`、`/history/{prompt_id}`、`/view`；用户无需上传工作流。仅使用配置指定的原片，不把高清化分支作为原片。测试模板不可用于生产。

## 线上限定灰度（单次验收通过，灰度已关闭）

平台模式不使用全局 `XIANGONGYUN_H3_BATCH_PROTOCOL` 切换项目。仅当 `XIANGONGYUN_H3_COMFYUI_PILOT_ENABLED=1` 且服务端 `PILOT_ACTOR`、`PILOT_PROJECT`、`PILOT_INSTANCE`（同为 `XIANGONGYUN_H3_COMFYUI_` 前缀）匹配时才启用。指定测试账号与项目关停灰度后拒绝新批次，其他入口保留旧协议。保持 profile 与凭证不变，已受理且已开机的批次仍按持久化协议处理原任务与释放；切勿通过还原队列来回滚。

仅接纳一镜、5 秒、1344×768、指定既有实例、自动释放及明确的客户端幂等键。同一项目成功接纳后，不同键不得开启下一批；缺货不留队等候。`GET /projects/{id}/xiangongyun/status` 对授权项目报告协议、工作流摘要及灰度算力阻塞原因。关机实例不探测推理端。

生产 headless 实际读取数据目录下的 `config.json`（线上为 `data/config.json`）；仅改 `.env` 或看到页面模型显示「仙宫云 H3 R2V」不代表已进入灰度。提交前必须用同一登录会话在绑定项目读取状态，确认返回 ComfyUI 灰度能力、匹配的指定实例已 `shutdown`、无在途批次且无阻塞。若状态只返回普通实例列表或没有灰度能力，不要点击生成：此时请求可能进入旧 worker 的 300 秒等待路径，未触达 ComfyUI。

费用门禁要求实例已关机、绑定单张 RTX 4090 D 24 GB、机房明确，且小时费率不高于 ¥2.39/小时，账户余额至少覆盖两小时该费率，库存明确匹配同机房。供应商若返回实例级含镜像费恢复报价（`restore_quote`，`currency=CNY` 且 `includes_image_fee=true`）则优先采用；公开 API 未提供该字段时改用实例自身的 `price_per_hour` 作为上限依据，并在跑完后核对实际扣费。公开部署报价和汇总库存均不放行。费用门禁为小时费率与余额下限约束，不是总费用上限。

## 生产部署与验收流程

### 当前结论

生产版已通过限定范围的 ComfyUI 单镜 5 秒、768p R2V 验收。最新一次复测在实例在线期间确认了 ComfyUI 执行成功、原片写回与自动释放，详见[实时日志复测](#同日实时日志复测限定灰度已关闭)。限定灰度已关闭，默认使用旧协议。

生产灰度门禁兼容供应商只返回 `data_center_name` 而缺少 `data_center_id` 的实例响应，但只有库存接口按同名机房、同型号、24 GB 显存和正库存唯一解析出数值机房 ID 时才放行。

### 上线前检查

- [ ] 以生产当前提交为基线，重新导出 H3 专用候选补丁并通过 `git apply --check`，确认不包含无关前端、Atelier、LLM 或个人配置改动。
- [ ] 运行 H3 管理端、ComfyUI、调度恢复和释放回归，记录完整命令、退出码和测试数量；至少包含 `release_pending` 单次补发、`release_unconfirmed` 禁止重放、1800 秒就绪上限和真实工作流 graph 校验。
- [ ] 校验 `config/xiangongyun/h3_comfyui_pinngoo.json` 的 SHA-256，并确认 profile 中镜像、8188 端口、节点槽位、1344×768 尺寸和输出 `gifs` 未被改写。
- [x] 在生产环境只读核对仙宫云账号、余额、既有实例、GPU 型号、同机房库存和实例小时费率。生产上线不创建新实例，不扩大 GPU 费用范围。
- [x] 准备平台灰度变量 `XIANGONGYUN_H3_COMFYUI_PILOT_ENABLED`、`PILOT_ACTOR`、`PILOT_PROJECT`、`PILOT_INSTANCE`、profile 路径和独立 ComfyUI 凭证。当前 `XIANGONGYUN_H3_COMFYUI_PILOT_ENABLED=0`，凭证只写入受控环境，不进入聊天、日志或仓库。
- [x] 只读复核目标实例缺少数值 `data_center_id` 时，库存接口按同名机房、同型号、24 GB 显存和正库存唯一解析出 `data_center_id=1`；目标实例仍为 `shutdown`，灰度门禁通过，未开机、未提交。
- [ ] 开启灰度前再次核对旧批次与目标实例互斥，并确认一次提交的客户端幂等键。
- [ ] 确认数据库备份、当前服务配置备份、候选文件包和回滚包均可读；确认生产只有一个 H3 调度写入进程。

### 部署顺序

1. 先部署代码和 profile，保持 `XIANGONGYUN_H3_COMFYUI_PILOT_ENABLED=0`，验证服务启动、健康检查、旧 H3 路线和非灰度项目不受影响。
2. 只对指定测试账号、指定项目和指定既有实例开启灰度变量，其他项目继续使用旧协议；灰度配置只允许一镜、5 秒、1344×768、自动释放和幂等键。
3. 只读检查灰度状态接口，确认协议、工作流摘要、实例匹配、费用门禁和库存阻塞原因均与现场一致。关机实例不探测推理端口。
4. 由 Studio 发起一次灰度批次，提交前保存请求参数和客户端幂等键。结果不明时只查询原批次和 ComfyUI 原 prompt，不重发。
5. 成功后核验原始 MP4 的 H.264、1344×768、时长、帧数、音轨和项目任务写回；再独立查询仙宫云确认实例为 `shutdown`，记录实际扣费与余额差额。
6. 通过单次验收后再决定是否扩大账号或项目范围。扩大范围前重新核对供应商镜像、许可证、库存、费率和并发模型。

### 回滚和停止条件

- 任何 profile、镜像、端口、节点 schema、输出格式或尺寸校验失败，保持灰度关闭并回滚候选文件。
- 开机状态不明、ComfyUI 就绪探测超时、批次回执不明、`/prompt` 已提交但原任务无法查询，停止后续提交，保留实例隔离，禁止自动重试。
- MP4 规格不符、项目写回不完整、实际扣费超出上限或 GPU 释放无法独立确认，立即停止扩大灰度。回滚代码前先保留批次、原任务、媒体和供应商状态证据。
- 回滚仅关闭灰度变量并恢复旧协议代码和配置。已受理批次继续按持久化协议查询和释放，不通过删除队列记录或回滚数据库来取消外部任务。
- 生产恢复到旧版本后执行健康检查、旧 H3 路线 smoke test、队列读回和实例状态读回，并记录回滚后的版本与证据。

### 发布后观察

上线首个灰度批次期间只允许一个在途批次，观察实例启动时长、ComfyUI 就绪时间、`/prompt`/`/history`/`/view` 错误、原片规格、项目写回、实际余额变化和 GPU 释放。1800 秒是当前同镜像实例的实测余量，不是供应商 SLA；连续验收前不得缩短或扩大并发。

## 2026-12-09 生产灰度测试结果

- Studio 已登录并从项目 `0afe756a-6f6e-4fd1-aac6-43806c1633ea` 发起一次唯一的 5 秒 H3 灰度提交，选择 1 镜、768p、自动关机和仙宫云批量入口。生产服务收到 `POST /projects/{id}/xiangongyun/batch_generate`，返回 HTTP 400。
- 失败原因：分镜校验发现批量请求没有携带参考图片 URL。服务没有创建 batch ID、provider task ID 或提交回执，没有启动 GPU，没有生成 MP4，也没有写回视频任务。按一次提交约束没有重试。
- 提交后的独立供应商读回显示目标实例 `wtk4sbzl1iq2apfk` 仍为 `shutdown`，余额为 ¥12.96162784，浙江一区 RTX 4090 D 24 GB 可用 7 张。灰度开关已关闭，服务重启后为 active。
- 单次复测：已在生产发布参考图修复。Studio 在无标签参考图时把已保存的当前分镜图放入 `reference_image_urls`；后端优先使用显式列表，其次解析提示词标签，最后回退到已保存的活动 T2I 或分镜图。R2V 不以 `image_url` 作为参考输入，原有 ComfyUI 项目媒体校验不变。
- 复测仅从 Studio 提交一次，真正进入灰度路由，但返回 HTTP 422，未通过单镜 5 秒、1344×768、指定实例、自动释放及幂等键的组合校验。实际请求体未保留，尚未定位具体失败字段，也未验证生产参考图接纳。队列无记录、未开机、未重发；独立查询显示实例仍为 `shutdown`，余额前后均为 ¥12.93417784。Headless 服务实际读取的灰度配置已关闭，重启后健康。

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

### 同日新项目复验（限定灰度已关闭）

在另一个生产测试项目，通过影伴 Studio 向同一批量入口仅提交一次单镜 `xiangongyun-h3-r2v` 请求（5 秒、`768p`、已保存参考图、客户端幂等键、自动释放），返回 HTTP 200；未重发生成或关机请求。

| 核对项 | 新项目实测结果 |
| --- | --- |
| 接纳与完成 | 原批次 `be8eccec-a26f-4e65-a6e0-d82890b2b60b` 完成 1/1；影伴任务 `84c07974-c2f5-436d-a6b4-c19ebaed4408`。 |
| 原始 MP4 | 保留 `video_h3_84c07974-c2f5-436d-a6b4-c19ebaed4408.mp4`。`ffprobe` 实测 H.264、1344×768、5.166667 秒、24 fps、124 帧，含 AAC 音轨。 |
| 分镜写回 | 项目修订 7 中，完成的任务与候选视频已关联到 `frame_ab28b124`；分镜的 `selected_video_id` 和 `video_url` 仍为空，即候选已写回，但未自动选片。 |
| GPU 释放 | 北京时间 19:22:12 供应商仍为 `shutdown_backing_up`，不能视为已释放；19:27:59 独立读回原实例 `shutdown`，同时原批次为 `done` / `released`，确认释放。 |
| 费用 | 试跑前余额 ¥12.56207158，确认释放并关闭灰度后（19:30:37）余额 ¥12.40881468，账户净扣款 **¥0.15325690**。这是实测余额差，未取得供应商逐项账单，不能确认单批费用构成或用作报价。 |
| 收尾 | 仅关闭生产限定灰度开关，保留原绑定，预发布仍关闭；重启后确认开关已生效，回环与公网健康检查均为 HTTP 200。 |

本次复验覆盖单镜生成、候选写回和自动释放，不代表自动选片、15 秒生成或同一项目可重复提交。媒体校验值与时间线见[执行台账](../agents/context/lumenx-first-principles/EXECUTION-STATUS.md)。

### 同日实时日志复测（限定灰度已关闭）

在新项目 `de58d766-f172-4f87-b453-991c482b1224`，从影伴分镜页面向同一批量入口提交一次单镜 H3 R2V 请求，参数为 5 秒、`768p`、已保存参考图和自动释放。上一轮失败批次的 `.png` 参考文件实际包含 HTTP 404 的 JSON 响应。此次采用此前成功出片所用的 PNG，提交前确认能解码，且上传后字节一致。上一轮 ComfyUI 未保留节点错误，具体异常仍未知。

| 核对项 | 生产实测结果 |
| --- | --- |
| 接纳与日志 | 批次 `68e7319d-b39e-4257-ab47-4fa807e00524` 完成 1/1，影伴任务 `3fe2f168-1dd8-490c-a582-6586fc1f6a26`。实例在线期间只读轮询 `/history/{prompt_id}`，ComfyUI 原任务 `74691021-8448-4031-beb7-4e7ce7f486c8` 返回 HTTP 200 和 `success`。 |
| 原始 MP4 | `video_h3_3fe2f168-1dd8-490c-a582-6586fc1f6a26.mp4`，696384 字节，SHA-256 `485434f3a2fffb42034991bbaf04ba4227a93057ee8a5e5f5b8a4be4be43570d`。`ffprobe` 确认 H.264、1344×768、5.166667 秒及 AAC 音轨。 |
| 分镜写回 | `frame_46138868` 已关联并选中本次视频，登录浏览器读取原片的范围请求返回 HTTP 206。 |
| GPU 与费用 | 北京时间 23:48:31 确认仙宫云实例 `wtk4sbzl1iq2apfk` 为 `shutdown`，原批次为 `released`。余额从 ¥12.05250848 降至 ¥11.91651381，账户差额 ¥0.13599467，供应商未提供逐项账单。 |
| 关闭灰度 | 仅关闭生产 `data/config.json` 中的限定灰度开关并重启影伴。回环及公网健康检查均返回 HTTP 200。登录后的测试项目状态不再返回 ComfyUI 灰度能力，原批次仍可查询且为 `completed` / `released`。没有重发生成或关机请求。 |

本次验收覆盖单镜生成、在线读取任务历史、原片与分镜写回及自动释放。该项目的单次灰度接纳回执保留。

## 正式开放方案（草案，未批准实施）

**建议先向获准账号和项目开放可重复使用的单镜入口，再根据数据扩大范围。** 首期只支持已有参考图的单镜 5 秒、768p（1344×768）ComfyUI R2V，使用明确绑定的既有 24 GB 实例并强制自动释放。不自动创建或升级实例，不开放 15 秒、1080p、多参考图或多镜并发。费用、适用地区及服务条款经批准前不对外开放。

### 开放前必须补齐

- **接纳与隔离。** 当前 pilot 精确绑定单人、单项目、单实例，且每项目只接纳一次，不能靠重开开关复用。新增独立正式接纳模式和默认关闭的放行策略，服务端复核账号、项目访问权、凭证和实例归属；任务写回只能落到原项目。历史灰度回执保留。相同幂等键及请求返回原回执，同键不同请求拒绝；新键仅在上一批终结且独立确认释放、预算和库存通过后接纳。先全局最多一个付费在途批次，忙或缺货明确拒绝，不排队等开机，不静默回落到另一条付费路线。
- **费用与运行边界。** 接纳前读回同机房库存、关机状态、费率和余额；优先核对含镜像费恢复报价，缺失时明确展示实例费率口径。上线前批准单批、每日和试点总预算及最长付费运行窗口，分别覆盖启动、推理和释放；小时费率门禁不等于总费用上限。首次约 ¥0.15 仅为单次余额差额，不作为报价。若无法确认费用或收敛运行风险，暂停接纳。界面显示规格、计费口径、是否可提交、原批次进度及释放状态。
- **重启、告警和停接新单。** 验证两次独立作业可在同一项目顺序完成，以及双击、跨账号、预算不足、缺货、重启、供应商提交结果不明和释放迟滞的处理。未知结果只查原回执，不重发；释放未确认时隔离实例并通知值守人。监测接纳、开机、首个推理回执、MP4 落盘和写回、释放与扣费差额。停止新接纳不应中断原批追踪和释放，不清库、不删回执、不以恢复数据库替代供应商收尾。
- **合规与值守。** 正式流量前确认 MiniMax H3 许可、镜像与服务授权、可开放地区、面向用户的标识和告知、内容安全及举报流程，明确值守与回滚负责人。一次真机成功不等于许可、SLA 或容量验收。

### 分阶段放行

1. **预发布（另批实施）**：绑定候选源码和产物，先用替身验证拒绝路径不会触发付费，以及已受理任务可在重启后恢复。获批后再在隔离环境用既有实例顺序验证两次：每次均须确认原片、写回、独立 `shutdown` 和费用。任一项未通过不进入下一阶段。
2. **生产白名单（另批部署和开关）**：先只部署代码、保持关闭，核对健康、旧入口、队列、配置、候选与回滚包；再开启明确批准的白名单，仍限制全局一个在途批次。建议至少累计 5 次连续成功且全部核验释放和费用后再评审扩围；出现未知提交、释放不明、超预算、误写回或权限越界，立即停止新接纳并按原批次收尾。
3. **扩大开放（单独审批）**：以实际成功率、耗时、费用与释放数据定容量。不同规格、并发或实例池先各自验证；未验证前不解除限制。

## Studio 预发布入口与离线调度（已接通，未接生产）

隔离应用可显式注入预发布环境、平台账号绑定和三个替身适配器。应用生命周期会启动单写者预发布 worker，使用独立 `.h3-staging.sqlite3` 队列调用 `tick_staging`，关闭时先停止并等待 worker。普通 H3 worker、直接单镜入口、手动关机和旧取消入口都不会处理预发布任务。真实应用未启用该注入，生产配置和供应商适配器不受影响。

Studio 先读取同一项目的 `/xiangongyun/status`。能力返回 `staging`、`admission_open`、`reservation_blocked` 和当前原批次。预发布批次通过 `/xiangongyun/staging_admission` 接纳，状态继续从隔离队列读取。前端限制单镜、5 秒、768p、自动释放和已保存参考图，生成完成后继续轮询释放确认。提交响应不明时保存幂等键并只查原批次，禁止重发或切换 legacy 入口。已确认 `released` 前，项目仍禁止下一批。

离线生命周期回归覆盖应用启停、状态权限、停接后原批收尾、旧入口隔离、两批顺序执行和独立释放确认。真实供应商、生产应用、GPU 和费用均未接触。

## 预发布真机适配器（源码已准备，未接入）

`build_h3_staging_hardware_adapters` 只供未来隔离启动器显式注入，默认关闭接纳和硬件执行。接纳使用只读客户端；开机、释放和 ComfyUI 客户端需要独立执行授权。适配器仅使用显式配置和独立平台绑定，限制到指定实例、固定仙宫云管理端及工作流合同推导的推理端点，不跟随重定向或使用环境代理。不改生产启动路径，也不回落到旧入口。

只读预检不要把真机适配器挂到调度队列：注入会启动预发布 worker，而关闭接纳不停止已受理批次。真机接线前须核对独立账号、独立数据目录和队列、实例在测试窗口内独占、同机房库存、费用预算和值守，另行取得执行授权。当前仅用假 HTTP 运输层核对接线，没有连接真实供应商或验收出片。

### 独立测试入口（默认关闭）

`python -m src.apps.comic_gen.xiangongyun_staging_entry` 默认直接退出，不读取凭证、不启动 worker、不监听端口。独立启动需显式 `--serve`，仅监听 `127.0.0.1`（默认 8766）。它只提供健康检查、绑定项目的 H3 状态、接纳和原批查询，不提供 Studio 页面、配置接口或旧批量入口，也不挂载到现有影伴服务。

启动前准备服务用户私有的独立绝对目录：放置 `.lumenx-h3-staging` 标记、`workflow.json`、独立账号库 `platform.db` 和 `data/projects.json`。队列只在 `data/.h3-staging.sqlite3`。传入 `--root`、`--actor`、`--project`、`--instance` 和三项预发布预算（`--estimate-cny`、`--batch-budget-cny`、`--daily-budget-cny`）；独立平台加密密钥通过进程环境提供，不使用命令行或生产凭证。账号和项目需要事先配置，入口不负责创建或登录。

`--allow-execution` 和 `--open-admission` 是独立许可，默认均关闭。无执行授权时，若队列存在未收尾批次，入口拒绝挂载。停接新单不等于停止原批收尾；已授权且仍在收尾时不要移除执行授权或删除队列。确认无在途且释放已核验后，再停服务。当前未部署或启用。

### 隔离入口 15 秒接纳（本地回归）

隔离 `staging_admission` 在工作流配置支持时允许单镜 5 秒或 15 秒的 768p（1344×768）R2V。仍要求指定实例、恰好一张已保存参考图、客户端幂等键、自动释放及原有预算和库存门禁。生产限定灰度仍只允许 5 秒。本次仅以替身验证 15 秒请求进入隔离队列并按原规格传给 ComfyUI 适配器；未验证真机出片或实时日志。

### 生产单次 15 秒实测（2026-12-10，临时放行已撤回）

登录影伴，从现有分镜入口仅提交一次 H3 R2V：单镜 15 秒、768p（请求 1344×768）、一张已保存并通过解码和哈希校验的 PNG、自动释放。原批次 `0070e4ee-a8c0-4c07-abec-674677aa06f9` 按原规格进入 ComfyUI。监视器在实例在线时读到原任务 `265407df-8e21-4f07-bcb3-93f64349d167` 的 history HTTP 200、执行状态 `error`：节点 `289`（`SamplerCustomAdvanced`）抛出 `torch.OutOfMemoryError`。本次 24 GB RTX 4090 D 与当前工作流组合未出片；无原始 MP4，不构成 15 秒出片验收。

持久回执先到 `done/released`，供应商仍为 `shutdown_backing_up`；随后独立读回 `shutdown` 才确认收尾。未重发生成或关机。余额 ¥11.89568856 → ¥11.84131196，差额 ¥0.05437660（非逐项账单）。临时配置与 API 已恢复生产基线；回环与公网健康检查 HTTP 200，登录页面不再返回灰度能力，原失败回执仍可查询。

### 48 GB 单次试验补丁（本地）

`PILOT_48G_ENABLED` 是现有 H3 ComfyUI 灰度配置前缀下的附加开关，默认关闭，仅与 `PILOT_15S_ENABLED` 同时启用时作用于绑定的单分镜。沿用单次回执、自动释放及参考图哈希。接纳及调度在开机前复核原关机实例与镜像，要求浙江一区（ID `1`）单张 RTX 4090 D 48G、同机房同型号 48 GB 库存、CNY 含镜像费恢复报价至多 ¥3.69／小时，以及至少覆盖两小时该报价的余额。缺含镜像费恢复报价即拒绝；部署页预览只供参考。旧 24 GB 策略继续使用原门槛。48 GB 标记写入原回执，排队时授权或绑定变更则停止派发。本地验证使用替身。

### 48 GB 生产单次出片（2026-12-10，临时放行已撤回）

从影伴原分镜入口提交一次单镜 H3 R2V，设为 15 秒、768p、一张已保存的参考图并自动释放。浙江一区原实例 `wtk4sbzl1iq2apfk` 保留原 Pinngoo H3 镜像及磁盘，使用官方开机接口指定一张 RTX 4090 D 48G，推理前读回实际规格和镜像。此次授权免除价格门槛。批次 `399f5623-655f-449d-a987-349c9bce74ad` 对应 ComfyUI 任务 `62d3c488-160a-4e7e-ac88-90218d521a31`。

原始 MP4 完整解码通过，H.264，1344×768，24 fps，362 帧，视频流 15.083333 秒，AAC 音频流 15.008 秒。影伴任务完成，分镜写回并自动选用该片。供应商独立读回 `shutdown`，原批次 `done/released`，余额差 ¥0.62843298（余额观测值，逐项账单未核对）。临时配置和三处生产源码已恢复，回环及公网健康和原回执均返回 HTTP 200，授权媒体 Range 返回 HTTP 206。验收范围限于本次单镜出片与资源释放。详见[执行台账](../agents/context/lumenx-first-principles/EXECUTION-STATUS.md)。

### 48 GB 正式入口（本地实现，默认关闭）

影伴继续使用分镜页的 `/projects/{script_id}/xiangongyun/batch_generate`、`/status` 和原批次查询。现有 H3 ComfyUI 配置前缀下增加 `FORMAL_48G_ENABLED`、`FORMAL_48G_ACTOR`、`FORMAL_48G_PROJECT`、`FORMAL_48G_INSTANCE`。绑定一个授权账号、项目及既有浙江一区实例，复用同一前缀的 ComfyUI 镜像与工作流配置。只接纳 H3 R2V 单镜 15 秒／768p（1344×768）、一张项目内已保存参考图、幂等键和自动释放。正式项目暂停时保留项目绑定，仍读原回执和收尾状态。

此入口不设含镜像恢复报价、费率、余额、单批或每日预算门禁；仙宫云仍按供应商规则计费。接纳和开机前核验关机实例、指定镜像与浙江一区同型号库存，开机请求显式选择一张 RTX 4090 D 48G，推理前再读回实际运行规格。默认单实例时，同一 Studio 队列内有付费批次在途即拒绝新正式批次；显式配置实例池与并发上限后，最多 5 个正式批次可分别占用不同实例并行执行。正式批次占用期间也阻止其他 H3 批次接纳。同键同请求返回原批次；新键须等原实例确认 `shutdown` 或明确未启动。`shutdown_backing_up` 及未知写操作结果继续占用，保留回执供核对。排他范围是同一 Studio 数据目录和队列。

本地用替身验收两批顺序接纳、生成回执、写回和独立关机；覆盖错绑、缺货、开机及释放响应丢失。真机复验及生产部署尚待单独授权。

## 普通账号的 48 GB 正式批次（默认关闭，生产已启用）

在启用了创作者平台的运行时配置中，使用现有 H3 ComfyUI 前缀设置 `FORMAL_48G_PERSONAL_ENABLED=1`，并配置相同的预装镜像和工作流。登录普通账号后，在「算力与凭证 → 仙宫云」绑定个人凭证，再进入自己拥有或获授权的 Studio 项目。选择 H3 R2V 并从镜头卡片进入算力调度台。调度台按个人正式入口配置的机房列出当前绑定下可见的关机单卡实例，校验镜像和实例所在机房的 48 GB 库存，并显示机房；一台时默认选中，多台时选择一台。

若账号没有符合条件的已有实例，状态接口在 `capability.personal_provisioning` 返回只读的创建报价（可用性、GPU 型号、映像、机房、GPU 小时价、社区镜像小时费、合计小时价、当前余额）。调度台展示 GPU、机房、约合计每小时费用（含 GPU + 镜像费明细）和当前余额，用户勾选确认自行承担仙宫云实际费用后，提交会携带 `auto_provision: true`。后端在确认时重新核对开放机房库存与余额（余额须覆盖至少 1 小时 GPU 与镜像合计费用），通过供应商部署接口按 H3 预装镜像创建一台实例。供应商部署为异步且会自动启动新实例：若新建实例仍处于部署/启动过渡状态，接纳阶段允许该新建实例进入队列，调度器不重复开机，等待其转为 `running` 后再执行严格规格复核、推理、写回和自动释放；启动失败或超时沿用自动释放收尾。已有符合条件实例（含部署/启动中的匹配实例）时优先复用，不重复创建。无法创建时状态与提交会返回具体原因；原有「被正式/灰度入口保留」「镜像不匹配」「机房无可核实库存」等诊断仍会保留。自动创建实例为本地实现，尚未生产部署或真机验收。

普通账号正式入口可通过同一前缀的 `FORMAL_48G_PERSONAL_DATACENTER_IDS` 配置机房 ID（逗号分隔），未配置时默认 `1`（浙江一区）。新增机房依赖供应商返回的有效机房 ID，浙江一区保留旧实例只返回准确机房名称的兼容路径。接纳、开机和提交工作流绑定所选实例及其机房。移除机房会停接该机房的新工作，已提交的原任务仍可查询并释放。固定正式入口及灰度继续使用各自既有的机房约束。

普通账号提交在既有 `batch_generate` 请求中携带 `formal_mode: "personal"`、`client_request_id`，以及所选 `instance_id` 或确认后的 `auto_provision: true`。自动创建要求提供幂等键；后端按账号、项目和幂等键持久化创建记录并生成确定性实例名。供应商创建结果未知时不会重复创建：先按实例名只读观察，未观察到则返回待确认状态，直到刷新核对或观察到已创建实例；再次使用同一幂等键不会重放部署请求。批次使用一镜 15 秒、768p（1344×768）、一张项目内已保存参考图和自动释放，供应商按实际用量计费。开关关闭后拒绝新的个人正式请求，原账号仍可查询原批次，已开始的任务按原回执和凭证收尾。批次状态和 GPU 释放分别确认。默认同一 Studio 队列同时只接纳一个在途付费正式批次；显式设置 `FORMAL_48G_MAX_CONCURRENCY`（1–5）后可按账号与不同实例并行。已有实例不设恢复报价、小时费率、余额、单批预算或每日预算门槛；自动创建仅在确认前校验开放机房库存与至少 1 小时 GPU 加社区镜像合计费用的余额。

### 正式批次只读预检

`POST /projects/{script_id}/xiangongyun/batch_preview` 接收与正式 `batch_generate` 相近的 `items`、`model`、`auto_shutdown`、`formal_mode`、`instance_id` 和 `auto_provision`，返回只读的生成计划：`can_submit`、选中/全片镜头数与时长、逐镜 `status`/参考图/阻塞原因、全局 `blocking_reasons`、并发容量信息、`auto_provision` 标记，以及 GPU 费用单列说明（`platform_credits: null`）。预检不扣除积分、不写入队列、不开机、不调用供应商，也不替代 `batch_generate` 接纳时的权限、素材、幂等、实例和容量复核。对个人入口还会检查账号授权、项目绑定和所选实例是否符合正式入口配置；`auto_provision: true` 且未指定实例时允许预检通过，并在提交确认时执行创建或复用。

预检还接受可选 `regenerate_frame_ids` 显式标记重拍镜头。逐镜结果包含 `reusable`、`regenerate`、`will_generate`、`reuse_task_id`、`reuse_video_url`、`reuse_evidence`（`verified`、`missing` 或 `none`）、`reuse_candidate_task_id`、`reuse_candidate_video_url` 与 `warnings`。可复用性按已保存提示词、模型、时长、分辨率、R2V 模式、参考图列表及参考素材 SHA-256 摘要核对；新接纳 H3 任务记录 `reference_media_digests`。缺少摘要证据的旧完成结果不会自动复用，而是返回 `reuse_evidence: "missing"` 和非阻塞 `reuse_evidence_missing` 提示，前端默认提示人工选择保留旧版本或重拍。全部选中镜头均可复用且未标记重拍时返回阻塞原因 `all_items_reused` 并禁止空提交；仅提交显式重拍的镜头时只新增对应任务，其他镜头既有候选和 `selected_video_id` 保持不变。预检仍是只读操作，不扣费、不排队、不开机。

### 正式批次并发与实例池（可选，默认关闭）

固定正式入口除单个 `FORMAL_48G_INSTANCE` 外，可用 `FORMAL_48G_INSTANCES` 配置最多 5 个已有实例 ID（逗号分隔，单个批次仍只能绑定一个实例）。`FORMAL_48G_PROJECTS` 可配置同一授权账号下允许提交的多个项目 ID（逗号分隔；未配置时沿用 `FORMAL_48G_PROJECT`）。`FORMAL_48G_MAX_CONCURRENCY` 可设置 1–5 的并发上限；未设置时固定入口默认等于实例池大小，个人入口默认保持 1。非法、重复或超过 5 个的实例池配置会被拒绝。

每个在途正式批次独占一个实例并保留原有幂等、规格核验、保温复用、释放读回和未知结果隔离规则。并发路径在接纳时分配不同可用实例，调度器发起开机后立即返回等待就绪，不再阻塞其他队列行；所有实例可在同一轮调度中并行检查就绪并提交 ComfyUI 任务。若全部实例正在在途、实例池已满或达到并发上限，新批次在接纳前返回 409。并发上限大于 1 时，同一个项目也可同时提交多个批次（例如同一项目的不同分镜各自成批并行），但同一在途批次已包含的分镜不能再次提交到重叠批次，重叠加纳返回 409 并提示改选其他分镜；并发上限为 1 时同项目仍只允许一个未完成批次。`/status` 的 `capability.concurrency_limit` 返回当前上限，`active_batches` 返回该项目当前在途、未结算或保温中的批次列表（并保留最新回执），`active_batch` 继续返回最新回执；个人入口实例列表增加 `available` 标记，前端据此禁用已有在途任务的实例并提示重选。分镜页批次栏会同时展示并轮询多个在途批次进度，在容量未满且所选分镜不与在途批次重叠时允许继续提交。移除实例或项目、停接入口或降低并发上限只阻止新接纳；已接纳批次继续按原回执、原凭证和原实例收尾。

并发能力仍需要每个在途批次绑定不同可用实例：固定入口和运营侧 5 路并行需先准备符合镜像、48 GB 单卡和机房要求的实例池并设置相应环境变量；个人入口仅在明确确认且没有符合条件实例时按单个幂等请求创建实例，已有可用实例优先复用。供应商仍按实际开机时长计费，5 路并行的峰值成本约为单路的 5 倍；本轮只用假供应商与假 ComfyUI 验证调度与创建行为，未进行生产部署、真机并发或真实扣费验收。

### 推理超时与人工释放入口（2026-12-21）

ComfyUI 回执持久化进入 `comfy_reading` 时为当前镜头记录推理截止时间。配置项 `XIANGONGYUN_H3_COMFYUI_INFERENCE_TIMEOUT_SEC` 按镜头控制最长等待（默认 `1800` 秒，范围 `1–7200`；`0` 关闭超时；非法值回退默认值以保护计费）。每完成一个镜头进入 `comfy_next` 时清空旧截止时间，下一镜提交回执后重新计时；旧批次缺少该字段时按默认值从 `comfy_reading`/`comfy_submitting` 时间补算。超时后调度器再读取一次原回执，仍未完成则把当前镜头标记失败并说明超时原因，同时把后续未派发镜头标记失败；不重发 `/prompt`，随后走既有失败收尾与自动释放流程。结果未知（待核验）分支仍不会自动重发或释放。

人工释放入口位于分镜页 H3 批次栏：保温复用中的批次显示「立即释放 GPU」，`release_unconfirmed` / `release_failed` 的正式批次显示「手动释放 GPU」。后端 `POST /projects/{script_id}/xiangongyun/server/shutdown` 接受 `{ "instance_id": "...", "batch_id": "..." }`（`batch_id` 可选）。该入口只允许对当前项目、当前账号、原管理凭证匹配的终止/待核验正式批次执行，且批次释放状态须为 `warm`、`release_unconfirmed` 或 `release_failed`；仍在 `queued`、`booting`、`checking`、推理或 `release_pending` 等活跃状态的实例返回 409，不会与自动调度争抢。请求前将目标批次置为 `observing_release` / `release_unconfirmed` 并清空保温期，正式批次按 `formal_48g=True` 调用仙宫云释放接口；受理成功后为 `release_requested`，由调度器独立读回 `shutdown` 后结算为 `released`。供应商结果不明确或拒绝时返回 502，并保留 `release_unconfirmed`/`release_failed`，用户可再次显式点击重试，后台不会自动补发。

## 两次真机预发布测试方案（待批准执行）

目标是在同一预发布项目、同一既有 RTX 4090 D 24 GB 实例上独立完成两批，每批一镜、5 秒、768p（1344×768）、一张已保存的本地参考图，强制自动释放。第二批检验第一批完成后可重复使用同一项目和实例。全程保持一个在途批次，仅通过影伴预发布入口提交，不使用供应商网站提交、不新建实例、不切换生产灰度。

### 开跑前条件

1. **准备隔离环境。** 以本页记录的 Studio 入口与离线调度为证据基线。隔离应用已使用替身验证预发布调度和原批读回，普通应用 worker 不派发预发布记录。真机前仍需另行批准并验证预发布专用的真实供应商适配器与隔离部署。使用独立账户绑定、项目数据目录和 SQLite 队列。默认关闭新接纳，保留原任务的恢复与释放能力。候选代码在仍禁止付费操作时先验证接线、权限、幂等、停接和恢复。
2. **只读预检。** 核对候选版本、随包工作流的 SHA-256、镜像、8188 端口和输出节点；核对保存的参考图可读取、账号与项目绑定、既有实例在供应商端为 `shutdown`、同机房 24 GB 有货。确认预发布队列及原实例无在途或待释放任务；若拟用的实例也绑定生产，须先证明测试窗口内有独占使用权，证明不了就停止，不为测试修改生产。关机时不探测推理端口。
3. **确认费用与值守。** 开跑前审批每批估算额、单批预算、每日预算、两批总预算及最长付费运行窗口。费用估算覆盖启动、生成、关机／备份，并纳入可核实的镜像费。试跑先沿用 ¥2.39/小时费率门槛及两小时余额下限，优先用含镜像费的恢复报价；缺报价时记录实例费率和未确认费用。历史余额差额 ¥0.15251088 只供参考。1800 秒是推理就绪等待上限，单列生成和释放的停止时点。开跑前验证到期能停止接纳、告警并按原任务收尾，约定值守人。预算校验用于接纳，不能替代供应商账单或保证实际扣费封顶。

### 两批怎么跑

| 阶段 | 操作与放行条件 |
| --- | --- |
| 第一批 | 读回开跑前余额，保存单镜参数和客户端幂等键。通过预发布 Studio 提交一次，记录批次 ID、影伴任务 ID、ComfyUI prompt ID 及各阶段时间。只跟踪原批次。 |
| 第一批验收 | 保留原始 MP4，记录 SHA-256、H.264、1344×768、实测时长、帧数和音轨；以既有 5.166667 秒样本和当前成片校验为基准。核对同一预发布项目的原镜头写回。批次为 `done/released` 且供应商独立读回 `shutdown` 后，核对费用。优先用供应商明细，缺明细时仅在账户无其他消费且余额稳定时记录净差额，并注明口径。费用、媒体、写回或释放无法确认时不开始第二批。 |
| 第二批 | 重做库存、费率、余额、独占、在途和剩余预算预检。用同一项目、同一实例和一个新的幂等键提交一次，核对获得独立的批次、任务和 prompt ID。按第一批的标准验收，原批回执和原片均保留。 |
| 收尾 | 停止新接纳，确认两条原批次均终结、实例已关机、无待释放任务；记录每批费用及两批合计、费用核算口径、候选版本和证据路径。若某批未通过，保留已取得的证据并记录失败原因。 |

任何一次接纳、开机、推理提交或释放结果不明时，停止后续提交，仅凭原回执和原实例核对，不重发。超预算、缺货、成片规格不符或写回异常同样停止；如实例已开机，保留原记录并继续按既有释放流程处理，直到独立确认关机或交给值守跟进。本方案只准备步骤，当前未接入真机调度、未部署、未提交、未开机。

## 预发布顺序执行（离线验收）

预发布接纳仍将新批次写入隔离队列，并保存在 `admission_held`。`H3Queue.tick_staging` 由离线测试显式调用，并注入算力和 ComfyUI 替身。默认调度及应用启动流程都不会派发这类记录。关闭接纳开关后，已接纳的原批次仍可按原回执收尾。

离线验证了同一项目的两批顺序执行。第一批保存 ComfyUI 回执后重开 SQLite，继续读取原任务并模拟写回；下一批须等原实例独立读回 `shutdown`。供应商提交结果不明时保留原批次及预算占用，不重复发送。库存变化导致明确未启动时，记录零费用并解除阻塞。已结束批次在当日账单金额缺失时仍按估算额计入日预算；这项占用不代表已核对真实费用。

相关隔离回归 85 项通过。该切片没有接入真实预发布算力或应用 worker，原片、实际费用和关机仍需另行真机验收。

## 预发布重复接纳与预算门禁（已实现，离线验证；未接生产）

预发布接纳现在支持同一项目的顺序重复接纳。第一批必须处于 `done` 且 `release_status=released`，第二批才会接受；释放未确认、批次仍在途或接纳记录不完整时拒绝新批次。相同幂等键和指纹继续返回原回执，同键异参继续冲突。预发布队列仍停在 `admission_held`，禁止启动 worker，因此这里验证的是可重复接纳状态和门禁，不是第二次真实生成。

接纳前要求显式配置单批预算、日预算和本批估算费用。预算按未完成批次的预留额及当天已记录的实际扣款累计，超出任一门槛即拒绝，且在项目任务提交前返回。离线替身覆盖单批超限、日预算超限和预算拒绝时不写入任务。预算字段只存在预发布配置，生产灰度和旧入口不读取。

离线回归共 **82 项通过**，覆盖重复接纳、释放前拒绝、预算门禁、幂等、并发、恢复、正式 pilot 一次性约束，以及现有 H3、调度、管理端和 ComfyUI 回归。验证命令：`.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_xiangongyun_staging_admission.py tests/test_xiangongyun_h3.py tests/test_xiangongyun_scheduler.py tests/test_xiangongyun_manager.py tests/test_xiangongyun_comfyui.py -q`。本切片未改生产、未启用预发布配置、未调用真实供应商、未开机、未提交生成请求。

本次只准备方案，不改生产、不启用灰度、不启动 GPU、不提交生成请求。

## 预发布接纳机制（已实现，离线验证；未接生产）

新增独立的默认关闭 `POST /projects/{id}/xiangongyun/staging_admission` 接纳入口，仅在显式预发布配置、隔离的 SQLite 队列、平台账号绑定和只读算力替身同时存在时启用。它只接受单镜、5 秒、768p（1344×768）R2V、已保存本地参考图、自动释放及非空客户端幂等键；接纳记录停在 `admission_held`，不会启动 worker、开机、提交 `/prompt`、下载、关机或释放 GPU。生产 pilot、legacy 路线和 Studio 入口不改变。

预发布队列复用 `H3Queue` 的 SQLite 锁、接纳事务、幂等回执和 `admitting` 恢复逻辑。同键同指纹返回原回执，同键异参返回冲突；未确认上一批终结和释放前拒绝下一批，确认后才允许下一批。预发布队列不能调用 `start()`，即使普通 worker 误读记录也不会派发。正式开放前仍需另行补齐预算、可重复正式接纳、值守和合规门禁。

离线替身回归共 **81 项通过**，覆盖默认关闭、账号/项目/实例/凭证、规格/媒体、库存/费率/余额、幂等冲突、并发只接纳一个、终结释放后顺序接纳、接纳中断恢复、正式 pilot 一次性约束，以及现有 H3/调度/管理端/ComfyUI 回归。测试使用临时项目和 SQLite，供应商开机、建机、生成、下载、关机及释放均为零调用。验证命令：`.venv/bin/python -S scripts/run_tests_isolated.py -- tests/test_xiangongyun_staging_admission.py tests/test_xiangongyun_h3.py tests/test_xiangongyun_scheduler.py tests/test_xiangongyun_manager.py tests/test_xiangongyun_comfyui.py -q`。本切片未改生产、未开机、未提交生成请求。

## 项目任务视图（第一阶段 05）

`GET /projects/{script_id}/task_center` 返回项目最近任务摘要，要求项目访问权；平台模式下按当前账号隔离，跨账号读取返回 404。响应为 `{schema_version: 1, project_id, generated_at, image_requests, h3_batches, active_batches}`。

- `image_requests` 复用已提交的 Studio 图片请求记录与当前成员状态，包含 `id`、`client_request_id`、`entrypoint`、资产/渠道标识、状态、进度、成员输出摘要、`billing_source` 和 `billing`。平台计费记录的 `billing` 包含 `status`（`reserved`/`settled`/`released`）、供应商/模型/媒体类型、`reserved_units`、`settled_units` 与 `settlement_delta_units`（已结算减预扣）；未结算时 `settled_units` 和差额为 `null`，前端显示「未知」而不是零。摘要不返回供应商密钥或内部凭证。
- `h3_batches` 来自队列最近批次与公开字段，包含批次/项目/实例/镜头/任务标识、`phase`、`status`、`current_step`、`release_status`、计数与错误，以及派生的 `generation_state`、`generation_completed`、`release_settled`、`in_flight`、`client_request_id` 和 `stage_timings`。`stage_timings` 固定提供 `queued_at`、`started_at`、`inference_at`、`validated_at`、`release_started_at`、`released_at`，缺失字段为 `null`。生成完成（`generation_completed`）与实例释放确认（`release_status`/`release_settled`）分别展示：批次可处于生成已完成但 `release_requested`/`release_pending` 的状态，只有供应商读回 `shutdown` 后才结算为 `released`。
- `active_batches` 复用 `formal_snapshot` 的在途、未结算或保温批次列表并保留最新回执；队列通过 SQLite 持久化阶段时间与状态，重开队列后可恢复查看。调度在既有阶段名之外写入显式 `result_validated`、`release_started` 与 `released` 时间键，旧批次缺少键时返回未知。

项目页通过「项目任务」入口打开任务中心，分开展示 H3 批次与图片请求；支持刷新、重新打开恢复、错误重试和活动期间轮询。相关回归见 `tests/test_xiangongyun_staging_admission.py`、`tests/test_studio_gpt_reference_sheet_core.py` 与 `frontend/src/components/project/__tests__/ProjectTaskCenter.spec.tsx`。

## 第一阶段合成媒体联调与灰度准备（2026-12-19，离线）

`tests/test_studio_phase1_integration.py` 用 FFmpeg 合成 1344×768、实际视频流 5.0 秒的 MP4，串联生图预检/确认/生成/重放对账、H3 三镜正式预检/接纳/调度/刷新/队列重开、停接新单与原批释放读回、单镜重拍/切回以及旧项目缺少素材摘要提示。全部供应商、ComfyUI 与计费外部依赖为断开替身，断言无额外真实网络调用，不执行真实扣费、GPU 开机或部署。

离线记录证据：生图确认 2 张时供应商替身 HTTP 调用 6 次（2 次 POST），平台积分 100→40，预扣 2、结算 2、结算差额 0；重放对账不新增供应商调用或积分流水。H3 共 2 个批次、4 次 ComfyUI `/prompt` 提交（三镜首批 3 次、单镜重拍 1 次）、2 次开机与 2 次释放，生成 4 个新视频任务并保留 1 个旧项目候选；两段合成成片实际探测均为 1344×768、5.0 秒。生成完成但释放未确认时任务视图分别显示两种状态，供应商读回 `shutdown` 后批次为 `done/released` 且 `release_settled=true`。停接期间新批次返回 409，原批次继续完成释放；重开后新幂等键可接纳。重拍仅第二镜新增一次任务，旧候选与第一、三、四镜选用不变；切回旧候选不触发生成并恢复旧 `video_url`。旧项目结果缺少 `reference_media_digests` 时返回 `reuse_evidence: "missing"` 提示人工选择。

发布与回滚准备：各入口保持独立开关，停接新单通过关闭对应 H3 入口开关（如 `FORMAL_48G_ENABLED=0`、`FORMAL_48G_PERSONAL_ENABLED=0`）或停用媒体单价版本来阻止新确认，不停用原回执查询、结算和 GPU 释放。灰度按先只读对照计划与实际请求、再试用账号确认与重拍、先单实例后实例池的顺序，记录等待/推理耗时、重复提交数、错扣数和重拍镜头数。回滚时先停止新接纳并按客户端请求标识对账，保留数据目录、`.h3-scheduler.sqlite3`、项目记录与已落盘媒体，不通过回滚数据库或删除队列抹掉在途任务；真实扣费、生产部署与真机验收仍需单独授权。

## H3 参考图选择与上传（2026-12-20）

分镜页直接 R2V（`direct_r2v`）镜头展开后在分镜卡片的编辑区（提示词与标签下方、操作栏上方）直接显示「添加参考图」控件，H3 模式下标注「H3 参考图」并提示每镜保存 1 张参考图后可提交，无需滚动到卡片下方工作台。上传走既有 `/upload`，仅采纳返回的 `local_url`（缺失时退回同源 `url`），通过帧更新接口保存到 `reference_image_urls`；移除同样写回该字段。前端批次栏在组装 H3 请求时优先使用镜头已保存的 `referenceUrls`/`reference_image_urls`，仅在没有显式保存参考图时才解析提示词中的角色/场景/道具标签；后端继续优先使用显式 `reference_image_urls`，其次解析提示词标签，最后回退到已保存的活动 T2I 或分镜图。因此参考角色尚未生成资产图时，用户可直接在镜头卡片上传并保存一张参考图后再提交批次。预检无参考图时返回 `reference_required`，提示在分镜卡片中添加并保存参考图。

密钥测试接口 `POST /config/test-key` 在 DashScope 返回 `Access denied`／`overdue-payment` 时，明确提示平台阿里云百炼账户欠费或余额不足，并建议充值或更换有余额且已开通通义千问模型的 `DASHSCOPE_API_KEY`，不再只返回原始英文异常；该提示只用于设置页密钥测试，不代表 H3 仙宫云算力或参考图上传故障。
