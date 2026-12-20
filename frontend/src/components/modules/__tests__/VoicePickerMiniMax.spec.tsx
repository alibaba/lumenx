import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, type VoiceMeta } from "@/lib/api";
import VoicePickerModal from "../cast/VoicePickerModal";
import { renderWithIntl } from "../../series/__tests__/test-utils";

vi.mock("@/lib/api", () => ({
    API_URL: "http://test.invalid",
    api: {
        getVoices: vi.fn(),
        listCustomVoices: vi.fn(),
        previewVoice: vi.fn(),
        cloneVoice: vi.fn(),
        deleteCustomVoice: vi.fn(),
    },
}));

const minimaxVoice: VoiceMeta = {
    id: "male-qn-badao",
    name: "霸道青年音色",
    gender: "Male",
    model: "speech-2.8-hd",
    family: "minimax",
    supports_instruction: false,
    featured: true,
    origin: "system",
};

const libraryVoice: VoiceMeta = {
    id: "Portuguese_SentimentalLady",
    name: "Sentimental Lady",
    gender: "Female",
    model: "speech-2.8-hd",
    family: "minimax",
    supports_instruction: false,
    featured: false,
    lang_primary: "pt",
    origin: "system",
};

const cosyVoice: VoiceMeta = {
    id: "cosyvoice-v3-flash",
    name: "CosyVoice 标准音色",
    gender: "Female",
    model: "cosyvoice-v3-flash",
    family: "cosyvoice",
    supports_instruction: true,
    origin: "system",
};

class FakeAudio {
    src: string;
    onended: (() => void) | null = null;
    onerror: (() => void) | null = null;
    play = vi.fn().mockResolvedValue(undefined);
    pause = vi.fn();

    constructor(src: string) {
        this.src = src;
    }
}

function renderPicker(onApply = vi.fn().mockResolvedValue(undefined)) {
    return renderWithIntl(
        <VoicePickerModal
            isOpen
            onClose={vi.fn()}
            characterName="项羽"
            characterGender="Male"
            seriesId={null}
            onApply={onApply}
        />,
    );
}

beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(api.getVoices).mockResolvedValue([minimaxVoice, libraryVoice, cosyVoice]);
    vi.mocked(api.listCustomVoices).mockResolvedValue([]);
    vi.mocked(api.previewVoice).mockResolvedValue({
        url: "/files/cache/voice_preview/minimax.mp3",
        cached: false,
    });
    vi.stubGlobal("Audio", FakeAudio);
});

afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
});

describe("VoicePickerModal MiniMax integration", () => {
    it("lists MiniMax system voices in their own group and previews with the MiniMax voice id", async () => {
        renderPicker();

        expect(await screen.findByRole("heading", { name: /MiniMax 语音/ })).toBeInTheDocument();
        expect(screen.getByRole("heading", { name: /CosyVoice 标准/ })).toBeInTheDocument();
        expect(screen.getByRole("radio", { name: "霸道青年音色" })).toHaveAttribute("aria-checked", "false");

        fireEvent.click(within(screen.getByRole("radio", { name: "霸道青年音色" })).getByRole("button"));

        await waitFor(() => {
            expect(api.previewVoice).toHaveBeenCalledWith({
                voice_id: "male-qn-badao",
                text: expect.stringContaining("项羽"),
            });
        });
    });

    it("keeps the system group curated and exposes the full MiniMax library in its own searchable tab", async () => {
        renderPicker();

        await screen.findByRole("heading", { name: /MiniMax 语音/ });
        expect(screen.queryByRole("radio", { name: "Sentimental Lady" })).not.toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: "MiniMax 音色库" }));
        expect(screen.getByText("共 2 个 MiniMax 音色，当前显示 2 个")).toBeInTheDocument();
        expect(screen.getByRole("radio", { name: "Sentimental Lady" })).toBeInTheDocument();

        const search = screen.getByPlaceholderText("搜索音色名称、ID 或性别…");
        fireEvent.change(search, { target: { value: "Portuguese" } });
        expect(screen.getByRole("radio", { name: "Sentimental Lady" })).toBeInTheDocument();
        expect(screen.queryByRole("radio", { name: "霸道青年音色" })).not.toBeInTheDocument();

        fireEvent.change(search, { target: { value: "" } });
        fireEvent.change(screen.getByLabelText("按语言筛选"), { target: { value: "pt" } });
        expect(screen.getByRole("radio", { name: "Sentimental Lady" })).toBeInTheDocument();
        expect(screen.queryByRole("radio", { name: "霸道青年音色" })).not.toBeInTheDocument();

        fireEvent.click(within(screen.getByRole("radio", { name: "Sentimental Lady" })).getByRole("button"));
        await waitFor(() => {
            expect(api.previewVoice).toHaveBeenCalledWith({
                voice_id: "Portuguese_SentimentalLady",
                text: expect.stringContaining("项羽"),
            });
        });
    });

    it("keeps the voice catalog visible after a preview failure and clears the error on retry", async () => {
        vi.mocked(api.previewVoice)
            .mockRejectedValueOnce(new Error("MiniMax 账户余额不足或已欠费"))
            .mockResolvedValueOnce({ url: "/files/cache/voice_preview/minimax.mp3", cached: false });
        renderPicker();

        await screen.findByRole("heading", { name: /MiniMax 语音/ });
        fireEvent.click(within(screen.getByRole("radio", { name: "霸道青年音色" })).getByRole("button"));
        expect(await screen.findByRole("alert")).toHaveTextContent("MiniMax 账户余额不足或已欠费");
        expect(screen.getByRole("heading", { name: /MiniMax 语音/ })).toBeInTheDocument();

        fireEvent.click(within(screen.getByRole("radio", { name: "霸道青年音色" })).getByRole("button"));
        await waitFor(() => {
            expect(screen.queryByRole("alert")).not.toBeInTheDocument();
        });
        expect(api.previewVoice).toHaveBeenCalledTimes(2);
    });

    it("shows the backend's actionable MiniMax preview error", async () => {
        vi.mocked(api.previewVoice).mockRejectedValue(
            new Error(
                'Voice preview failed: 500 {"detail":"TTS generation failed: MiniMax 账户余额不足或已欠费，请充值或更换可用凭证后重试。"}',
            ),
        );
        renderPicker();

        await screen.findByRole("heading", { name: /MiniMax 语音/ });
        fireEvent.click(within(screen.getByRole("radio", { name: "霸道青年音色" })).getByRole("button"));

        expect(await screen.findByRole("alert")).toHaveTextContent("MiniMax 账户余额不足或已欠费");
    });
});
