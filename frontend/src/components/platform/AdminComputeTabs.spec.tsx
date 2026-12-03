import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import ComputeHub from "./ComputeHub";
import WalletSettings from "./WalletSettings";
import { platformApi } from "@/lib/platformApi";

vi.mock("./ComputeSettings", () => ({ default: () => <div>个人算力偏好</div> }));
vi.mock("./XiangongyunSettings", () => ({ default: () => null }));
vi.mock("@/components/settings/SettingsPage", () => ({ default: ({ embeddedCategory }: { embeddedCategory: string }) => <div>{embeddedCategory}配置表单</div> }));
vi.mock("@/lib/platformApi", () => ({ platformApi: {
  adminComputeCenter: vi.fn(), saveAdminComputeCenter: vi.fn(), adminUsers: vi.fn(), adminGrantCredits: vi.fn(),
  wallet: vi.fn(), transactions: vi.fn(), creditExchangeRate: vi.fn(), convertCredits: vi.fn(),
} }));

it("shows separate admin tabs and protects direct tab selection for creators", async () => {
  vi.mocked(platformApi.adminComputeCenter).mockResolvedValue({ endpoint: "", credits_per_yuan: 120, key_configured: false });
  const { rerender } = render(<ComputeHub initialTab="providers" isAdmin />);
  expect(screen.getByText("apikeys配置表单")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "系统全局密钥（管理员）" }));
  expect(await screen.findByLabelText("每 1 元钱包收益可兑换的算力积分")).toHaveValue(120);
  expect(screen.queryByText("apikeys配置表单")).not.toBeInTheDocument();
  rerender(<ComputeHub initialTab="providers" />);
  expect(screen.getByText("个人算力偏好")).toBeInTheDocument();
  expect(screen.queryByRole("tab", { name: "供应商凭证" })).not.toBeInTheDocument();
  expect(screen.queryByRole("tab", { name: "系统全局密钥（管理员）" })).not.toBeInTheDocument();
});

it("saves the exchange rate and grants credits to the selected user", async () => {
  vi.mocked(platformApi.adminComputeCenter).mockResolvedValue({ endpoint: "", credits_per_yuan: 120, key_configured: false });
  vi.mocked(platformApi.saveAdminComputeCenter).mockResolvedValue({ endpoint: "", credits_per_yuan: 150, key_configured: false });
  vi.mocked(platformApi.adminUsers).mockResolvedValue({
    items: [{ id: "creator", username: "导演", role: "creator", is_active: true, created_at: "", updated_at: "" }],
    total: 1, limit: 50, offset: 0,
  });
  vi.mocked(platformApi.adminGrantCredits).mockResolvedValue({ amount_credits: 25 });
  render(<ComputeHub initialTab="platform-config" isAdmin />);
  fireEvent.change(await screen.findByLabelText("每 1 元钱包收益可兑换的算力积分"), { target: { value: "150" } });
  fireEvent.click(screen.getByRole("button", { name: "保存算力中心配置" }));
  expect(await screen.findByText("配置已保存。")).toBeInTheDocument();
  expect(platformApi.saveAdminComputeCenter).toHaveBeenCalledWith({ endpoint: "", credits_per_yuan: 150 });

  fireEvent.change(screen.getByLabelText("搜索用户"), { target: { value: "导演" } });
  fireEvent.click(screen.getByRole("button", { name: "查找" }));
  await screen.findByRole("option", { name: "导演" });
  fireEvent.change(screen.getByLabelText("发放对象"), { target: { value: "creator" } });
  fireEvent.change(screen.getByLabelText("积分数量"), { target: { value: "25" } });
  fireEvent.change(screen.getByLabelText("发放原因"), { target: { value: "创作奖励" } });
  fireEvent.click(screen.getByRole("button", { name: "发放积分" }));
  expect(await screen.findByText("已发放 25 积分。")).toBeInTheDocument();
  expect(platformApi.adminGrantCredits).toHaveBeenCalledWith({
    user_id: "creator", amount_credits: 25, reason: "创作奖励", idempotency_key: expect.any(String),
  });
});

it("submits the rate shown in the wallet and asks for confirmation again after a rate change", async () => {
  vi.mocked(platformApi.wallet).mockResolvedValue({ user_id: "creator", simulated_balance_cents: 10000 });
  vi.mocked(platformApi.transactions).mockResolvedValue([]);
  vi.mocked(platformApi.creditExchangeRate).mockResolvedValueOnce({ credits_per_yuan: 125 }).mockResolvedValueOnce({ credits_per_yuan: 130 });
  vi.mocked(platformApi.convertCredits).mockRejectedValueOnce(new Error("兑换比例已更新"));
  render(<WalletSettings />);
  fireEvent.click(screen.getByRole("button", { name: "收益兑换算力" }));
  await screen.findByText(/每 1 元商单收益可兑换 125/);
  fireEvent.click(screen.getByRole("button", { name: "确认兑换到账" }));
  expect(platformApi.convertCredits).toHaveBeenCalledWith(10000, 125);
  expect(await screen.findByText(/每 1 元商单收益可兑换 130/)).toBeInTheDocument();
  expect(platformApi.convertCredits).toHaveBeenCalledTimes(1);
});
