# H3 Gateway

默认启动 G2 离线服务。G3 仙宫云适配器仅供内部验收，必须显式选择。

## G2 离线模式

本服务独立运行 FastAPI 和 worker，使用 PostgreSQL 保存任务和模拟外部状态。它只生成 FFmpeg 合成的黑色视频，开启音频时附带静音轨。模型标记为 `preview`，费用为 `unknown`，不访问仙宫云、ComfyUI、OSS 或 GPU。`services/xiangongyun_h3` 是另一套运行时。

## 本地运行

需要 Python 3.11+、PostgreSQL 16、FFmpeg 和 ffprobe。在仓库根目录执行。示例使用本机 Unix socket 和专用的空数据库。请勿指向产品库。`init` 需要建表权限，后续重复运行可补齐初始表，并为 G2 表增加 `runtime_binding`，将 `mock_objects` 改名为 `gateway_objects`。升级前停止所有旧 API 和 worker，备份数据库，旧任务默认绑定离线模式。旧版本 worker 无法识别真实任务，严禁混跑。

```sh
uv pip install --python .venv/bin/python -r services/h3_gateway/requirements.txt
createdb h3_gateway_offline
export H3_OFFLINE_DSN='dbname=h3_gateway_offline'
export H3_OFFLINE_TENANT=offline
export H3_OFFLINE_TOKEN="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(32))')"
.venv/bin/python -m services.h3_gateway init
.venv/bin/python -m services.h3_gateway api --port 8098
```

另一个终端使用同一数据库。`step` 每次只推进一个阶段，适合逐步查看故障。持续执行可启动 `worker`，用 Ctrl+C 停止。

```sh
export H3_OFFLINE_DSN='dbname=h3_gateway_offline'
.venv/bin/python -m services.h3_gateway worker
```

API 只监听 `127.0.0.1`，`GET /v1/health` 可匿名检查数据库连通性。其他请求使用 `Authorization: Bearer <Gateway token>`。服务端凭证映射决定租户，`X-Tenant-Scope` 只用于一致性检查。应用工厂 `create_app(store, tokens)` 支持多个绑定。独立命令行提供单租户。G1 客户端要求 HTTPS，独立进程联调需配置受信任的 TLS 入口。隔离测试用内存 ASGI 传输，不关闭 TLS 校验、不开放网络端口。

## 接口和恢复

遵循 [Gateway v1 合同](../../docs/1-api-reference/h3-gateway-v1.openapi.json)。`POST /v1/video/generations` 使用 `Idempotency-Key` 和带 Content-Length 的 multipart。`reference_image` 为单个 PNG、JPEG 或 WebP 文件，文件名用作不透明 `media_id`，最大 20 MiB。服务端重新计算大小及 SHA-256，检查解码和 MIME。`duration_sec` 为 5 或 15，`generate_audio` 使用 `true` 或 `false`。禁止传入实例管理参数。

- `(tenant_id, idempotency_key)` 唯一。首次接纳在同一事务写入请求、输入和事件。重放返回原任务，指纹冲突返回 409。
- `FOR UPDATE SKIP LOCKED` 领取任务。提交与释放前先提交意图，专用连接持有会话级 advisory lock 直至该步骤结束。必须直连数据库或使用会话池，不能使用事务级连接池。
- 有 `prompt_id` 时只查原 history。提交中断且缺少回执时标记 `uncertain`。提交后取消仍查询原任务，完成后放弃输出并释放实例。
- 输出通过 FFprobe、字节大小和摘要复核后，与 `task_outputs`、`succeeded` 原子提交。`gateway_objects` 用 PostgreSQL bytea 持久化输入和输出。下载时复核哈希，24 小时后返回 410。过期不会自动清除数据，输入、提示词和输出只应使用测试素材。
- 只有观察到 `shutdown` 才关闭租约。释放请求超时或确认失败将记录 `unconfirmed` 并隔离实例。单实例被隔离后其他任务保持排队。模拟器只记录待处理事件，没有人工解锁接口。停止进程并使用全新的离线库可开始独立演练。

检查需要人工核对的记录时只查询安全字段。

```sql
SELECT task_id, phase, generation_status, release_status, error_code, created_at
FROM task_events WHERE release_status = 'unconfirmed' ORDER BY id DESC;
```

## 测试

在已有项目测试环境中安装上述依赖。以普通用户运行，PATH 中需包含 `initdb`、`pg_ctl`、`psql`、`ffmpeg`、`ffprobe`。

```sh
.venv/bin/python -S scripts/run_tests_isolated.py --postgres --python "$PWD/.venv/bin/python" -- tests/test_h3_gateway_service.py -q
```

`--postgres` 让运行器在新建的隔离目录中创建临时集群，禁用 TCP，使用单独的测试角色和数据库，结束后停止并清理。未指定该参数时 PostgreSQL 测试模块会跳过。测试覆盖并发接纳、双 worker、操作后回执丢失、租户隔离、故障注入、重启后接管、输出过期以及 Atelier 完整往返。


### 独立授权绑定

G4 只接受操作员为 Gateway 单独配置的 `H3_XGY_ACCESS_TOKEN`、`H3_XGY_INSTANCE` 和 `H3_XGY_MAX_CNY_HOUR`。不要从 Studio 数据 `output/platform.db` 的个人凭证绑定中提取令牌，也不要与 Studio 共用同一实例。若复用已有实例，必须先停用 Studio 对该实例的调度（包括正式、灰度与个人自动创建/复用入口），并明确切换为 Gateway 专用绑定；否则应准备独立实例。预检只读，不会替代这一人工确认。

## G4 本机 API 检查模式

在专库已初始化且 G4 索引存在时，单独注入 `H3_XGY_DSN`、`H3_XGY_TENANT`、`H3_XGY_TOKEN`，保持 `H3_XGY_ALLOW_PAID=0`，移除管理和推理凭证。

```sh
.venv/bin/python -m services.h3_gateway api --backend xiangongyun --probe-only --port 8098
```

此入口无需实例及费用配置，固定回环监听。仅提供匿名 `GET /v1/health`（只读检查 G4 索引与任务表）和鉴权 `GET /v1/models`（空列表）。所有任务路由均未注册。该模式不启动 worker，不能用于真机验收或证明供应商就绪。完整预检仍需要下节的实例和费用配置。

## G4 单实例预发布预检

在 API 和 worker 对应的独立环境各执行一次。只读取进程环境变量，不加载项目 `.env`，不沿用 Studio 或个人账号凭证。保持 `H3_XGY_ALLOW_PAID` 未设置或为 `0`。本地预检不连接数据库、仙宫云、SSH 或推理端，不启动服务。

```sh
.venv/bin/python -m services.h3_gateway preflight --backend xiangongyun --role api
.venv/bin/python -m services.h3_gateway preflight --backend xiangongyun --role worker
```

| 作用域 | 配置 |
|---|---|
| 两侧相同 | `H3_XGY_DSN` 显式指定同一专库名，`H3_XGY_INSTANCE` 指定同一专用实例，`H3_XGY_MAX_CNY_HOUR` 为相同的正数报价上限 |
| API | `H3_XGY_TENANT` 和 `H3_XGY_TOKEN`，只允许一个验收租户和专用令牌 |
| worker | `H3_XGY_ACCESS_TOKEN`，可选 `H3_XGY_COMFY_TOKEN` |

`local_pass` 仅证明本地配置和依赖静态检查通过。回环检查只检查模板，现场须另核对 SSH 主机密钥、实例归属和网络隔离。两侧的实例与数据库一致性须由部署方核对。`blocked` 退出码为 2，检查 `missing` 和 `fail` 字段，`skipped` 表示尚未执行。预检不打印配置值。

将 `--remote-readonly` 加在对应命令末尾可显式启用只读远端检查。先检查专库 G4 索引、任务及未释放租约，worker 仅在前项通过后 GET 仙宫云实例、库存、镜像价格和余额。实例必须已关机。不会自动建表、迁移、开机、释放、探测 ComfyUI 或提交任务。`readonly_pass` 只证明当前快照，开机前仍重新检查库存与费用。`hardware_verified` 始终为 `false`。

### 单任务约束与验收记录

升级前用原版本清空在途任务并确认释放，停旧进程、备份专库。由库管理员按下节执行 `init` 安装 `g4_one_live_task`。新版本真实模式在缺索引时拒绝接纳和推进。已有多个未释放任务会导致建索引失败，须核对原任务，禁止直接删除。每个专库只允许一个未释放真实任务，含排队和释放未知的任务。相同租户、幂等键、请求与绑定重放返回原任务，其他新任务返回 409。离线模拟保留排队行为。

真机验收需另行授权。单图 5 秒带音频任务释放后，用专库只读连接运行 [g4-evidence.sql](g4-evidence.sql)。通过受控的 PostgreSQL 服务配置选择数据库，使用 `psql -X -v ON_ERROR_STOP=1 -v tenant="$H3_XGY_TENANT" -v task="$TASK_ID" -f services/h3_gateway/g4-evidence.sql`。仅在操作员受控环境保存结果，不公开实例或 prompt ID。

- 核对请求、attempt、任务、prompt 和实例关联，核实首次创建响应丢失后原键重放、重启查询及唯一提交。实际 POST 次数由只记录路径与计数的受控观测补录，人工介入另行填写。缺证据保持 NULL。危险故障注入使用隔离测试。
- 核对 `persisted_before_release`、`shutdown_confirmed`、`stored_hash_matches`，释放后再通过授权输出接口下载并复核实际字节、视频尺寸、时长和音轨。SQL 读回无法替代 HTTP 下载验证。
- 核查脱敏日志和账单。`unknown` 金额保留 NULL。任何未确认释放、重复提交或隐私泄露均停止后续验收。验收记录不自动开启模型展示或生产切换。

## G3 仙宫云内部验收配置

[真实适配器](runtime.py) 只管理浙江一区一台专用既有实例。禁止与 Studio、其他 Gateway 数据库、租户或人工操作共享实例。使用独立的持久化 PostgreSQL 和专用 worker 主机。数据库含提示词和原始媒体，限制角色和备份访问，关闭 SQL 参数记录，单独安排过期数据清理。输出最长 256 MiB，读写和校验需要容纳多份字节副本。

1. 按[实例启动与隧道说明](../xiangongyun_h3/README.md)部署。固定使用[预装 Pinngoo 工作流](../../config/xiangongyun/h3_comfyui_pinngoo.json)。Gateway 校验文件 SHA-256、实例镜像及 ComfyUI 节点接口。模型版本来自工作流声明，权重实际内容须在 G4 核验。
2. API 和 worker 分别注入 `H3_XGY_DSN`、`H3_XGY_INSTANCE` 和 `H3_XGY_MAX_CNY_HOUR`（正数，含镜像费）。API 单独注入 `H3_XGY_TENANT` 和高熵 `H3_XGY_TOKEN`，仅分发给内部验收账号。worker 单独注入 `H3_XGY_ACCESS_TOKEN`，如实例侧配置鉴权再提供 `H3_XGY_COMFY_TOKEN`。禁止将密钥写入仓库或命令行。仅在获准计费的窗口向 worker 注入 `H3_XGY_ALLOW_PAID=1`。
3. 在仓库根目录使用 `python -m services.h3_gateway init --backend xiangongyun`，再运行 `python -m services.h3_gateway api --backend xiangongyun`。健康检查只读数据库，模型列表固定为空。持内部令牌仍可提交单图、5 秒、768p、带音频的验收任务。启用 worker 前核对积压任务，避免延迟执行已失效的授权。
4. `python -m services.h3_gateway worker --backend xiangongyun` 和同参数的 `step` **会产生真实开机、推理、释放和费用**。缺少付费开关时两者拒绝启动。管理地址只允许 `https://api.xiangongyun.com`，只读实例、库存、镜像价格和余额，只写指定实例的开机及关机释放。开机前检查同区单卡 4090 D 48G 库存、合计小时报价上限和至少两小时余额。上限针对报价，不能保证最终总账单。费用回执保持 `unknown`。

任务绑定记录在 `generation_tasks.runtime_binding`。切换实例、额度或工作流前停止接纳，保留原配置 worker 直到原任务释放。变更后的 worker 跳过旧绑定。每 5 秒推进一步，开机意图提交后最多观察 1800 秒，启动结果不明时禁止再次开机。供应商明确拒绝开机且实例读回仍为 `shutdown` 时立即失败并释放租约；只有回执丢失或状态不确定才继续观察。确认运行后若硬件不符或 ComfyUI 就绪超时则请求释放。推理在 3600 秒后按结果未知处理并请求释放。下载后执行 FFprobe 和 FFmpeg 音视频解码，再原子持久化。关机收到肯定回执后最多观察 180 秒。

出现 `unconfirmed` 时 worker 输出安全告警并保留租约。提交或释放响应丢失时 GPU **可能仍在计费**。按上面的事件查询定位任务，在管理端核对原实例、原 prompt 和账单，人工确认停止与释放。禁止用重建数据库消除租约。G3 没有自动解锁或补发操作。回退时先停止接纳、核实所有租约并关闭真实 worker，离线演练使用独立数据库。

## G4 后续生产部署准备（生产后端已落盘，未启用）

本节准备生产部署模板、只读核验脚本和操作边界。2026-12-21 已在生产主机完成固定提交发布目录、专用系统用户/数据库角色、分开的环境文件与未启用的 systemd 单元准备，但**未修改 Nginx/HTTPS 入口、未启动 API/worker/转发服务、未安装付费开关、未开启模型展示或切换产品路由**。实际启用、计费窗口和 G5 路由切换仍需单独授权。模板位于 [deploy/h3-gateway](../../deploy/h3-gateway/README.md)。

### 当前生产准备状态（未启用）

- 发布目录 `/opt/lumenx-h3-gateway/releases/e0142544df47a76fd1138cd430803be8189e0c04`，`current` 指向该版本；上一准备版本 `da6f1c8c47e2958f47fd09a9b17171e55fdf298c` 保留作符号链接回滚。独立 `.venv` 已安装 `services/h3_gateway/requirements.txt`，工作流摘要预检通过。
- 已创建无登录系统用户 `h3_gateway_api`、`h3_gateway_worker`、`h3-tunnel`，以及专用数据库 `h3_gateway_prod`、同名登录角色和最小 DML 权限。已应用 `schema.sql` 与 `postgres-grants.sql`；实测角色可通过 Unix socket peer 认证，API 角色不能读取租约表或删除任务，worker 角色不能删除或 truncate 任务。任务与租约当前为空。
- `/etc/h3-gateway/api.env`、`worker.env`、`tunnel.env` 分别由对应系统用户只读（目录 `0711`，文件 `0400`），令牌和实例绑定未写入仓库或日志；`/etc/h3-gateway/paid.env` 不存在。API 环境保持 `H3_XGY_ALLOW_PAID=0`。
- API、worker 与入口转发 unit 已安装到 `/etc/systemd/system/`，但均未 enable/start；`h3-gateway-api.service` 与 `h3-gateway-worker.service` 为 disabled/inactive，入口转发 unit 为 static/inactive。API/worker 本地预检为 `local_pass`，经授权的 `--remote-readonly` 预检为 `readonly_pass`，`hardware_verified=false`。
- 临时以 API 角色启动回环自检后已停止并确认 `8098` 关闭：健康检查 200、无令牌 401、认证后模型为空、未知任务 404。生产 `lumenx.service`、Nginx、PostgreSQL 监听与数据未改动；公网没有新增监听端口。
- **尚未完成**：专用生产域名与 TLS 证书、Nginx HTTPS 站点安装/重载、入口转发的现场启用与对端确认、常驻 API 服务、真实 worker 激活、G5 产品白名单/路由、监控告警与回滚演练。当前状态不等于生产部署或真机生产验收。

### 拓扑与隔离要求

- **发布目录**：以固定提交准备 `/opt/lumenx-h3-gateway/releases/<commit>`，使用独立 `.venv` 安装 `services/h3_gateway/requirements.txt`，再由 `/opt/lumenx-h3-gateway/current` 符号链接指向当前版本。回滚只切换符号链接并重启服务，不在运行目录内直接打补丁。
- **系统用户**：API 与 worker 分别使用无登录用户 `h3_gateway_api`、`h3_gateway_worker`，不得以 root、Studio 用户或同一环境运行。环境文件放在 `/etc/h3-gateway/`，仅对应服务用户或 root 可读（目录 `0711`，文件 `0400`/`0600`）。
- **数据库**：只使用专用 Gateway 数据库（模板名 `h3_gateway_prod`），禁止与 Studio、LumenX 产品库、其他 Gateway 数据库或租户混用。同一主机首期可使用 PostgreSQL Unix socket + peer 认证，使 OS 用户与数据库角色同名；数据库保持只监听本机。若 API、worker 或数据库跨主机，改用受控私网/加密连接与独立凭证并重新验收。先由数据库 owner 执行 `schema.sql`，再用 [postgres-grants.sql](../../deploy/h3-gateway/postgres-grants.sql) 只授予 API/worker 所需 DML；运行时角色不得拥有 DDL、任务/输出 `DELETE` 或 `TRUNCATE` 权限。升级前停止旧 worker、备份数据库并确认无未释放任务。
- **worker 主机**：worker 应使用专用主机或至少独立系统用户、服务与凭据；若首期与 API 同机，必须先确认资源与隔离并单独验收，不能因此与 Studio 共用实例或凭证。私有回环转发 `127.0.0.1:18188` 指向专用实例 `127.0.0.1:8188`；现场必须确认可用转发方式（SSH 或受控代理）并单独管理转发进程。Pinngoo 实例通过平台容器入口暴露 ComfyUI 且没有实例 SSH 时，使用 [h3-gateway-ingress-forward.service](../../deploy/h3-gateway/h3-gateway-ingress-forward.service) 与 [ingress-forward.js](../../deploy/h3-gateway/ingress-forward.js)，以独立 `h3-tunnel` 用户和只含实例 ID 的 `/etc/h3-gateway/tunnel.env` 运行；上游主机只由实例 ID 按固定后缀推导，不接受任意地址。不要同时启用 SSH 隧道和入口转发。禁止把 `8098`、`18188` 或实例 ComfyUI 端口暴露到公网。
- **HTTPS 入口**：API 仅监听 `127.0.0.1:8098`，前面放独立域名的 Nginx HTTPS 源站（[nginx-h3-gateway.conf](../../deploy/h3-gateway/nginx-h3-gateway.conf)）。G1 客户端只接受无路径、无查询参数、无 userinfo 的 HTTPS origin，因此不能把 Gateway 挂在主站子路径下；域名、TLS 证书和防火墙策略由现场准备。
- **角色与付费隔离**：API 环境不能出现 `H3_XGY_ACCESS_TOKEN`、`H3_XGY_COMFY_TOKEN`；worker 环境不能出现 `H3_XGY_TOKEN`。API 始终保持 `H3_XGY_ALLOW_PAID=0`；`H3_XGY_ALLOW_PAID=1` 只能放在独立 `/etc/h3-gateway/paid.env`（`0600`）。[worker unit](../../deploy/h3-gateway/h3-gateway-worker.service) 在缺少 `paid.env` 时不会启动，且真实 worker 仍会拒绝没有付费开关的进程。
- **模型与路由**：生产部署准备不开启 `/v1/models` 展示，不修改 Studio/Atelier 产品路由或 `XIANGONGYUN_EXECUTION_BACKEND`。G5 产品白名单、路由切换与监控告警接线完成前，生产默认仍使用本地后端。

### 上线前只读核验步骤

1. 以固定提交准备发布目录与虚拟环境，确认 `config/xiangongyun/h3_comfyui_pinngoo.json` 摘要和运行代码一致；不要复制开发者个人目录或本地 `.env`。
2. 创建专用数据库、系统用户与环境文件。先以数据库 owner 应用 schema 并执行 [postgres-grants.sql](../../deploy/h3-gateway/postgres-grants.sql)。然后以对应系统用户分别运行本地预检，保持付费关闭；不要输出环境文件内容：

```sh
runuser -u h3_gateway_api -- sh -c 'set -a; . /etc/h3-gateway/api.env; exec /opt/lumenx-h3-gateway/current/.venv/bin/python -B -m services.h3_gateway preflight --backend xiangongyun --role api'
runuser -u h3_gateway_worker -- sh -c 'set -a; . /etc/h3-gateway/worker.env; exec /opt/lumenx-h3-gateway/current/.venv/bin/python -B -m services.h3_gateway preflight --backend xiangongyun --role worker'
```

   经授权后可在命令末尾追加 `--remote-readonly`，只读核对数据库空闲、专用实例为 `shutdown`、库存、报价上限与余额；仍不创建、开机、提交、下载或释放任务。

3. 安装 [API unit](../../deploy/h3-gateway/h3-gateway-api.service) 与 [worker unit](../../deploy/h3-gateway/h3-gateway-worker.service)，先不安装 `paid.env`、不启用 worker。启动 API 后确认仅监听 `127.0.0.1:8098`、`/v1/health` 可匿名访问、无令牌请求返回 401、模型列表为空、未知任务返回 404。可用只读核验脚本从受信任的操作机检查 HTTPS 入口：

```sh
.venv/bin/python scripts/verify_h3_gateway_deployment.py \
  --origin https://<gateway-host> \
  --token-env /path/to/client.env
```

   `client.env` 只需包含 `H3_XGY_TOKEN`，权限由操作员保护；令牌不进入命令行参数或日志。脚本只发 GET，不提交或取消任务。

4. 替换 Nginx 模板中的域名与证书路径，执行 `nginx -t` 后再按现场流程重载；确认公网只开放 443（及跳转 80），后端端口保持回环。生产部署完成后仍保持模型隐藏；只有完成 G5 门禁和单独授权后才改变该状态。

### 激活、停止与回滚

- **激活真实 worker**：必须再次获得明确计费授权。先确认队列为空、无过期任务和旧绑定任务，安装 `paid.env`，再启动 `h3-gateway-worker.service`；启动后核对任务、租约、日志脱敏和供应商释放。部署准备阶段不得安装 `paid.env`。
- **停止与回滚**：先停 worker，检查 `generation_tasks` 与 `instance_leases` 是否存在未释放或 `unconfirmed`；如有，按 G3/G4 流程核对原实例并完成人工释放，禁止删除数据库或队列来消除状态。再停 API，将 `current` 指回上一发布版本或恢复原 unit/Nginx 配置。保留任务、事件、租约与输出对象，不通过回滚数据库撤销在途任务。
- **尚未完成 / 暂停**：专用生产域名与 TLS 证书、Nginx HTTPS 站点安装/重载、入口转发的现场启用与对端确认、常驻 API 服务、真实 worker 激活、G5 产品白名单/路由以及监控告警仍需现场或后续切片完成。2026-12-21 用户明确暂停 G5，生产后端保持 inactive，不配置生产 HTTPS；恢复前需重新确认访问方式、门禁与计费授权。当前准备状态与静态/只读测试不等于生产部署或真机生产验收。
