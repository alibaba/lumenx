# HappyWan 视频接口

2026-12-08 核对。百炼于 12 月 7 日上架标准版 `happywan` 与优速版 `happywan-prime`。两个型号复用地域工作空间下的 video-synthesis 异步创建和 tasks 查询。新任务和旧任务查询都要绑定原模型、地域、业务空间和凭据身份。[模型动态](https://help.aliyun.com/zh/model-studio/newly-released-models) · [API](https://help.aliyun.com/zh/model-studio/happywan-video-generation-api-reference)

为 LumenX 设置 `DASHSCOPE_API_KEY`、`DASHSCOPE_WORKSPACE_ID`、`DASHSCOPE_REGION` 和 `DASHSCOPE_BASE_URL`。后者使用工作空间根域名，例如 `https://<workspace-id>.cn-beijing.maas.aliyuncs.com`。Studio 从分镜工作台选型号，Atelier 从手动视频生成面板选型号。CLI 可通过 `BAILIAN_VIDEO_BASE_URL` 指定带 `/api/v1` 的网关。

有序媒体包括首帧、尾帧、参考图、视频、音频。单尾帧有效，帧和参考素材互斥。文生和帧生任务使用 auto。参考生成可用 reference，视频编辑用 edit 并指定 adaptive、-1，视频延长用 extend 和 adaptive。文档对延长是否可附图音有两种说明，当前采用只传视频的组合。单向延长返回新增段，双向返回完整段。

输出支持 480P、720P、1080P，智能时长 -1 或 2–45 秒。视频和音频各自累计不超过 45 秒，参考数量分别为 50 图、10 视频、10 音频。同类引用按顺序编号。两个手动工作台首期使用 MP4，沿用可冻结并探测的本地媒体格式和大小限制。宿主允许 JPG/PNG/WebP/BMP 20 MiB、MP4/MOV 100 MiB、WAV/MP3 15 MiB。使用受支持的非透明图像。其他供应商格式和 MOV/JPEG 多产物可使用独立 CLI。

seed、prompt_extend 未列在供应商参数表中，采用显式传递，省略时由服务端决定。模型成功时的计量应以供应商回执中的输入和输出秒数为准，参数时长可能是 -1。计费和模型权限按目标工作空间核验。[标准版](https://help.aliyun.com/zh/model-studio/happywan) · [优速版](https://help.aliyun.com/zh/model-studio/happywan-prime)

## 2026-12-17 补充：Prime 4K / HDR

依据[百炼 API 参数、输出与使用量](https://help.aliyun.com/zh/model-studio/happywan-video-generation-api-reference)和[Prime 产品价目表](https://help.aliyun.com/zh/model-studio/happywan-prime)更新。下列规则优先于上方 12 月 8 日的分辨率清单。

- 在 Studio 分镜参数或 Atelier 手动视频面板选择 **HappyWan Prime → 4K → SDR / HDR**。原有分辨率和默认项不变。标准版不能生成 4K，不自动换模型、升档或降档。官方还列出了 `happywan-prime-us`，本分支未新增美国路由。
- 4K 请求示例：`"parameters": {"resolution":"4K","dynamic_range":"hdr","output_format":"mp4","ratio":"adaptive","duration":-1}`。动态范围缺省为 `sdr`；`hdr` 只允许 4K。4K 原片是 HEVC 10 位 MP4，位深并不等于 HDR。若浏览器不支持，请取回原片在兼容的播放器和显示设备查看。时间线二次导出仍沿用原来的编码方案，不承诺保留 HDR。
- 4K 可选 UHD（等价于 16:9）、DCI（17:9）。首帧、尾帧或首尾帧任务禁用 UHD、DCI，同时按等价画幅拦截显式 16:9；仍可选自适应或其他普通比例。参考生成不等于图生视频。编辑与延长均要求 `adaptive`，编辑时长必须为 -1。
- 以成功回执中供应商实报的 `usage.SR`（2160 表示 4K）、`usage.dynamic_range` 和 `usage.ratio` 区分实际输出与请求值，不从输入反推。自适应可返回非预置比例，例如 1259:540。北京区当日公开标价：4K 参考视频输入均为 ¥1.98/秒，输出 SDR ¥3.30/秒、HDR ¥3.80/秒；其他地区与折扣按实际工作空间计费。
- 不变的运行限制：接纳后仍按原任务身份查询，单件下载默认上限 200 MiB；超过此上限可能需要通过供应商控制台及时取回原文件，不应重新生成。该次改造只做离线请求、接纳和合成 HEVC 文件取回测试，未产生 4K 实单。

## 验收范围

2026-12-08 的标准版 CLI 实单覆盖首尾角色中的单尾帧、视频编辑和单向延长。Prime 实单覆盖无媒体的文生视频，以及仅提供图片和 WAV 的参考生成。后者同时返回 ProRes/AAC 的 QuickTime 容器和 JPEG 尾帧。产品默认保留原模型，两个 HappyWan 选项位于 Studio 分镜工作台和 Atelier 手动画布。

同日以固定提示词、480P、2 秒、无音轨、16:9 进行四次标准版请求。完全相同请求的两次结果在标准化 RGB 采样上的平均绝对差为 42.95（范围 0–255）。仅切换 prompt_extend 时为 46.96，仅更改 seed 时为 33.18。四次均只回显 orig_prompt。由此可以确认显式传参后能成片，尚无可归因的提示词改写证据，同一 seed 在该样例也未得到相同帧。

Studio 单独通过真实 API 接纳一笔仅尾帧请求，提交进程退出后由新进程读取原回执，按原任务查询并保存主视频。供应商输出计量 2.0 秒，媒体容器长度 2.042 秒。回执保留提交及查询 request_id，成功查询可记录 input_video_duration 和 output_video_duration。Atelier 使用本地保存的 Prime 原片，在当前工作空间临时上传后以标准版向后延长两秒。单次创建、原任务查询、本地受管视频的 HTTP 读回与完整解码通过；回执记录输入和输出各 2.0 秒。两套工作台另有独立浏览器验证，覆盖单尾、编辑与延长，浏览器部分在付费提交前拦截并核对实际请求。
