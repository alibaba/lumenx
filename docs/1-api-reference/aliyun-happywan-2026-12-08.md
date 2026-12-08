# HappyWan 视频接口

2026-12-08 核对。百炼于 12 月 7 日上架标准版 `happywan` 与优速版 `happywan-prime`。两个型号复用地域工作空间下的 video-synthesis 异步创建和 tasks 查询。新任务和旧任务查询都要绑定原模型、地域、业务空间和凭据身份。[模型动态](https://help.aliyun.com/zh/model-studio/newly-released-models) · [API](https://help.aliyun.com/zh/model-studio/happywan-video-generation-api-reference)

有序媒体包括首帧、尾帧、参考图、视频、音频。单尾帧有效，帧和参考素材互斥。文生和帧生任务使用 auto。参考生成可用 reference，视频编辑用 edit 并指定 adaptive、-1，视频延长用 extend 和 adaptive。文档对延长是否可附图音有两种说明，当前采用只传视频的组合。单向延长返回新增段，双向返回完整段。

输出支持 480P、720P、1080P，智能时长 -1 或 2–45 秒。视频和音频各自累计不超过 45 秒，参考数量分别为 50 图、10 视频、10 音频。同类引用按顺序编号。两个手动工作台首期使用 MP4，沿用可冻结并探测的本地媒体格式和大小限制。宿主允许 JPG/PNG/WebP/BMP 20 MiB、MP4/MOV 100 MiB、WAV/MP3 15 MiB。使用受支持的非透明图像。其他供应商格式和 MOV/JPEG 多产物可使用独立 CLI。

seed、prompt_extend 未列在供应商参数表中，采用显式传递，省略时由服务端决定。模型成功时的计量应以供应商回执中的输入和输出秒数为准，参数时长可能是 -1。计费和模型权限按目标工作空间核验。[标准版](https://help.aliyun.com/zh/model-studio/happywan) · [优速版](https://help.aliyun.com/zh/model-studio/happywan-prime)
