import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { appAccessFetch } from "@/lib/appAccess";

vi.mock("@/lib/appAccess", () => ({
    appAccessFetch: vi.fn(),
}));

afterEach(() => {
    vi.resetAllMocks();
});

describe("previewVoice error surface", () => {
    it("shows the actionable backend detail without the raw 500 JSON envelope", async () => {
        vi.mocked(appAccessFetch).mockResolvedValue({
            ok: false,
            status: 500,
            json: async () => ({
                detail: "TTS generation failed: DashScope 语音服务账户欠费或余额不足（Arrearage），请为平台 DashScope 账户充值后重试。",
            }),
        } as Response);

        await expect(api.previewVoice({
            voice_id: "Mia",
            text: "请选择音色",
        })).rejects.toThrow(
            "DashScope 语音服务账户欠费或余额不足（Arrearage），请为平台 DashScope 账户充值后重试。",
        );
    });
});
