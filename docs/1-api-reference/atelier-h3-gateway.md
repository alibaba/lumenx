# Atelier 手动 H3 视频候选

应用通过 `create_app(atelier_h3_runtime=...)` 显式注入 `AtelierH3Runtime`。默认关闭，未配置时新请求返回 503。现有 Wan、图片、音频和 Studio 仙宫云队列继续走原路径。此接口只接纳单个手动候选，不授权 Agent、批量生成或生产付费执行。

## 离线装配

```python
from src.apps.atelier.h3_execution import AtelierH3Runtime
from src.apps.comic_gen.api import create_app
from src.core.h3_gateway_mock import H3GatewayMock

mock = H3GatewayMock()
runtime = AtelierH3Runtime(mock, "offline", "fixture-account-a")
app = create_app(data_dir=isolated_directory, load_config=False, atelier_h3_runtime=runtime)
```

`isolated_directory` 指测试专用目录。Mock 通过 `advance` 显式推进事件，不自行生成视频。每个应用绑定一个租户和一个非密钥凭证引用。切换账号必须更换引用。项目只保存绑定摘要，恢复时校验原 Gateway 地址、租户和引用。环境、凭证、时长白名单均由服务端控制。默认支持 5 秒，15 秒须在 `durations` 中显式启用。真实服务、授权计费与 GPU 尚未验收。

## 接纳

向 `POST /atelier/projects/{project_id}/nodes/{node_id}/video_candidates` 发送以下 JSON。目标为视频节点，参考图必须属于已连到目标的图片节点。使用当前画布版本和项目内唯一的请求 ID。

```json
{
  "expected_revision": 0,
  "client_request_id": "h3-take-1",
  "contract_version": "ordered-media-v1",
  "model_id": "xiangongyun-h3-r2v",
  "mode": "r2v",
  "prompt": "镜头缓慢前推",
  "media": [
    {"role": "reference_image", "ordinal": 0, "node_id": "image", "media_url": "uploads/frame.png"}
  ],
  "params": {"duration": 5, "resolution": "768p", "audio": true}
}
```

接纳事务冻结图片版本并保存请求回执、执行记录和候选。只有新接纳的候选进入调度。相同 ID 和请求内容返回原回执，内容变化返回 409。可通过 `GET /atelier/projects/{project_id}/generation/requests/{client_request_id}` 读回。

## 查询、继续和取消

`GET /atelier/projects/{project_id}/generation/attempts/{attempt_id}` 只读取本地状态。向该地址追加 `/continue` 或 `/cancel` 后使用 POST，提交最近一次读回的 `candidate_id`、`expected_attempt_revision`（取 `attempt.attempt_revision`）和 `execution_fingerprint`（取 `attempt.provider_execution.fingerprint`）。过期版本返回 409。执行更新不递增画布编辑版本。

- 显式继续一次推进一个步骤。应用开启 `recover_orphan_tasks` 时，启动扫描会查询已有任务和修复发布中断。扫描不会发起新生成。
- `submitting` 缺少远程任务 ID 时进入 `needs_confirmation`，禁止再次创建。已提交取消只发一次取消请求，以原任务查询结果为准。
- `provider_execution.generation_status` 和 `release_status` 独立。Gateway 成功后，Atelier 校验字节数、SHA-256、MP4 头、视频流、1344 × 768、时长（容差 0.25 秒）与声明音轨。需要可用的 FFmpeg 和 ffprobe。
- 保存 `prepared_ref` 后才发布文件。重启后可按原证明复核。只有通过最终校验才会写入 `candidate.video_url`。采纳仍需显式调用 `POST /atelier/projects/{project_id}/nodes/{node_id}/video_candidates/{candidate_id}/select`。H3 分支可复制输出，暂不恢复生成配方。
- 生成结束后仍会查询释放中的任务。释放未确认时保留生成结果，可手动继续查询。客户端没有实例管理权限。
