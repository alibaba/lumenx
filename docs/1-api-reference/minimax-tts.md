# MiniMax TTS (T2A v2) API Reference

- **Source URL**: `https://platform.minimaxi.com/document/T2A%20V2`；`https://platform.minimax.io/docs/api-reference/speech-t2a-http`
- **Endpoint**: `POST https://api.minimaxi.com/v1/t2a_v2`（订阅 Key `sk-cp-` 可回退 `https://api.minimax.io/v1/t2a_v2`；`MINIMAX_BASE_URL` 可覆盖）
- **Capture Date**: `2026-12-20`
- **Provider**: `minimax` (MiniMax / 海螺 AI)
- **Models**: 默认 `speech-2.8-hd`（系统音色 catalog 统一使用该模型）
- **Voice catalog metadata**: `POST /v1/get_voice` 请求体 `{"voice_type": "system"}`，生产只读查询返回系统音色列表；2026-12-20 捕获 327 个系统音色，合并 5 个既有精选条目后 Studio 内置 332 个 MiniMax 系统音色（`src/audio/minimax_voice_catalog.py`）。其中 46 个精选音色（普通话、粤语、英语）标记 `featured: true` 并显示在「系统音色」的「MiniMax 语音」分组；完整 332 个音色在「MiniMax 音色库」标签页中按名称/ID/性别搜索、按语言筛选并分页展示。Atelier 不暴露本组音色。

## Authentication

- `Authorization: Bearer <MINIMAX_API_KEY>`
- 平台积分模式使用平台 `MINIMAX_API_KEY`；BYOK 模式使用请求级绑定的 `minimax` 个人凭证，缺少个人凭证时在调用供应商前拒绝，不回退平台 Key。
- T2A v2 不使用 GroupId 查询参数。

## Request

```json
{
  "model": "speech-2.8-hd",
  "text": "你好，这是音色试听。",
  "stream": false,
  "output_format": "hex",
  "voice_setting": {
    "voice_id": "male-qn-qingse",
    "speed": 1.0,
    "vol": 1.0,
    "pitch": 0
  },
  "audio_setting": {
    "sample_rate": 32000,
    "bitrate": 128000,
    "format": "mp3",
    "channel": 1
  }
}
```

- `speed`：0.5–2；`vol`：0.1–10（Studio 界面音量 50 映射为 1.0）；`pitch`：-12–12 半音。
- Studio 的 `speech_rate`、界面 `volume` 与 `pitch_rate` 在 `TTSProcessor.prepare` 转换；不支持文本指令的音色将 `instructions` 记录为未传输。
- `output_format: "hex"` 时 `data.audio` 为音频字节的十六进制字符串。
- 音色库中的非精选音色与精选音色共用同一 T2A v2 请求、平台积分/BYOK 凭证规则、预览缓存与错误映射；`featured` 仅控制前端展示分组，不改变供应商调用。

## Response

```json
{
  "data": {
    "audio": "494433...",
    "status": 2
  },
  "trace_id": "trace-id",
  "base_resp": {
    "status_code": 0,
    "status_msg": "success"
  }
}
```

## Common Status Codes

- `0` / `1`：成功
- `1001`：超时
- `1002` / `2045`：限流
- `1004`：认证失败 / API Key 无效
- `1008`：账户余额不足
- `1026` / `1027`：文本或输入校验失败
- `1042`：非法字符
- `2013`：参数错误
- `2038`：账户未实名认证

LumenX 将上述错误映射为可操作的中文说明（余额、凭证、限流、超时、实名、参数/文本等），不向界面暴露密钥或原始异常堆栈；日志保留原始状态与错误信息用于排查。
