export interface LlmModelOption {
    id: string;
    label: string;
}

/** Shared LLM choices for rewrite and workflow step model selectors. */
export const LLM_MODEL_OPTIONS: LlmModelOption[] = [
    { id: "", label: "系统默认（自动选择）" },
    { id: "qwen3.7-plus", label: "qwen3.7-plus · 通义千问 3.7 Plus（最新）" },
    { id: "qwen3.6-plus", label: "qwen3.6-plus · 通义千问 3.6 Plus" },
    { id: "qwen3.6-flash", label: "qwen3.6-flash · 通义千问 3.6 Flash（更快）" },
    { id: "kimi-k2.6", label: "kimi-k2.6 · Moonshot Kimi K2.6" },
    { id: "MiniMax-M4", label: "MiniMax-M4 · MiniMax M4（旗舰）" },
    { id: "MiniMax-M4-Highspeed", label: "MiniMax-M4-Highspeed · MiniMax M4 Highspeed（更快）" },
    { id: "MiniMax-M3.1-Flash", label: "MiniMax-M3.1-Flash · MiniMax M3.1 Flash（轻量）" },
    { id: "MiniMax-M3", label: "MiniMax-M3 · MiniMax M3" },
    { id: "DeepSeek-Flash", label: "DeepSeek-Flash · DeepSeek V4.1 Flash 1214（1M 上下文 · MiniMax）" },
];
