"use client";

import { useEffect, useRef, useState } from "react";
import { platformApi, type AdminUser, type ComputeCenterSettings } from "@/lib/platformApi";

export default function AdminComputeCenter() {
  const [settings, setSettings] = useState<ComputeCenterSettings | null>(null);
  const [key, setKey] = useState("");
  const [clearKey, setClearKey] = useState(false);
  const [saving, setSaving] = useState(false);
  const [settingsMessage, setSettingsMessage] = useState("");
  const [userId, setUserId] = useState("");
  const [query, setQuery] = useState("");
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [searching, setSearching] = useState(false);
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [granting, setGranting] = useState(false);
  const [grantMessage, setGrantMessage] = useState("");
  const grantAttempt = useRef<{ payload: string; id: string } | null>(null);

  useEffect(() => {
    let active = true;
    platformApi.adminComputeCenter().then((value) => {
      if (active) setSettings(value);
    }).catch(() => {
      if (active) setSettingsMessage("读取算力中心配置失败，请重新打开此标签页。");
    });
    return () => { active = false; };
  }, []);

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!settings || saving) return;
    setSaving(true);
    setSettingsMessage("");
    try {
      const { endpoint, credits_per_yuan } = settings;
      setSettings(await platformApi.saveAdminComputeCenter({
        endpoint, credits_per_yuan, api_key: clearKey ? "" : key.trim() || undefined,
      }));
      setKey("");
      setClearKey(false);
      setSettingsMessage("配置已保存。");
    } catch (error) {
      setSettingsMessage(error instanceof Error ? error.message : "保存失败。");
    } finally {
      setSaving(false);
    }
  };

  const search = async (event: React.FormEvent) => {
    event.preventDefault();
    if (searching || granting || !query.trim()) return;
    setSearching(true);
    setUsers([]);
    setUserId("");
    setGrantMessage("");
    try {
      const result = await platformApi.adminUsers({ query: query.trim(), active: "true" });
      setUsers(result.items);
      if (!result.items.length) setGrantMessage("没有找到启用的用户。");
      else if (result.total > result.items.length) setGrantMessage("结果较多，请输入更完整的用户名。");
    } catch (error) {
      setGrantMessage(error instanceof Error ? error.message : "搜索用户失败。");
    } finally {
      setSearching(false);
    }
  };

  const grant = async (event: React.FormEvent) => {
    event.preventDefault();
    if (granting || !userId || !reason.trim() || !Number.isSafeInteger(Number(amount)) || Number(amount) < 1) return;
    const payload = { user_id: userId, amount_credits: Number(amount), reason: reason.trim() };
    const serialized = JSON.stringify(payload);
    if (grantAttempt.current?.payload !== serialized) {
      grantAttempt.current = { payload: serialized, id: crypto.randomUUID() };
    }
    setGranting(true);
    setGrantMessage("");
    try {
      const result = await platformApi.adminGrantCredits({ ...payload, idempotency_key: grantAttempt.current.id });
      setGrantMessage(`已发放 ${result.amount_credits.toLocaleString()} 积分。`);
      grantAttempt.current = null;
      setAmount("");
      setReason("");
    } catch (error) {
      setGrantMessage(error instanceof Error ? error.message : "发放失败。");
    } finally {
      setGranting(false);
    }
  };

  return (
    <div className="grid gap-5 xl:grid-cols-2">
      <form className="glass-panel space-y-4 p-5" onSubmit={save}>
        <h3 className="text-lg font-semibold">平台算力中心</h3>
        <p className="text-sm text-text-secondary">保存服务地址和密钥，供后续接入算力中心。兑换比例保存后应用于用户钱包。</p>
        {settings && (
          <fieldset disabled={saving} className="space-y-4">
            <label className="block space-y-1 text-sm">
              <span>算力中心服务地址</span>
              <input className="glass-input w-full" type="url" maxLength={2048} value={settings.endpoint}
                onChange={(event) => setSettings({ ...settings, endpoint: event.target.value })} />
            </label>
            <label className="block space-y-1 text-sm">
              <span>算力中心 API Key</span>
              <input className="glass-input w-full" type="password" autoComplete="new-password" maxLength={4096}
                disabled={clearKey} placeholder={settings.key_configured ? "已配置，输入新密钥可替换" : "待配置"}
                value={key} onChange={(event) => setKey(event.target.value)} />
            </label>
            {settings.key_configured && (
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={clearKey} onChange={(event) => setClearKey(event.target.checked)} />清除已保存的密钥
              </label>
            )}
            <label className="block space-y-1 text-sm">
              <span>每 1 元钱包收益可兑换的算力积分</span>
              <input className="glass-input w-full" type="number" min={1} max={1000000} required
                value={settings.credits_per_yuan || ""} onChange={(event) => setSettings({ ...settings, credits_per_yuan: Number(event.target.value) })} />
            </label>
            <button type="submit" className="glass-button">{saving ? "保存中…" : "保存算力中心配置"}</button>
          </fieldset>
        )}
        {settingsMessage && <p role="status" className="text-sm text-text-secondary">{settingsMessage}</p>}
      </form>
      <section className="glass-panel space-y-4 p-5">
        <h3 className="text-lg font-semibold">发放用户积分</h3>
        <form className="flex flex-wrap items-end gap-2" onSubmit={search}>
          <label className="block flex-1 space-y-1 text-sm">
            <span>搜索用户</span>
            <input className="glass-input w-full" value={query} required disabled={searching || granting}
              onChange={(event) => { setQuery(event.target.value); setUsers([]); setUserId(""); }} />
          </label>
          <button type="submit" className="glass-button" disabled={searching || granting}>查找</button>
        </form>
        <form onSubmit={grant}>
        <fieldset disabled={granting || searching} className="space-y-4">
          <label className="block space-y-1 text-sm">
            <span>发放对象</span>
            <select className="glass-input w-full" required value={userId} onChange={(event) => setUserId(event.target.value)}>
              <option value="">选择用户</option>
              {users.map((user) => <option key={user.id} value={user.id}>{user.username}</option>)}
            </select>
          </label>
          <label className="block space-y-1 text-sm">
            <span>积分数量</span>
            <input className="glass-input w-full" type="number" required min={1} max={1000000000} value={amount}
              onChange={(event) => setAmount(event.target.value)} />
          </label>
          <label className="block space-y-1 text-sm">
            <span>发放原因</span>
            <input className="glass-input w-full" required maxLength={200} value={reason} onChange={(event) => setReason(event.target.value)} />
          </label>
          <button type="submit" className="glass-button">{granting ? "发放中…" : "发放积分"}</button>
        </fieldset>
        </form>
        {grantMessage && <p role="status" className="text-sm text-text-secondary">{grantMessage}</p>}
      </section>
    </div>
  );
}
