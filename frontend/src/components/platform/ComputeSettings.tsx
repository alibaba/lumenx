"use client";

import { useEffect, useState } from "react";
import { KeyRound, ShieldCheck, Sparkles, AlertCircle, CheckCircle2, Coins } from "lucide-react";
import { platformApi, type CreditRechargeOrder } from "@/lib/platformApi";
import { getBillingMode, getCredentialMap, saveComputePreferenceMap, type BillingMode } from "@/lib/computePreference";

type Credential = {
  id: string;
  provider: string;
  label: string;
  masked_key: string;
  status: string;
  last_verified_at?: string | null;
};

export default function ComputeSettings() {
  const [mode, setMode] = useState<BillingMode>(getBillingMode());
  const [enabledCredentials, setEnabledCredentials] = useState<Record<string, string>>(() => getCredentialMap());
  const [credentials, setCredentials] = useState<Credential[]>([]);
  const [balance, setBalance] = useState<number | null>(null);
  const [provider, setProvider] = useState("dashscope");
  const [label, setLabel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [rotating, setRotating] = useState<string | null>(null);
  const [replacement, setReplacement] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [ledger, setLedger] = useState<Array<{ id: string; amount_credits: number; direction: string; reference_type: string; created_at: string }>>([]);
  const [mediaPricing, setMediaPricing] = useState<Array<{ provider: string; model: string; media_kind: string; pricing_version: string; credits_per_unit: number }>>([]);
  const [rechargeYuan, setRechargeYuan] = useState("10");
  const [rechargeRate, setRechargeRate] = useState<number | null>(null);
  const [rechargeOrder, setRechargeOrder] = useState<CreditRechargeOrder | null>(null);
  const [rechargeBusy, setRechargeBusy] = useState(false);
  const [rechargeMessage, setRechargeMessage] = useState<string | null>(null);

  const refresh = () =>
    Promise.all([platformApi.credentials(), platformApi.creditBalance()])
      .then(([items, wallet]) => {
        setCredentials(items);
        setBalance(wallet.available_credits);
      })
      .catch(() => setMessage("算力配置读取失败"));

  const loadLedger = () =>
    platformApi.creditLedger(20).then(items => setLedger(items.map(item => ({
      id: String(item.id), amount_credits: Number(item.amount_credits), direction: String(item.direction),
      reference_type: String(item.reference_type), created_at: String(item.created_at),
    })))).catch(() => setLedger([]));

  useEffect(() => {
    void refresh();
    void loadLedger();
    platformApi.mediaPricing().then(setMediaPricing).catch(() => setMediaPricing([]));
    platformApi.creditExchangeRate().then(rate => setRechargeRate(rate.credits_per_yuan)).catch(() => setRechargeRate(null));
  }, []);

  const rechargeCents = (() => {
    if (!rechargeYuan.trim()) return 0;
    const yuan = Number(rechargeYuan);
    const cents = Math.round(yuan * 100);
    return Number.isFinite(yuan) && yuan >= 1 && yuan <= 100000 && Math.abs(yuan * 100 - cents) < 1e-6 ? cents : 0;
  })();

  const createRecharge = async () => {
    if (rechargeBusy || !rechargeCents) return;
    setRechargeBusy(true);
    setRechargeMessage(null);
    try {
      const order = await platformApi.createRechargeOrder(rechargeCents);
      setRechargeOrder(order);
      setRechargeMessage(`已创建 ${order.credits.toLocaleString()} 积分充值订单，请打开支付宝收银台扫码支付。`);
    } catch (error) {
      setRechargeMessage(error instanceof Error ? error.message : "创建充值订单失败");
    } finally {
      setRechargeBusy(false);
    }
  };

  const refreshRechargeOrder = async () => {
    if (!rechargeOrder || rechargeBusy) return;
    setRechargeBusy(true);
    setRechargeMessage(null);
    try {
      const order = await platformApi.rechargeOrder(rechargeOrder.id);
      setRechargeOrder(order);
      if (order.status === "paid") {
        setRechargeMessage(`充值成功，${order.credits.toLocaleString()} 积分已到账。`);
        await refresh();
        void loadLedger();
      } else {
        setRechargeMessage("订单尚未支付，请完成支付宝扫码支付后再刷新状态。");
      }
    } catch (error) {
      setRechargeMessage(error instanceof Error ? error.message : "读取充值订单失败");
    } finally {
      setRechargeBusy(false);
    }
  };

  const unifiedCredentials = credentials.filter(item => item.provider !== "xiangongyun");
  const hasXiangongyunBinding = credentials.some(item => item.provider === "xiangongyun" && item.status === "active");
  const enabledCredentialEntries = Object.entries(enabledCredentials)
    .map(([provider, ref]) => ({
      provider,
      credential: unifiedCredentials.find(item => item.id === ref && item.provider === provider && item.status === "active"),
    }))
    .filter((entry): entry is { provider: string; credential: Credential } => Boolean(entry.credential));

  const save = () => {
    const next = Object.fromEntries(enabledCredentialEntries.map(({ provider, credential }) => [provider, credential.id]));
    setEnabledCredentials(mode === "byok" ? next : {});
    saveComputePreferenceMap(mode, mode === "byok" ? next : {});
    setMessage("算力来源已保存；下一次生成请求开始生效。");
  };

  const activateCredential = (item: Credential) => {
    const next = { ...enabledCredentials, [item.provider]: item.id };
    setMode("byok");
    setEnabledCredentials(next);
    saveComputePreferenceMap("byok", next);
    setMessage(`已启用「${item.label}」（${item.provider}）；可同时启用其他供应商，调用时会按供应商自动匹配凭证。`);
  };

  const deactivateCredential = (provider: string) => {
    const next = { ...enabledCredentials };
    delete next[provider];
    setEnabledCredentials(next);
    if (Object.keys(next).length === 0) {
      setMode("platform_credits");
      saveComputePreferenceMap("platform_credits", {});
      setMessage("已停用全部 BYOK 凭证，并切换回平台官方算力积分池。");
    } else {
      saveComputePreferenceMap("byok", next);
      setMessage(`已停用 ${provider} 的 BYOK 凭证；其他已启用凭证继续生效。`);
    }
  };

  const addCredential = async () => {
    if (!apiKey.trim() || !label.trim() || busy) return;
    setBusy(true);
    try {
      const created = (await platformApi.createCredential({
        provider,
        label: label.trim(),
        api_key: apiKey.trim(),
      })) as Credential;
      setApiKey("");
      setLabel("");
      setEnabledCredentials(prev => ({ ...prev, [created.provider]: created.id }));
      setMode("byok");
      await refresh();
      setMessage("API-Key 已加密保存并加入待启用列表。请点击「保存算力来源偏好」以启用。");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "API-Key 保存失败");
    } finally { setBusy(false); }
  };

  const manageCredential = async (id: string, action: "rotate" | "revoke") => {
    if (busy) return;
    setBusy(true);
    try {
      if (action === "rotate") await platformApi.rotateCredential(id, replacement.trim());
      else await platformApi.revokeCredential(id);
      setRotating(null);
      setReplacement("");
      if (action === "revoke") {
        const next = Object.fromEntries(Object.entries(enabledCredentials).filter(([, ref]) => ref !== id));
        setEnabledCredentials(next);
        if (Object.keys(next).length === 0 && mode === "byok") {
          setMode("platform_credits");
          saveComputePreferenceMap("platform_credits", {});
        } else if (mode === "byok") {
          saveComputePreferenceMap("byok", next);
        }
      }
      await refresh();
      setMessage(action === "rotate" ? "个人凭证已轮换。" : "个人凭证已撤销；如曾启用，请重新启用并保存算力来源。");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "凭证更新失败");
    } finally { setBusy(false); }
  };

  return (
    <div className="space-y-6">
      {/* 1. 顶置引导卡片：区分“系统级 API-Key”与“个人自备 Key (BYOK)” */}
      <div className="rounded-2xl border border-primary/35 bg-gradient-to-r from-primary/15 via-primary/10 to-surface-inset p-5 sm:p-6 shadow-xl flex flex-col md:flex-row md:items-center justify-between gap-5">
        <div className="space-y-2">
          <div className="inline-flex items-center gap-2 px-2.5 py-0.5 rounded-full bg-primary/20 text-primary text-xs font-semibold">
            <KeyRound size={13} />
            <span>对接大模型 API-Key 完整指引</span>
          </div>
          <h3 className="text-base sm:text-lg font-bold text-foreground">
            找不到大模型 API-Key 的配置入口？
          </h3>
          <p className="text-xs text-text-secondary leading-relaxed max-w-2xl">
            在这里管理自己的供应商凭证（BYOK）：加密保存，仅本人可见可用。平台共享兜底密钥由管理员在「供应商凭证（平台）」标签页维护，共享存储与系统全局密钥在管理后台配置。
          </p>
        </div>

      </div>

      {message && (
        <div
          role="status"
          className="p-4 rounded-xl border border-primary/40 bg-primary/10 text-sm text-foreground flex items-center justify-between shadow-lg backdrop-blur-md"
        >
          <div className="flex items-center gap-2.5">
            <CheckCircle2 size={18} className="text-primary shrink-0" />
            <p className="font-medium">{message}</p>
          </div>
          <button
            type="button"
            onClick={() => setMessage(null)}
            className="text-xs text-text-muted hover:text-foreground px-2 py-1"
          >
            ✕
          </button>
        </div>
      )}

      {/* 2. 算力来源模式切换 */}
      <div className="glass-panel p-6 space-y-4">
        <div>
          <h2 className="text-lg font-semibold text-foreground flex items-center gap-2">
            <Coins size={18} className="text-amber-400" />
            生成算力扣除偏好
          </h2>
          <p className="text-xs text-text-secondary mt-1">
            默认使用平台官方算力积分池，无需注册或绑定第三方账号；GPT Image 2 等模型由平台统一调用并扣除算力积分。只有在您主动选择 BYOK 并配置个人凭证时，才会使用您自己的服务商账号。
          </p>
        </div>

        <div className="grid md:grid-cols-2 gap-4">
          <button
            type="button"
            className={`rounded-xl border p-4 text-left transition-all ${
              mode === "platform_credits"
                ? "border-primary bg-primary/10 shadow-sm"
                : "border-glass-border hover:border-primary/30 bg-surface/50"
            }`}
            onClick={() => setMode("platform_credits")}
          >
            <div className="flex items-center justify-between mb-1">
              <strong className="text-foreground text-sm">平台官方算力积分池</strong>
              {mode === "platform_credits" && (
                <span className="text-[0.625rem] px-2 py-0.5 rounded bg-primary text-white font-semibold">已选</span>
              )}
            </div>
            <p className="text-xs text-text-secondary mt-1 leading-relaxed">
              由平台按统一汇率承担 Provider 调用费用。您当前账户可用余额：
              <span className="font-mono font-bold text-amber-400 ml-1">
                {balance != null ? balance.toLocaleString() : "—"} 算力
              </span>
            </p>
          </button>

          <button
            type="button"
            className={`rounded-xl border p-4 text-left transition-all ${
              mode === "byok"
                ? "border-primary bg-primary/10 shadow-sm"
                : "border-glass-border hover:border-primary/30 bg-surface/50"
            }`}
            onClick={() => setMode("byok")}
          >
            <div className="flex items-center justify-between mb-1">
              <strong className="text-foreground text-sm">我的自备凭证 (BYOK)</strong>
              {mode === "byok" && (
                <span className="text-[0.625rem] px-2 py-0.5 rounded bg-primary text-white font-semibold">已选</span>
              )}
            </div>
            <p className="text-xs text-text-secondary mt-1 leading-relaxed">
              仅在支持个人凭证的生成入口使用；保存了凭证不代表该模型已接入个人计费。
            </p>
            <p className="text-xs text-text-secondary mt-1 leading-relaxed">
              当前激活凭证：
              <span className="font-medium text-foreground">
                {enabledCredentialEntries.length
                  ? enabledCredentialEntries.map(({ provider, credential }) => `${credential.label}（${provider}）`).join("、")
                  : "未选择"}
              </span>
            </p>
            {mode === "byok" && enabledCredentialEntries.length === 0 && (
              <p className="text-xs text-status-processing-fg mt-1 leading-relaxed">
                尚未启用统一 BYOK 凭证，请在下方已保存凭证列表点击「设为当前」。
              </p>
            )}
          </button>
        </div>

        {mode === "byok" && (
          <div className="pt-2 space-y-2">
            <label className="text-xs text-text-muted font-medium">已启用的 BYOK 凭证（按供应商自动匹配，可同时启用多个；请点击下方保存）</label>
            {enabledCredentialEntries.length === 0 ? (
              <p className="text-xs text-text-muted">请在下方「已保存的自备凭证列表」中点击「设为当前」启用凭证。</p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {enabledCredentialEntries.map(({ provider, credential }) => (
                  <span key={provider} className="inline-flex items-center gap-2 rounded-lg border border-primary/30 bg-primary/10 px-2.5 py-1 text-xs">
                    <span className="font-medium text-foreground">{credential.label}</span>
                    <span className="text-primary">· {provider}</span>
                    <button
                      type="button"
                      className="text-text-muted hover:text-status-failed-fg"
                      aria-label={`停用 ${provider} 凭证`}
                      onClick={() => deactivateCredential(provider)}
                    >
                      停用
                    </button>
                  </span>
                ))}
              </div>
            )}
          </div>
        )}

        <div className="pt-2">
          <button
            type="button"
            className="bg-primary text-white text-xs px-5 py-2.5 rounded-xl font-semibold hover:bg-primary/90 transition-all shadow-md disabled:opacity-50"
            onClick={save}
            disabled={mode === "byok" && enabledCredentialEntries.length === 0}
          >
            保存算力来源偏好
          </button>
        </div>
      </div>

      <div className="glass-panel p-6 space-y-4">
        <div>
          <h2 className="text-base font-semibold text-foreground">支付宝充值算力积分</h2>
          <p className="text-xs text-text-secondary mt-1">
            当前平台兑换比例：1 元 = {rechargeRate != null ? rechargeRate.toLocaleString() : "—"} 积分。创建订单后打开支付宝收银台即可扫码支付，到账后可用于平台支持的图像模型。
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <label className="block space-y-1 text-xs">
            <span className="text-text-muted">充值金额（元）</span>
            <input className="glass-input w-40" type="number" min={1} max={100000} step="0.01" value={rechargeYuan}
              onChange={event => setRechargeYuan(event.target.value)} />
          </label>
          <button type="button" className="glass-button text-xs" disabled={rechargeBusy || !rechargeCents}
            onClick={() => void createRecharge()}>
            {rechargeBusy ? "处理中…" : "创建充值订单"}
          </button>
          {rechargeCents > 0 && rechargeRate != null && (
            <span className="text-xs text-text-secondary pb-2">预计到账 {Math.floor(rechargeCents * rechargeRate / 100).toLocaleString()} 积分</span>
          )}
        </div>
        {rechargeOrder?.status === "pending" && rechargeOrder.payment_url && (
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-primary/30 bg-primary/5 p-3 text-xs">
            <span>订单 {rechargeOrder.out_trade_no} · ¥{(rechargeOrder.amount_cents / 100).toFixed(2)} · {rechargeOrder.credits.toLocaleString()} 积分</span>
            <a className="glass-button" href={rechargeOrder.payment_url} target="_blank" rel="noopener noreferrer">打开支付宝收银台扫码支付</a>
            <button type="button" className="glass-button" disabled={rechargeBusy} onClick={() => void refreshRechargeOrder()}>我已完成支付，刷新状态</button>
          </div>
        )}
        {rechargeOrder?.status === "paid" && (
          <p className="text-xs text-emerald-400">订单 {rechargeOrder.out_trade_no} 已支付，{rechargeOrder.credits.toLocaleString()} 积分已到账。</p>
        )}
        {rechargeMessage && <p role="status" className="text-xs text-text-secondary">{rechargeMessage}</p>}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="glass-panel p-6 space-y-3">
          <h2 className="text-base font-semibold text-foreground">平台媒体积分单价</h2>
          <p className="text-xs text-text-secondary">平台积分池当前生效的图片、视频和音频单价；模型为 * 表示该供应商默认价。</p>
          {mediaPricing.length === 0 ? (
            <p className="text-xs text-text-muted">暂无已发布的媒体单价。</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="text-text-muted"><th className="py-1">供应商</th><th>模型</th><th>类型</th><th>积分/单位</th></tr>
                </thead>
                <tbody>
                  {mediaPricing.map(item => (
                    <tr key={`${item.provider}-${item.model}-${item.media_kind}-${item.pricing_version}`} className="border-t border-glass-border">
                      <td className="py-1.5">{item.provider}</td>
                      <td className="font-mono">{item.model}</td>
                      <td>{{ image: "图片", video: "视频", audio: "音频" }[item.media_kind] ?? item.media_kind}</td>
                      <td className="font-mono font-semibold text-amber-400">{item.credits_per_unit}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        <div className="glass-panel p-6 space-y-3">
          <h2 className="text-base font-semibold text-foreground">最近积分流水</h2>
          <p className="text-xs text-text-secondary">展示预扣、结算、释放和发放记录；最终可用余额以账户余额为准。</p>
          {ledger.length === 0 ? (
            <p className="text-xs text-text-muted">暂无积分流水。</p>
          ) : (
            <ul className="space-y-2 text-xs">
              {ledger.map(entry => {
                const debit = entry.direction === "debit";
                return (
                  <li key={entry.id} className="flex items-center justify-between gap-3 border-t border-glass-border pt-2 first:border-t-0 first:pt-0">
                    <span className="text-text-secondary">
                      {{ grant: "管理员发放", reservation: "生成预扣", settlement: "生成结算", release: "预扣释放", refund: "退款" }[entry.reference_type] ?? entry.reference_type}
                      <span className="ml-2 text-text-muted">{entry.created_at.slice(0, 19).replace("T", " ")}</span>
                    </span>
                    <span className={`font-mono font-semibold ${debit ? "text-status-failed-fg" : "text-emerald-400"}`}>
                      {debit ? "-" : "+"}{entry.amount_credits.toLocaleString()}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>

      {/* 3. 添加创作者自备 API-Key */}
      <div className="glass-panel p-6 space-y-4">
        <div>
          <h2 className="text-lg font-semibold text-foreground flex items-center gap-2">
            <ShieldCheck size={18} className="text-emerald-400" />
            添加创作者自备凭证 (BYOK)
          </h2>
          <p className="text-xs text-text-secondary mt-1">
            API-Key 明文仅在提交时通过加密通道写入服务器凭据库，按登录账号隔离，前端仅展示脱敏指纹，保障个人密钥安全。
          </p>
        </div>

        <div className="grid md:grid-cols-3 gap-3">
          <div>
            <label className="text-xs text-text-muted mb-1 block">Provider 供应商</label>
            <select
              className="glass-input w-full cursor-pointer"
              value={["dashscope", "minimax", "kling", "vidu", "mulerouter"].includes(provider) ? provider : "custom"}
              onChange={event => {
                const val = event.target.value;
                setProvider(val === "custom" ? "" : val);
              }}
            >
              <option value="minimax">MiniMax 开放平台 (文本 / H3-Image / Image-01)</option>
              <option value="dashscope">阿里百炼 (DashScope / 万相 / Qwen)</option>
              <option value="kling">快手可灵 (Kling 视频大模型)</option>
              <option value="vidu">生数科技 (Vidu 视频大模型)</option>
              <option value="mulerouter">MuleRouter (Seedance 2.0 / GPT-Image-2)</option>
              <option value="custom">其他自定义 Provider</option>
            </select>
            {!["dashscope", "minimax", "kling", "vidu", "mulerouter"].includes(provider) && (
              <input
                className="glass-input w-full mt-2"
                placeholder="输入自定义 Provider 名称"
                value={provider}
                onChange={event => setProvider(event.target.value)}
              />
            )}
          </div>
          <div>
            <label className="text-xs text-text-muted mb-1 block">凭证备注名称</label>
            <input
              className="glass-input w-full"
              placeholder={provider === "minimax" ? "例如: 我的个人 MiniMax 密钥" : "例如: 我的专属账号"}
              value={label}
              onChange={event => setLabel(event.target.value)}
            />
          </div>
          <div>
            <label className="text-xs text-text-muted mb-1 block">API-Key 密钥明文</label>
            <input
              className="glass-input w-full font-mono text-xs"
              type="password"
              placeholder={provider === "minimax" ? "sk-cp-... 或 eyJhbGciOi..." : "sk-..."}
              value={apiKey}
              onChange={event => setApiKey(event.target.value)}
              maxLength={8192}
            />
          </div>
        </div>

        {provider === "minimax" && (
          <div className="text-xs text-text-muted flex items-center gap-1.5 bg-surface-inset/60 p-2.5 rounded-lg border border-glass-border">
            <span className="text-primary font-semibold">MiniMax 独立隔离凭证：</span>
            <span>已支持 MiniMax-M4 / DeepSeek-Flash 等文本模型（剧本改写）与 H3-Image / Image-01 图像模型，调用直接扣减您个人的 MiniMax 账户额度。</span>
            <a
              href="https://platform.minimaxi.com/"
              target="_blank"
              rel="noopener noreferrer"
              className="text-primary hover:underline ml-auto shrink-0"
            >
              前往 MiniMax 控制台获取 Key →
            </a>
          </div>
        )}

        <button
          type="button"
          className="glass-button text-xs font-semibold px-4 py-2 hover:border-primary disabled:opacity-50"
          onClick={() => void addCredential()}
          disabled={busy || !provider.trim() || !label.trim() || !apiKey.trim()}
        >
          加密保存此凭证
        </button>

        {credentials.length > 0 && (
          <div className="mt-5 space-y-2 border-t border-glass-border pt-4">
            <h4 className="text-xs font-semibold text-text-secondary">已保存的自备凭证列表</h4>
            {unifiedCredentials.map(item => (
              <div
                key={item.id}
                className="flex items-center justify-between border border-glass-border rounded-xl px-4 py-2.5 text-xs bg-surface/40"
              >
                <div className="flex items-center gap-2 font-mono">
                  <span className="font-semibold text-foreground font-sans">{item.label}</span>
                  <span className="text-text-muted">·</span>
                  <span className="px-2 py-0.5 rounded bg-primary/10 text-primary border border-primary/20 text-[10px]">
                    {item.provider}
                  </span>
                  <span className="text-text-muted">{item.masked_key}</span>
                </div>
                {item.status === "active" && (
                  <div className="flex flex-wrap items-center gap-2">
                    {mode === "byok" && enabledCredentials[item.provider] === item.id ? (
                      <span className="text-[10px] px-2 py-0.5 rounded bg-primary/10 text-primary border border-primary/20">当前使用</span>
                    ) : (
                      <button type="button" disabled={busy} onClick={() => activateCredential(item)}>设为当前</button>
                    )}
                    {rotating === item.id ? (
                      <>
                        <input type="password" aria-label="新 API-Key" value={replacement} onChange={e => setReplacement(e.target.value)} />
                        <button type="button" disabled={busy || !replacement.trim()} onClick={() => void manageCredential(item.id, "rotate")}>保存新密钥</button>
                        <button type="button" onClick={() => { setRotating(null); setReplacement(""); }}>取消</button>
                      </>
                    ) : <button type="button" disabled={busy} onClick={() => { setRotating(item.id); setReplacement(""); }}>轮换</button>}
                    <button type="button" disabled={busy} className="text-status-failed-fg" onClick={() => void manageCredential(item.id, "revoke")}>撤销</button>
                  </div>
                )}
                {item.status !== "active" && <span>已撤销</span>}
              </div>
            ))}
            {hasXiangongyunBinding && (
              <p className="text-xs text-text-muted leading-relaxed pt-1">
                仙宫云 H3 账号由「仙宫云 H3 GPU 算力」标签独立绑定和管理，不占用当前 BYOK 凭证；将 MiniMax 设为当前凭证不会影响仙宫云 H3 生成视频。
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
