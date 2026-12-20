import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, type ProjectContinuityEvidence, type ProjectContinuityReview } from "@/lib/api";
import ShotContinuityPanel from "../storyboard-r2v/ShotContinuityPanel";
import { renderWithIntl } from "../../series/__tests__/test-utils";

function baseReview(overrides: Partial<ProjectContinuityReview> = {}): ProjectContinuityReview {
    const review: ProjectContinuityReview = {
        schema_version: 1,
        project_id: "p",
        revision: 7,
        generated_at: 1700000000,
        frames: [
            {
                frame_id: "f1", index: 0, scene_id: "s1", scene_name: "Street",
                action_description: "Hero raises the lamp", shot_size: "中景",
                character_ids: ["c1"], prop_ids: ["p1"], selected_video_id: "t1",
                assets: [
                    { kind: "scene", asset_id: "s1", name: "Street", available: true },
                    { kind: "character", asset_id: "c1", name: "Hero", available: true },
                    { kind: "prop", asset_id: "p1", name: "Lamp", available: true },
                ],
            },
            {
                frame_id: "f2", index: 1, scene_id: "s1", scene_name: "Street",
                action_description: "Hero steps forward", shot_size: "近景",
                character_ids: ["c1"], prop_ids: [], selected_video_id: "t2",
                assets: [
                    { kind: "scene", asset_id: "s1", name: "Street", available: true },
                    { kind: "character", asset_id: "c1", name: "Hero", available: true },
                ],
            },
            {
                frame_id: "f3", index: 2, scene_id: "s2", scene_name: "Hall",
                action_description: "Hall wide shot", shot_size: "全景",
                character_ids: [], prop_ids: [], selected_video_id: null,
                assets: [{ kind: "scene", asset_id: "s2", name: "Hall", available: true }],
            },
        ],
        adjacent: [
            {
                from_frame_id: "f1", to_frame_id: "f2", from_index: 0, to_index: 1,
                same_scene: true, scene_id: "s1", from_scene_id: "s1", to_scene_id: "s1",
                link_id: "link-1", link_status: "active",
                ending_action_default: "Hero raises the lamp",
                opening_action_default: "Hero steps forward",
                shared_assets: [
                    { kind: "scene", asset_id: "s1", name: "Street" },
                    { kind: "character", asset_id: "c1", name: "Hero" },
                ],
            },
            {
                from_frame_id: "f2", to_frame_id: "f3", from_index: 1, to_index: 2,
                same_scene: false, scene_id: "", from_scene_id: "s1", to_scene_id: "s2",
                link_id: null, link_status: null,
                ending_action_default: "Hero steps forward",
                opening_action_default: "Hall wide shot",
                shared_assets: [],
            },
        ],
        links: [
            {
                id: "link-1", from_frame_id: "f1", to_frame_id: "f2",
                from_frame_index: 0, to_frame_index: 1, scene_id: "s1", current_scene_id: "s1",
                from_scene_id: "s1", to_scene_id: "s1", same_scene: true, scene_changed: false,
                adjacent: true, ending_action: "Hero raises the lamp", opening_action: "Hero raises the lamp",
                shared_features: ["warm lamp"], inherit_ending_action: true, inheritance_active: true,
                bindings: [
                    { kind: "character", asset_id: "c1", name: "Hero", version: "c-v1", current_version: "c-v1", status: "ok" },
                    { kind: "scene", asset_id: "s1", name: "Street", version: "s-v1", current_version: "s-v1", status: "ok" },
                ],
                issues: [], status: "active", created_at: 1, updated_at: 2,
            },
        ],
        summary: {
            frames: 3, adjacent_pairs: 2, links: 1, linked_adjacent_pairs: 1,
            stale_links: 0, links_needing_review: 0,
            media_checked: 2, media_ok: 1, media_mismatch: 1, media_unavailable: 0, issue_count: 1,
        },
        media_checks: [
            {
                frame_id: "f1", selected_video_id: "t1", task_id: "t1", status: "ok",
                expected: { duration: 5, width: 1344, height: 768 },
                actual: { width: 1344, height: 768, duration: 5, stream_duration: 5, fps: 2 },
                issues: [],
            },
            {
                frame_id: "f2", selected_video_id: "t2", task_id: "t2", status: "mismatch",
                expected: { duration: 5, width: null, height: null },
                actual: { width: 1280, height: 720, duration: 4, stream_duration: 4, fps: 24 },
                issues: [{
                    code: "media_duration_mismatch", severity: "error", message: "mismatch",
                    expected_duration: 5, actual_duration: 4, frame_id: "f2", task_id: "t2",
                }],
            },
            {
                frame_id: "f3", selected_video_id: null, task_id: null, status: "no_selected_video",
                expected: null, actual: null, issues: [],
            },
        ],
        issues: [{
            code: "media_duration_mismatch", severity: "error", message: "mismatch",
            expected_duration: 5, actual_duration: 4, frame_id: "f2", task_id: "t2",
        }],
        review_status: "needs_review",
        auto_retake: false,
        ...overrides,
    };
    return review;
}

function staleReview(): ProjectContinuityReview {
    const review = baseReview();
    review.links.push({
        ...review.links[0],
        id: "link-stale",
        from_frame_id: "f1",
        to_frame_id: "f3",
        from_frame_index: 0,
        to_frame_index: 2,
        adjacent: false,
        same_scene: false,
        scene_changed: false,
        inheritance_active: false,
        status: "needs_review",
        issues: [
            { code: "link_not_adjacent", severity: "warning", message: "stale" },
            { code: "inheritance_inactive", severity: "warning", message: "inactive" },
        ],
    });
    review.summary.links = 2;
    review.summary.stale_links = 1;
    review.summary.links_needing_review = 1;
    return review;
}

function baseEvidence(): ProjectContinuityEvidence {
    return {
        schema_version: 1,
        project_id: "p",
        revision: 7,
        generated_at: 1700000000,
        auto_retake: false,
        visual_review: {
            status: "not_configured",
            configured: false,
            auto_retake: false,
            paid_calls: false,
            message: "Visual review model is not configured",
        },
        evidence_checks: [
            {
                frame_id: "f1", selected_video_id: "t1", task_id: "t1",
                source_video_url: "video/f1.mp4", duration_seconds: 5,
                status: "ok",
                frames: [
                    {
                        label: "start", timestamp_seconds: 0, mime_type: "image/jpeg",
                        data_url: "data:image/jpeg;base64,AAAA", sha256: "a".repeat(64),
                    },
                    {
                        label: "middle", timestamp_seconds: 2.5, mime_type: "image/jpeg",
                        data_url: "data:image/jpeg;base64,BBBB", sha256: "b".repeat(64),
                    },
                    {
                        label: "end", timestamp_seconds: 4.5, mime_type: "image/jpeg",
                        data_url: "data:image/jpeg;base64,CCCC", sha256: "c".repeat(64),
                    },
                ],
                issues: [],
            },
            {
                frame_id: "f2", selected_video_id: "t2", task_id: "t2",
                source_video_url: "video/missing.mp4", duration_seconds: null,
                status: "unavailable",
                frames: [],
                issues: [{
                    code: "media_file_missing", severity: "error",
                    message: "Selected video file is missing from project storage",
                    frame_id: "f2", task_id: "t2",
                }],
            },
            {
                frame_id: "f3", selected_video_id: null, task_id: null,
                source_video_url: null, duration_seconds: null,
                status: "no_selected_video", frames: [], issues: [],
            },
        ],
        issues: [{
            code: "media_file_missing", severity: "error",
            message: "Selected video file is missing from project storage",
            frame_id: "f2", task_id: "t2",
        }],
        summary: {
            shots: 3,
            shots_with_selected_video: 2,
            shots_with_evidence: 1,
            evidence_frames: 3,
            unavailable: 1,
            partial: 0,
            remote: 0,
            issue_count: 1,
        },
    };
}

afterEach(() => {
    vi.restoreAllMocks();
});

describe("ShotContinuityPanel", () => {
    it("shows stale-link review warnings, adjacent actions, bindings and read-only media specs", async () => {
        vi.spyOn(api, "getProjectContinuityReview").mockResolvedValue(staleReview());
        renderWithIntl(<ShotContinuityPanel projectId="p" isOpen onClose={vi.fn()} />);

        const dialog = await screen.findByRole("dialog", { name: "镜头连续性与审片" });
        const stale = await within(dialog).findByTestId("continuity-stale-links");
        expect(stale).toHaveTextContent("1 条衔接因重排失效，需要复核");
        expect(within(stale).getByTestId("continuity-stale-link")).toHaveTextContent("重排后两镜不再相邻");

        const pairs = within(dialog).getAllByTestId("continuity-pair");
        expect(pairs).toHaveLength(2);
        expect(pairs[0]).toHaveTextContent("衔接有效");
        expect(pairs[0]).toHaveTextContent("已继承上一镜结束动作");
        expect(pairs[0]).toHaveTextContent("Hero");
        expect(pairs[1]).toHaveTextContent("换场");

        const checks = within(dialog).getAllByTestId("continuity-media-check");
        expect(checks).toHaveLength(2);
        expect(checks[0]).toHaveTextContent("规格匹配");
        expect(checks[1]).toHaveTextContent("规格不一致");
        expect(checks[1]).toHaveTextContent("预期 5s，实际 4s");
        expect(dialog).toHaveTextContent("不会自动付费重拍");
    });

    it("saves a same-scene link with the loaded revision and blocks cross-scene inheritance", async () => {
        const initial = baseReview();
        initial.adjacent[0].link_id = null;
        initial.adjacent[0].link_status = null;
        initial.links = [];
        initial.summary.links = 0;
        initial.summary.linked_adjacent_pairs = 0;
        const read = vi.spyOn(api, "getProjectContinuityReview")
            .mockResolvedValueOnce(initial)
            .mockResolvedValue(baseReview());
        const save = vi.spyOn(api, "upsertContinuityLink").mockResolvedValue({ id: "p", revision: 8 });
        const committed = vi.fn();
        renderWithIntl(
            <ShotContinuityPanel projectId="p" isOpen onClose={vi.fn()} onScriptCommitted={committed} />,
        );

        const dialog = await screen.findByRole("dialog", { name: "镜头连续性与审片" });
        const pairs = await within(dialog).findAllByTestId("continuity-pair");
        fireEvent.click(within(pairs[0]).getByRole("button", { name: "记录衔接" }));

        const ending = within(pairs[0]).getByRole("textbox", { name: "结束动作" });
        fireEvent.change(ending, { target: { value: "Hero lifts the lamp high" } });
        fireEvent.click(within(pairs[0]).getByRole("checkbox"));
        const opening = within(pairs[0]).getByRole("textbox", { name: "下一镜开场" });
        expect(opening).toBeDisabled();
        expect(opening).toHaveValue("Hero lifts the lamp high");
        fireEvent.change(within(pairs[0]).getByRole("textbox", { name: "共同特征" }), {
            target: { value: "warm lamp， green cloak, warm lamp" },
        });
        fireEvent.click(within(pairs[0]).getByRole("button", { name: "保存衔接" }));

        await waitFor(() => expect(save).toHaveBeenCalledWith("p", {
            expected_revision: 7,
            from_frame_id: "f1",
            to_frame_id: "f2",
            ending_action: "Hero lifts the lamp high",
            opening_action: "Hero lifts the lamp high",
            shared_features: ["warm lamp", "green cloak"],
            inherit_ending_action: true,
        }));
        expect(committed).toHaveBeenCalledWith({ id: "p", revision: 8 });
        expect(read).toHaveBeenCalledTimes(2);

        const refreshed = await within(dialog).findAllByTestId("continuity-pair");
        fireEvent.click(within(refreshed[1]).getByRole("button", { name: "记录衔接" }));
        expect(within(refreshed[1]).getByRole("checkbox")).toBeDisabled();
        expect(within(refreshed[1]).getByText("当前为换场，不能继承结束动作。")).toBeVisible();
    });

    it("releases a stale link and surfaces revision conflicts without retrying writes", async () => {
        const remove = vi.spyOn(api, "removeContinuityLink").mockResolvedValue({ id: "p", revision: 8 });
        vi.spyOn(api, "getProjectContinuityReview").mockResolvedValue(staleReview());
        const committed = vi.fn();
        const view = renderWithIntl(
            <ShotContinuityPanel projectId="p" isOpen onClose={vi.fn()} onScriptCommitted={committed} />,
        );

        const dialog = await screen.findByRole("dialog", { name: "镜头连续性与审片" });
        const stale = await within(dialog).findByTestId("continuity-stale-link");
        fireEvent.click(within(stale).getByRole("button", { name: "解除衔接" }));
        await waitFor(() => expect(remove).toHaveBeenCalledWith("p", "f1", "f3", 7));
        expect(committed).toHaveBeenCalled();
        view.unmount();

        remove.mockRejectedValueOnce({ response: { status: 409 } });
        renderWithIntl(<ShotContinuityPanel projectId="p" isOpen onClose={vi.fn()} onScriptCommitted={committed} />);
        const retryDialog = await screen.findByRole("dialog", { name: "镜头连续性与审片" });
        const retryStale = await within(retryDialog).findByTestId("continuity-stale-link");
        fireEvent.click(within(retryStale).getByRole("button", { name: "解除衔接" }));
        expect(await within(retryDialog).findByRole("alert")).toHaveTextContent("项目已更新，请刷新后重试。");
    });

    it("loads read-only evidence frames with source timestamps and unavailable visual model", async () => {
        vi.spyOn(api, "getProjectContinuityReview").mockResolvedValue(baseReview());
        const loadEvidence = vi.spyOn(api, "getProjectContinuityEvidence").mockResolvedValue(baseEvidence());
        renderWithIntl(<ShotContinuityPanel projectId="p" isOpen onClose={vi.fn()} />);

        const dialog = await screen.findByRole("dialog", { name: "镜头连续性与审片" });
        const section = await within(dialog).findByTestId("continuity-evidence-section");
        expect(section).toHaveTextContent("从当前选用视频的首、中、末时间点抽取少量证据帧");
        fireEvent.click(within(section).getByTestId("continuity-evidence-load"));

        await waitFor(() => expect(loadEvidence).toHaveBeenCalledWith("p"));
        const model = await within(section).findByTestId("continuity-evidence-model");
        expect(model).toHaveTextContent("视觉模型未接入");
        expect(model).toHaveTextContent("不会自动付费重拍或触发生成任务");

        const checks = within(section).getAllByTestId("continuity-evidence-check");
        expect(checks).toHaveLength(2);
        expect(checks[0]).toHaveTextContent("证据帧可用");
        expect(checks[0]).toHaveTextContent("来源视频：t1 · video/f1.mp4");
        expect(checks[0]).toHaveTextContent("首帧 · 0.00s");
        expect(checks[0]).toHaveTextContent("中段 · 2.50s");
        expect(checks[0]).toHaveTextContent("末帧 · 4.50s");
        const frames = within(checks[0]).getAllByTestId("continuity-evidence-frame");
        expect(frames).toHaveLength(3);
        expect(frames[0].querySelector("img")).toHaveAttribute("src", "data:image/jpeg;base64,AAAA");
        expect(frames[0].querySelector("img")).toHaveAttribute("alt", "首帧证据帧 0s");
        expect(checks[1]).toHaveTextContent("无法抽取");
        expect(checks[1]).toHaveTextContent("已选视频文件不在项目存储中");
    });
});
