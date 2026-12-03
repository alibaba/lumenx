import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { activateRuntimeEnvironment, clearRuntimeEnvironment } from "@/lib/runtimeEnvironment";
import { usePlatformStore } from "@/store/platformStore";
import WorkspaceSettings from "./WorkspaceSettings";

vi.mock("./SettingsPage", () => ({
  default: ({ hideGlobalConfig, showApikeysTab }: { hideGlobalConfig: boolean; showApikeysTab: boolean }) => (
    <div>
      <button>保存工作区设置</button>
      {!hideGlobalConfig && <button>共享存储</button>}
      {showApikeysTab && <button>API Key</button>}
    </div>
  ),
}));

function activate(platformEnabled?: boolean) {
  activateRuntimeEnvironment({ schema_version: 1, storage_id: "11111111-1111-4111-8111-111111111111", platform_enabled: platformEnabled });
}

afterEach(() => {
  window.location.hash = "";
  clearRuntimeEnvironment();
  usePlatformStore.setState({ user: null });
  Reflect.deleteProperty(window, "__TAURI__");
});

describe("workspace settings access", () => {
  it("requires login even via a settings deep link and closes settings on sign-out", () => {
    activate(true);
    window.location.hash = "#/settings?tab=storage";
    const requestAuth = vi.fn();
    render(<WorkspaceSettings onRequestAuth={requestAuth} />);

    expect(screen.queryByRole("button", { name: "保存工作区设置" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "立即登录" }));
    expect(requestAuth).toHaveBeenCalledOnce();

    act(() => usePlatformStore.setState({ user: { id: "creator", username: "creator", role: "user" } }));
    expect(screen.getByRole("button", { name: "保存工作区设置" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "共享存储" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "API Key" })).not.toBeInTheDocument();

    act(() => usePlatformStore.setState({ user: null }));
    expect(screen.getByRole("button", { name: "立即登录" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "保存工作区设置" })).not.toBeInTheDocument();
  });

  it("keeps settings available on a standalone desktop without a platform account", () => {
    activate(false);
    Object.defineProperty(window, "__TAURI__", { value: {}, configurable: true });
    render(<WorkspaceSettings onRequestAuth={vi.fn()} />);

    expect(screen.getByRole("button", { name: "共享存储" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "API Key" })).toBeInTheDocument();
  });

  it("requires login when the connected server does not declare a deployment mode", () => {
    activate();
    render(<WorkspaceSettings onRequestAuth={vi.fn()} />);
    expect(screen.getByRole("button", { name: "立即登录" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "共享存储" })).not.toBeInTheDocument();
  });
});
