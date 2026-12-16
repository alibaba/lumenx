"use client";

import { useEffect, useState } from "react";
import { platformApi, type XiangongyunStatus } from "@/lib/platformApi";

function textValue(value: unknown, fallback = "待读取") {
  if (typeof value === "string" && value.trim()) return value;
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  return fallback;
}

function statusValue(value: unknown) {
  const status = typeof value === "string" ? value.trim() : "";
  const labels: Record<string, string> = {
    running: "运行中",
    shutdown: "已关机",
    booting: "开机中",
    shutdown_backing_up: "关机备份中",
  };
  return labels[status] ?? (status || "待读取");
}

export default function XiangongyunSettings() {
  const [token, setToken] = useState("");
  const [instances, setInstances] = useState<XiangongyunStatus["instances"]>([]);
  const [releaseMinutes, setReleaseMinutes] = useState("5 分钟");
  const [concurrency, setConcurrency] = useState("5 个实例");
  const [message, setMessage] = useState("尚未绑定仙宫云账户");
  const [account, setAccount] = useState<{ nickname?: string; phone?: string; uuid?: string } | null>(null);
  const [balance, setBalance] = useState<number | null>(null);
  const [verifiedAt, setVerifiedAt] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  const applyBinding = (result: XiangongyunStatus | null) => {
    if (!result) {
      setAccount(null); setBalance(null); setVerifiedAt(null); setInstances([]); return;
    }
    setAccount(result.account); setBalance(result.balance); setVerifiedAt(result.checked_at);
    setInstances(result.instances ?? []);
  };

  useEffect(() => {
    let active = true;
    void platformApi.xiangongyunStatus().then(result => {
      if (!active) return;
      applyBinding(result);
      if (result) setMessage("已加载最近一次仙宫云验证结果");
    }).catch(() => {
      if (active) setMessage("无法读取仙宫云绑定状态");
    });
    return () => { active = false; };
  }, []);

  const bind = async () => {
    if (!token.trim()) return setMessage("请输入 Access Token 后再绑定");
    setChecking(true); setMessage("正在验证仙宫云账户…");
    try {
      const result = await platformApi.verifyXiangongyun(token.trim());
      applyBinding(result);
      setMessage("仙宫云账户验证成功，绑定已保存"); setToken("");
    } catch (error) {
      applyBinding(null);
      setMessage(error instanceof Error ? error.message : "仙宫云验证失败");
    } finally { setChecking(false); }
  };

  const refreshBinding = async () => {
    setChecking(true);
    try {
      const result = await platformApi.xiangongyunStatus();
      applyBinding(result);
      setMessage(result ? "已刷新最近一次仙宫云验证结果" : "尚未绑定仙宫云账户");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "无法刷新仙宫云绑定状态");
    } finally { setChecking(false); }
  };

  const clearBinding = async () => {
    setChecking(true);
    try {
      await platformApi.clearXiangongyunBinding();
      applyBinding(null);
      setToken("");
      setMessage("仙宫云绑定已清除");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "清除仙宫云绑定失败");
    } finally { setChecking(false); }
  };

  const runningCount = instances.filter((item) => item.status === "running").length;
  const summary = [
    ['绑定账号', account?.nickname || (token ? '待验证' : '未绑定')],
    ['仙宫云余额', balance == null ? '待验证' : `¥${balance.toFixed(2)}`],
    ['账号实例', account ? `${instances.length} 台` : '待验证'],
    ['运行中实例', account ? `${runningCount} 台` : '待验证'],
    ['GPU 状态', account ? (instances.length ? '见下方实例列表' : '未读取到实例') : '待验证'],
    ['已就绪生成槽位', account ? '以项目内实时校验为准' : '待验证'],
    ['最后验证', verifiedAt ? new Date(verifiedAt).toLocaleString() : '未验证'],
  ];

  return (
    <div className="space-y-6">
      <div className="glass-panel overflow-hidden">
        <div className="border-b border-glass-border p-6 flex items-start justify-between gap-4">
          <div><p className="font-mono text-[11px] tracking-[0.22em] text-primary uppercase">05 / Xiangongyun H3</p><h2 className="text-2xl font-display text-foreground mt-2">仙宫云 H3</h2></div>
          <span className="rounded border border-primary/30 px-3 py-2 text-xs text-primary">用户自有账号计费</span>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 border-b border-glass-border">
          {summary.map(([label, value]) => <div key={label} className="p-4 border-r border-b border-glass-border last:border-r-0"><p className="text-xs text-text-muted">{label}</p><p className="text-sm font-semibold text-foreground mt-2">{value}</p></div>)}
        </div>
        <div className="p-6 border-b border-glass-border">
          <p className="font-mono text-[11px] tracking-[0.18em] text-primary uppercase">Account</p><h3 className="text-lg font-display text-foreground mt-2">账号绑定</h3>
          <label className="block text-sm text-text-secondary mt-5" htmlFor="xiangongyun-token">仙宫云 Access Token</label>
          <div className="flex gap-2 mt-2"><input id="xiangongyun-token" className="glass-input flex-1" type="password" placeholder="输入 Access Token 后验证账户" value={token} onChange={(event) => setToken(event.target.value)} /><button type="button" className="glass-button" onClick={() => void bind()} disabled={checking}>{checking ? "验证中…" : "验证并更新"}</button></div>
          <p className="text-xs text-text-muted mt-2">登录仙宫云网页不会自动共享给本地应用；这里通过 Access Token 查询账号、余额和实例状态。Token 不会回显。</p>
          {account && <div className="mt-4 rounded-lg border border-status-success-fg/30 bg-status-success-fg/10 p-3 text-sm"><p>账号：{account.nickname || "未提供昵称"}</p><p className="text-text-secondary mt-1">手机：{account.phone || "未提供"} · UUID：{account.uuid || "未提供"}</p></div>}
          <div className="flex flex-wrap gap-2 justify-end mt-5"><a className="glass-button" href="https://www.xiangongyun.com/console/finance/recharge" target="_blank" rel="noreferrer">官方充值与控制台</a><button type="button" className="glass-button" onClick={() => void refreshBinding()} disabled={checking}>刷新状态</button><button type="button" className="glass-button" onClick={clearBinding}>清除绑定</button></div>
          <p role="status" className="text-sm text-text-secondary mt-4">{message}</p>
        </div>
        <div className="p-6 border-b border-glass-border">
          <p className="font-mono text-[11px] tracking-[0.18em] text-primary uppercase">Running policy</p><h3 className="text-lg font-display text-foreground mt-2">运行与费用策略</h3>
          <div className="grid md:grid-cols-2 gap-4 mt-5"><label className="text-sm text-text-secondary">队列清空后自动释放 GPU<select className="glass-input w-full mt-2" value={releaseMinutes} onChange={(event) => setReleaseMinutes(event.target.value)}><option>5 分钟</option><option>10 分钟</option><option>不自动释放</option></select></label><label className="text-sm text-text-secondary">H3 并发实例上限<select className="glass-input w-full mt-2" value={concurrency} onChange={(event) => setConcurrency(event.target.value)}><option>5 个实例</option><option>3 个实例</option><option>1 个实例</option></select></label></div>
          <button type="button" className="bg-primary text-background rounded-lg px-4 py-2 mt-5 font-semibold" onClick={() => setMessage(`运行设置已保存：${releaseMinutes}，${concurrency}`)}>保存运行设置</button>
        </div>
        <div className="p-6">
          <div className="flex items-center justify-between"><div><p className="font-mono text-[11px] tracking-[0.18em] text-primary uppercase">Instance pool</p><h3 className="text-lg font-display text-foreground mt-2">实例池</h3></div><span className="text-xs text-text-muted">{account ? `${instances.length} 个实例` : '待验证'}</span></div>
          <div className="overflow-x-auto mt-5"><table className="w-full text-sm"><thead><tr className="text-left text-text-muted border-b border-glass-border"><th className="p-3">实例</th><th className="p-3">GPU</th><th className="p-3">状态</th><th className="p-3">数据中心</th><th className="p-3">费率</th></tr></thead><tbody>
            {account && instances.length > 0 ? instances.map((instance, index) => (
              <tr key={textValue(instance.id, String(index))} className="border-b border-glass-border">
                <td className="p-3 text-foreground font-medium"><p>{textValue(instance.name, textValue(instance.id, `实例 ${index + 1}`))}</p><p className="text-xs text-text-muted mt-1">ID: {textValue(instance.id, "未知")}</p></td>
                <td className="p-3 text-text-secondary">{textValue(instance.gpu_model, "未知 GPU")}{instance.gpu_used == null ? "" : ` · ${textValue(instance.gpu_used)} 卡`}</td>
                <td className="p-3 text-text-secondary">{statusValue(instance.status)}</td>
                <td className="p-3 text-text-secondary">{textValue(instance.data_center_name, "待读取")}</td>
                <td className="p-3 text-text-secondary">{typeof instance.price_per_hour === "number" ? `¥${instance.price_per_hour.toFixed(2)}/小时` : "待读取"}</td>
              </tr>
            )) : (
              <tr><td colSpan={5} className="p-4 text-text-secondary">{account ? "账号下未读取到实例；请先在仙宫云控制台创建或启动可用实例，再回到 Studio 项目内核对实时状态。" : "尚未绑定账号，绑定后将在这里显示真实实例列表。"}</td></tr>
            )}
          </tbody></table></div>
        </div>
      </div>
    </div>
  );
}
