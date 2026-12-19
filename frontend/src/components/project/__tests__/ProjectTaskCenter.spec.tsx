import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, type ProjectTaskCenterResponse } from "@/lib/api";
import { useProjectStore } from "@/store/projectStore";
import ProjectClient from "../ProjectClient";
import ProjectTaskCenter from "../ProjectTaskCenter";
import { renderWithIntl } from "../../series/__tests__/test-utils";
import { ack, enriched, project } from "../../modules/__tests__/frame-command-fixtures";

vi.mock("next/dynamic", () => ({ default: () => () => null }));
vi.mock("@/components/layout/PipelineSidebar", () => ({
    default: ({ headerActions }: { headerActions?: React.ReactNode }) => <div>{headerActions}</div>,
}));
vi.mock("@/components/layout/EpisodeMiniList", () => ({ default: () => null }));
vi.mock("@/components/modules/ScriptProcessor", () => ({ default: () => null }));
vi.mock("@/components/modules/Cast", () => ({ default: () => null }));
vi.mock("@/components/modules/VideoGenerator", () => ({ default: () => null }));
vi.mock("@/components/modules/VideoAssembly", () => ({ default: () => null }));
vi.mock("@/components/modules/ConsistencyVault", () => ({ default: () => null }));
vi.mock("@/components/modules/ArtDirection", () => ({ default: () => null }));
vi.mock("@/components/modules/StoryboardComposer", () => ({ default: () => null }));
vi.mock("@/components/modules/StoryboardR2V", () => ({ default: () => null }));
vi.mock("@/components/modules/EntityConfirmModal", () => ({ default: () => null }));
vi.mock("@/components/common/ModelSettingsModal", () => ({ default: () => null }));
vi.mock("@/components/project/EnvConfigDialog", () => ({ default: () => null }));
vi.mock("@/components/project/PromptConfigModal", () => ({ default: () => null }));

const response: ProjectTaskCenterResponse = {
    schema_version: 1,
    project_id: "a",
    generated_at: 1700000100,
    active_batches: [{
        batch_id: "batch-warm", project_id: "a", instance_id: "gpu-1",
        frame_ids: ["f1", "f2"], task_ids: ["t1", "t2"], auto_shutdown: true,
        client_request_id: "req-warm", status: "completed",
        current_step: "已完成，实例保温复用中（最多 10 分钟），超时自动释放",
        release_status: "warm", completed_count: 2, total_count: 2, warm_until: 1700000600,
        generation_state: "completed", generation_completed: true, release_settled: false,
        in_flight: true, listed_in_active: true,
        stage_timings: {
            queued_at: 1700000000, started_at: 1700000010, inference_at: 1700000020,
            validated_at: 1700000030, release_started_at: null, released_at: null,
        },
    }],
    h3_batches: [
        {
            batch_id: "batch-warm", project_id: "a", instance_id: "gpu-1",
            frame_ids: ["f1", "f2"], task_ids: ["t1", "t2"], auto_shutdown: true,
            client_request_id: "req-warm", status: "completed",
            current_step: "已完成，实例保温复用中（最多 10 分钟），超时自动释放",
            release_status: "warm", completed_count: 2, total_count: 2, warm_until: 1700000600,
            generation_state: "completed", generation_completed: true, release_settled: false,
            in_flight: true, listed_in_active: true,
            stage_timings: {
                queued_at: 1700000000, started_at: 1700000010, inference_at: 1700000020,
                validated_at: 1700000030, release_started_at: null, released_at: null,
            },
        },
        {
            batch_id: "batch-legacy", project_id: "a", instance_id: "gpu-2",
            frame_ids: ["f1"], task_ids: ["t3"], auto_shutdown: true,
            client_request_id: "req-legacy", status: "completed",
            current_step: "批次结束", release_status: "released", completed_count: 1, total_count: 1,
            generation_state: "completed", generation_completed: true, release_settled: true,
            in_flight: false, listed_in_active: false,
            stage_timings: {
                queued_at: null, started_at: null, inference_at: null,
                validated_at: null, release_started_at: null, released_at: null,
            },
        },
    ],
    image_requests: [
        {
            id: "image-1", client_request_id: "img-settled",
            entrypoint: "studio.asset.reference_sheet.v1", asset_type: "character",
            asset_id: "ca", channel: "reference_sheet", owner_kind: "script",
            created_at: 1700000000, status: "completed", progress: 100,
            member_count: 2, completed_members: 1, reason: null,
            members: [
                { variant_id: "v1", attempt_id: "v1", status: "completed", output_ref: "assets/studio/v1.png" },
                { variant_id: "v2", attempt_id: "v2", status: "needs_confirmation", reason: "provider_image_query_pending" },
            ],
            billing_source: "platform_credits",
            billing: {
                status: "settled", provider: "mulerouter", model: "gpt-image-2", media_kind: "image",
                reserved_units: 2, settled_units: 1, settlement_delta_units: -1,
            },
        },
        {
            id: "image-2", client_request_id: "img-reserved",
            entrypoint: "studio.storyboard.image.v1", asset_type: "storyboard_frame",
            asset_id: "f1", channel: "image", owner_kind: "script",
            created_at: 1700000050, status: "processing", progress: 0,
            member_count: 1, completed_members: 0, reason: null,
            members: [{ variant_id: "v3", attempt_id: "v3", status: "processing" }],
            billing_source: "platform_credits",
            billing: {
                status: "reserved", provider: "mulerouter", model: "gpt-image-2", media_kind: "image",
                reserved_units: 1, settled_units: null, settlement_delta_units: null,
            },
        },
    ],
};

beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
    useProjectStore.setState({
        projects: [project()], currentProject: project(), runningOps: {}, readWatermarks: {}, currentSeries: null,
    });
});

afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
});

describe("ProjectTaskCenter", () => {
    it("shows separate generation and release states, unknown timestamps and billing deltas", async () => {
        vi.spyOn(api, "getProjectTaskCenter").mockResolvedValue(response);
        renderWithIntl(<ProjectTaskCenter projectId="a" isOpen onClose={vi.fn()} />);
        const dialog = await screen.findByRole("dialog", { name: "项目任务" });
        const cards = await within(dialog).findAllByTestId("task-h3-batch");
        expect(cards).toHaveLength(2);

        expect(within(cards[0]).getByTestId("task-generation-state")).toHaveTextContent("生成：已完成");
        expect(within(cards[0]).getByTestId("task-release-state")).toHaveTextContent("释放：保温复用中");
        expect(within(cards[0]).getByTestId("task-stage-queued_at")).not.toHaveTextContent("未知");
        expect(within(cards[0]).getByTestId("task-stage-release_started_at")).toHaveTextContent("未知");
        expect(within(cards[0]).getByTestId("task-stage-released_at")).toHaveTextContent("未知");
        expect(within(cards[0]).getByText("在途")).toBeVisible();

        expect(within(cards[1]).getByTestId("task-generation-state")).toHaveTextContent("生成：已完成");
        expect(within(cards[1]).getByTestId("task-release-state")).toHaveTextContent("释放：已释放");
        for (const key of ["queued_at", "started_at", "inference_at", "validated_at", "release_started_at", "released_at"]) {
            expect(within(cards[1]).getByTestId(`task-stage-${key}`)).toHaveTextContent("未知");
        }

        const images = within(dialog).getAllByTestId("task-image-request");
        expect(images).toHaveLength(2);
        expect(within(images[0]).getByTestId("task-image-status")).toHaveTextContent("已完成");
        expect(within(images[0]).getByText("计费：已结算")).toBeVisible();
        expect(within(images[0]).getByText("预扣 2")).toBeVisible();
        expect(within(images[0]).getByText("结算 1")).toBeVisible();
        expect(within(images[0]).getByText("结算差额 -1")).toBeVisible();
        expect(within(images[0]).getByText("平台积分")).toBeVisible();
        expect(within(images[1]).getByText("结算：未知")).toBeVisible();
        expect(within(images[1]).getByText("结算差额：未知")).toBeVisible();
    });

    it("refreshes from the project view and recovers after reopening without local task state", async () => {
        const first = vi.spyOn(api, "getProjectTaskCenter").mockResolvedValueOnce(response).mockResolvedValueOnce({
            ...response,
            active_batches: [],
            h3_batches: [{
                ...response.h3_batches[0],
                release_status: "released", release_settled: true, in_flight: false,
                stage_timings: { ...response.h3_batches[0].stage_timings, released_at: 1700000200 },
            }],
        });
        const view = renderWithIntl(<ProjectTaskCenter projectId="a" isOpen onClose={vi.fn()} />);
        const dialog = await screen.findByRole("dialog", { name: "项目任务" });
        const initialCards = await within(dialog).findAllByTestId("task-h3-batch");
        expect(within(initialCards[0]).getByTestId("task-release-state")).toHaveTextContent("释放：保温复用中");
        fireEvent.click(within(dialog).getByRole("button", { name: "刷新" }));
        await waitFor(() => expect(within(dialog).getAllByTestId("task-h3-batch")).toHaveLength(1));
        expect(within(within(dialog).getByTestId("task-h3-batch")).getByTestId("task-release-state"))
            .toHaveTextContent("释放：已释放");
        expect(first).toHaveBeenCalledTimes(2);
        view.unmount();

        vi.spyOn(api, "getProjectTaskCenter").mockResolvedValue(response);
        renderWithIntl(<ProjectTaskCenter projectId="a" isOpen onClose={vi.fn()} />);
        expect(await screen.findAllByTestId("task-h3-batch")).toHaveLength(2);
    });

    it("opens the task view from the project shell", async () => {
        const read = vi.spyOn(api, "getProjectTaskCenter").mockResolvedValue(response);
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => enriched(ack([], "a", 3), 8) }));
        renderWithIntl(<ProjectClient id="a" />);
        const trigger = screen.getByRole("button", { name: "项目任务" });
        expect(read).not.toHaveBeenCalled();
        fireEvent.click(trigger);
        const dialog = await screen.findByRole("dialog", { name: "项目任务" });
        await waitFor(() => expect(read).toHaveBeenCalledExactlyOnceWith("a"));
        const batches = await within(dialog).findAllByTestId("task-h3-batch");
        expect(within(batches[0]).getByTestId("task-generation-state")).toHaveTextContent("生成：已完成");
        fireEvent.click(within(dialog).getByRole("button", { name: "关闭" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    });
});
