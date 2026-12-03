"use client";

import { useSyncExternalStore } from "react";
import { getRuntimeEnvironment, subscribeRuntimeEnvironment } from "@/lib/runtimeEnvironment";
import { isTauri } from "@/lib/transport";
import { usePlatformStore } from "@/store/platformStore";
import SettingsPage from "./SettingsPage";

export default function WorkspaceSettings({ onRequestAuth }: { onRequestAuth: () => void }) {
  const environment = useSyncExternalStore(subscribeRuntimeEnvironment, getRuntimeEnvironment, () => null);
  const user = usePlatformStore((state) => state.user);
  const standalone = environment?.platformEnabled === false;

  if (!standalone && !user) {
    return (
      <section className="mx-auto flex max-w-md flex-col items-center gap-4 px-6 py-16 text-center">
        <h1 className="text-xl font-semibold">登录后可修改创作工作区设置</h1>
        <button type="button" className="glass-button !bg-primary !text-white" onClick={onRequestAuth}>
          立即登录
        </button>
      </section>
    );
  }

  return <SettingsPage hideGlobalConfig={!standalone} showApikeysTab={standalone && isTauri()} />;
}
