# Native MiniMax H3 Ref2VA runtime on Xiangongyun

This is the **internal runtime layer**, not the Studio-facing gateway. It binds SGLang to loopback only. Do not map port 30011 to Xiangongyun's public application ingress. The authenticated, durable gateway is separate and not implemented here.

## Local build only

```sh
docker buildx build --platform linux/amd64 --load \
  -t lumenx-xiangongyun-h3:sglang-0.5.23 services/xiangongyun_h3
```

The pinned base is the AMD64 manifest of `lmsysorg/sglang:v0.5.23` (NVIDIA CUDA 13), roughly 16.1 GB of compressed layers. Allow substantially more free space for extraction and build storage. The build verifies that SGLang, ffmpeg and ffprobe are present. It does not download weights or require a GPU, but a successful build does not verify inference or driver compatibility.

## WebDAV storage preflight (no GPU required)

Do not use `hf download --cache-dir /root/cloud/...`: this mount rejected symlink creation. Instead, download into an ordinary directory with `--local-dir`. Keep the repository-shaped path so SGLang can recognize the model and the launcher can use the same pinned revision without a network lookup. Keep the downloader's temporary/cache metadata separate from weights when assessing available space.

```sh
REV=12253298adb81e36757eabebb81d2ba1c0cc70cc
ROOT=/root/cloud/h3-hub
SNAPSHOT="$ROOT/models--MiniMaxAI--MiniMax-H3/snapshots/$REV"
SHARD=Ref2VA/transformer/model-00001-of-00013.safetensors
hf download MiniMaxAI/MiniMax-H3 "$SHARD" --revision "$REV" --local-dir "$SNAPSHOT"
python3 verify-shard.py "$SNAPSHOT/$SHARD"
```

This checks a real **5,227,812,968-byte** shard against the pinned official [size and LFS SHA-256](https://huggingface.co/api/models/MiniMaxAI/MiniMax-H3/revision/12253298adb81e36757eabebb81d2ba1c0cc70cc?blobs=true), reading every byte using mmap. Run the check against the **actual destination mount**, ideally from a fresh mount or another authorized non-GPU host to avoid mistaking a warm client cache for storage performance. A pass verifies that shard, not the complete model or acceptable inference throughput. If it fails, stop and use a sufficiently large native block filesystem rather than the current system disk.

After the single-shard check passes, stage the rest with `hf download MiniMaxAI/MiniMax-H3 --revision "$REV" --include 'Ref2VA/**' LICENSE --local-dir "$SNAPSHOT"`. This reuses the staged shard and does not require symlinks for model files. Budget at least 160 GB for the snapshot plus any separate runtime or download-cache space. Do not start a GPU just to stage the files.

## Runtime inputs

- Mount the Hugging Face **hub cache root** read-only at `/models`, preserving snapshot-to-blob links. Prepare only `Ref2VA/**` and `LICENSE` from `MiniMaxAI/MiniMax-H3` at `12253298adb81e36757eabebb81d2ba1c0cc70cc` in an authorized environment. No network fallback to `main` is configured. The launcher checks key files for presence; this is not an integrity check of every shard.
- The default `four-gpu` profile preserves the official topology. To test the separate single-card profile directly on an authorized cloud base with SGLang 0.5.23 and ffmpeg/ffprobe installed, run `H3_PROFILE=single-gpu-offload H3_HUB_CACHE_ROOT=/root/cloud/h3-hub sh serve-ref2va.sh`. It uses native Ref2VA precision, one GPU, memory mode, and layerwise offload with no resident DiT layers. It is experimental: RTX 4090 D 48G / 120 GB host RAM and 15-second 768p Ref2VA have not passed hardware acceptance. Keep Studio disabled pending gateway and hardware verification.
- Do not publish a weight-bearing image or make generation available to users on the strength of this build. See the [pinned license](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/12253298adb81e36757eabebb81d2ba1c0cc70cc/LICENSE) and [local source notes](../../docs/1-api-reference/xiangongyun-h3.md).


## Gateway G3 的 Pinngoo ComfyUI 部署

这条路径使用已有 Pinngoo 镜像 `4750495f-12bf-4bd7-93f4-f05b20dcbb77`。上面的原生 SGLang Dockerfile 和 30011 端口独立保留。参见 [Gateway 配置](../h3_gateway/README.md)。以下文件为待 G4 验证的部署模板。

- 在专用实例中关闭镜像默认的公网应用入口和旧 ComfyUI 自启动项。设置 `H3_COMFY_HOME` 指向预装 ComfyUI 目录，可用 `H3_COMFY_PYTHON` 指定镜像解释器。将 `sh /opt/h3/serve-comfyui.sh` 配为开机命令，脚本取自 [serve-comfyui.sh](serve-comfyui.sh)。核实只监听 `127.0.0.1:8188`，禁用代理公开转发。限制自定义节点日志和输入输出目录访问，验收后清理残留媒体。
- 在 Linux worker 主机安装 [gateway-tunnel.service](gateway-tunnel.service)。为独立账号 `h3-tunnel` 配置 `/etc/h3/ssh_config` 的 `Host h3-dedicated`，由运维填写该实例 SSH 的 `HostName`、`Port`、`User` 和 `IdentityFile`。通过独立可信渠道核实该实例主机密钥，固定到 `/etc/h3/known_hosts`。限制远端密钥只能转发至 `127.0.0.1:8188`。实例重启若 SSH 地址变化，先复核绑定再更新。禁止关闭主机密钥校验。
- 若 Pinngoo 实例只暴露平台容器入口而没有可用 SSH，改用生产模板 [h3-gateway-ingress-forward.service](../../deploy/h3-gateway/h3-gateway-ingress-forward.service)：独立账号 `h3-tunnel` 读取 `/etc/h3-gateway/tunnel.env` 中的专用实例 ID，[ingress-forward.js](../../deploy/h3-gateway/ingress-forward.js) 只监听 `127.0.0.1:18188` 并转发到该实例的容器入口；两种转发方式不要同时启用。生产环境需要 `node` 可执行文件且禁止公网暴露 `18188` 或容器 ComfyUI 端口。
- 由 worker 主机的 systemd 在验收窗口启动该单元，实例启动期间会重连。本地 `127.0.0.1:18188` 仅供同一可信主机的 worker 使用。先确认隧道对端和专用实例一致，禁止多实例复用此端口。验收结束停止单元。未确认私有链路时保持付费开关关闭。
