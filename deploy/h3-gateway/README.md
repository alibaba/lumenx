# H3 Gateway 生产部署模板

这些文件用于 G4 后续生产部署准备。2026-12-21 已在生产主机按固定提交准备发布目录、专用用户/数据库角色、分开的环境文件和未启用的 systemd 单元；**这些文件不会自动安装、启动付费 worker、开启模型展示或切换产品路由，也不代表 HTTPS 生产入口已部署**。完整步骤、门禁与回滚见 [H3 Gateway 说明](../../services/h3_gateway/README.md)。

| 文件 | 用途 |
|---|---|
| [h3-gateway-api.service](h3-gateway-api.service) | API systemd 模板，仅监听回环 `8098` |
| [h3-gateway-worker.service](h3-gateway-worker.service) | 真实 worker systemd 模板，缺少付费开关或 `paid.env` 时不启动 |
| [nginx-h3-gateway.conf](nginx-h3-gateway.conf) | 独立 HTTPS 源站反向代理模板，域名和证书需现场替换 |
| [h3-gateway-ingress-forward.service](h3-gateway-ingress-forward.service) | Pinngoo 平台容器入口到回环 `18188` 的转发单元模板，禁止公网暴露 |
| [ingress-forward.js](ingress-forward.js) | 仅绑定 `127.0.0.1:18188` 的受控转发脚本，上游主机只由专用实例 ID 推导 |
| [tunnel.env.template](tunnel.env.template) | 转发进程专用环境模板，只含实例 ID，不含管理或推理凭证 |
| [api.env.template](api.env.template) | API 侧环境变量模板，不含真实密钥 |
| [worker.env.template](worker.env.template) | worker 侧环境变量模板，不含真实密钥 |
| [paid.env.template](paid.env.template) | 仅获准计费窗口使用的付费开关模板 |
| [postgres-grants.sql](postgres-grants.sql) | 生产数据库运行时角色的最小 DML 授权 |

部署前必须以固定提交准备发布目录、创建独立系统用户与数据库角色，并先运行 `preflight`。模板中的占位域名、路径和凭据必须由操作员替换；不要把真实环境文件、实例 ID、令牌或数据库密码提交到仓库。
