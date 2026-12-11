"use client";

import { useEffect, useState } from "react";
import { Cpu, KeyRound, ShieldCheck } from "lucide-react";
import ComputeSettings from "@/components/platform/ComputeSettings";
import XiangongyunSettings from "@/components/platform/XiangongyunSettings";
import SettingsPage from "@/components/settings/SettingsPage";
import AdminComputeCenter from "@/components/platform/AdminComputeCenter";

export type ComputeSubTab = "byok" | "providers" | "platform-config" | "xiangongyun";

interface ComputeHubProps {
  initialTab?: ComputeSubTab;
  isAdmin?: boolean;
}

export default function ComputeHub({ initialTab = "byok", isAdmin = false }: ComputeHubProps) {
  const [activeTab, setActiveTab] = useState<ComputeSubTab>(initialTab);

  useEffect(() => setActiveTab(initialTab), [initialTab]);

  const tabs: Array<{ id: ComputeSubTab; label: string; desc: string; icon: typeof KeyRound }> = [
    {
      id: "byok",
      label: "供应商凭证（我的）",
      desc: "个人自备模型 API-Key，仅本人可见可用",
      icon: KeyRound,
    },
    ...(isAdmin
      ? ([
          {
            id: "providers" as ComputeSubTab,
            label: "供应商凭证（平台）",
            desc: "全站共享兜底密钥，管理员维护，所有用户共用",
            icon: ShieldCheck,
          },
          {
            id: "platform-config" as ComputeSubTab,
            label: "系统全局密钥（管理员）",
            desc: "算力中心端点、积分换算与管理员发放",
            icon: ShieldCheck,
          },
        ] as Array<{ id: ComputeSubTab; label: string; desc: string; icon: typeof KeyRound }>)
      : []),
    {
      id: "xiangongyun",
      label: "仙宫云 H3 GPU 算力",
      desc: "仙宫云账号绑定与实例调度策略",
      icon: Cpu,
    },
  ];

  // A non-admin must never land on an admin-only panel, even via a stale deep link.
  const visibleTab = isAdmin || activeTab === "byok" || activeTab === "xiangongyun" ? activeTab : "byok";

  return (
    <div className="space-y-6">
      {/* Sub-tab navigation */}
      <div
        role="tablist"
        aria-label="算力与凭证管理"
        className="flex flex-wrap items-center gap-2 rounded-2xl border border-glass-border bg-surface/60 p-1.5 backdrop-blur-sm"
      >
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isActive = visibleTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={isActive}
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-2 rounded-xl px-3.5 py-2 text-xs font-medium transition-all ${
                isActive
                  ? "bg-primary text-white shadow-sm"
                  : "text-text-secondary hover:bg-hover-bg hover:text-foreground"
              }`}
              title={tab.desc}
            >
              <Icon size={14} className={isActive ? "text-white" : "text-primary"} />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* Active panel */}
      <div>
        {visibleTab === "byok" && <ComputeSettings />}
        {visibleTab === "providers" && <SettingsPage key="providers" embeddedCategory="apikeys" />}
        {visibleTab === "platform-config" && <AdminComputeCenter />}
        {visibleTab === "xiangongyun" && <XiangongyunSettings />}
      </div>
    </div>
  );
}
