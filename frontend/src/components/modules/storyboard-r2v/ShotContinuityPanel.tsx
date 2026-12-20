"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { AlertTriangle, CheckCircle2, Eye, Link2, Loader2, RefreshCw, X } from "lucide-react";
import {
    api,
    type ContinuityAdjacentPair,
    type ContinuityEvidenceCheck,
    type ContinuityIssue,
    type ContinuityLinkView,
    type ContinuityMediaCheck,
    type ProjectContinuityEvidence,
    type ProjectContinuityReview,
} from "@/lib/api";

type PairDraft = {
    endingAction: string;
    openingAction: string;
    sharedFeatures: string;
    inheritEnding: boolean;
};

function pairKey(fromFrameId: string, toFrameId: string) {
    return `${fromFrameId}->${toFrameId}`;
}

function parseFeatures(value: string): string[] {
    return Array.from(new Set(
        value.split(/[,，\n]/).map(item => item.trim()).filter(Boolean),
    ));
}

function buildDraft(pair: ContinuityAdjacentPair, link?: ContinuityLinkView): PairDraft {
    return {
        endingAction: link?.ending_action ?? pair.ending_action_default ?? "",
        openingAction: link?.opening_action ?? pair.opening_action_default ?? "",
        sharedFeatures: (link?.shared_features ?? []).join(", "),
        inheritEnding: Boolean(link?.inherit_ending_action && pair.same_scene),
    };
}

function statusTone(status: ContinuityMediaCheck["status"]) {
    if (status === "ok") return "border-emerald-500/35 bg-emerald-500/10 text-emerald-300";
    if (status === "mismatch" || status === "unavailable") return "border-red-500/35 bg-red-500/10 text-red-300";
    if (status === "remote") return "border-amber-500/35 bg-amber-500/10 text-amber-200";
    return "border-glass-border bg-glass text-text-secondary";
}

function evidenceTone(status: ContinuityEvidenceCheck["status"]) {
    if (status === "ok") return "border-emerald-500/35 bg-emerald-500/10 text-emerald-300";
    if (status === "partial") return "border-amber-500/35 bg-amber-500/10 text-amber-200";
    if (status === "unavailable") return "border-red-500/35 bg-red-500/10 text-red-300";
    if (status === "remote") return "border-amber-500/35 bg-amber-500/10 text-amber-200";
    return "border-glass-border bg-glass text-text-secondary";
}

export default function ShotContinuityPanel({
    projectId,
    isOpen,
    onClose,
    onScriptCommitted,
}: {
    projectId: string;
    isOpen: boolean;
    onClose: () => void;
    onScriptCommitted?: (script: unknown) => void;
}) {
    const t = useTranslations("storyboardR2V");
    const [data, setData] = useState<ProjectContinuityReview | null>(null);
    const [loading, setLoading] = useState(false);
    const [refreshing, setRefreshing] = useState(false);
    const [loadFailed, setLoadFailed] = useState(false);
    const [actionBusy, setActionBusy] = useState<string | null>(null);
    const [actionError, setActionError] = useState<string | null>(null);
    const [editingKey, setEditingKey] = useState<string | null>(null);
    const [drafts, setDrafts] = useState<Record<string, PairDraft>>({});
    const [evidence, setEvidence] = useState<ProjectContinuityEvidence | null>(null);
    const [evidenceLoading, setEvidenceLoading] = useState(false);
    const [evidenceFailed, setEvidenceFailed] = useState(false);
    const requestSeq = useRef(0);

    const initializeDrafts = useCallback((next: ProjectContinuityReview) => {
        const links = new Map(next.links.map(link => [link.id, link]));
        const nextDrafts: Record<string, PairDraft> = {};
        for (const pair of next.adjacent) {
            const link = pair.link_id ? links.get(pair.link_id) : undefined;
            nextDrafts[pairKey(pair.from_frame_id, pair.to_frame_id)] = buildDraft(pair, link);
        }
        setDrafts(nextDrafts);
    }, []);

    const load = useCallback(async (initial = false) => {
        if (!projectId) return;
        const seq = ++requestSeq.current;
        if (initial) setLoading(true);
        setRefreshing(true);
        setLoadFailed(false);
        try {
            const next = await api.getProjectContinuityReview(projectId);
            if (seq !== requestSeq.current) return;
            setData(next);
            initializeDrafts(next);
        } catch {
            if (seq !== requestSeq.current) return;
            setLoadFailed(true);
        } finally {
            if (seq === requestSeq.current) {
                setRefreshing(false);
                setLoading(false);
            }
        }
    }, [projectId, initializeDrafts]);

    useEffect(() => {
        if (!isOpen || !projectId) return;
        setData(null);
        setActionError(null);
        setEditingKey(null);
        setLoadFailed(false);
        setEvidence(null);
        setEvidenceFailed(false);
        void load(true);
        return () => {
            requestSeq.current += 1;
        };
    }, [isOpen, projectId, load]);

    const loadEvidence = useCallback(async () => {
        if (!projectId) return;
        setEvidenceLoading(true);
        setEvidenceFailed(false);
        try {
            const next = await api.getProjectContinuityEvidence(projectId);
            setEvidence(next);
        } catch {
            setEvidenceFailed(true);
        } finally {
            setEvidenceLoading(false);
        }
    }, [projectId]);

    useEffect(() => {
        if (!isOpen) return;
        const onKeyDown = (event: KeyboardEvent) => {
            if (event.key === "Escape") onClose();
        };
        window.addEventListener("keydown", onKeyDown);
        return () => window.removeEventListener("keydown", onKeyDown);
    }, [isOpen, onClose]);

    const framesById = useMemo(
        () => new Map((data?.frames ?? []).map(frame => [frame.frame_id, frame])),
        [data],
    );
    const linksById = useMemo(
        () => new Map((data?.links ?? []).map(link => [link.id, link])),
        [data],
    );

    const issueText = useCallback((issue: ContinuityIssue) => {
        switch (issue.code) {
            case "link_not_adjacent":
                return t("continuityIssueLinkNotAdjacent");
            case "scene_changed":
                return t("continuityIssueSceneChanged");
            case "bound_asset_missing":
                return t("continuityIssueBoundAssetMissing");
            case "bound_asset_changed":
                return t("continuityIssueBoundAssetChanged");
            case "bound_asset_set_changed":
                return t("continuityIssueBoundAssetSetChanged");
            case "inheritance_inactive":
                return t("continuityIssueInheritanceInactive");
            case "selected_video_unavailable":
                return t("continuityIssueSelectedVideoUnavailable");
            case "media_remote_unchecked":
                return t("continuityIssueMediaRemoteUnchecked");
            case "media_file_missing":
                return t("continuityIssueMediaFileMissing");
            case "media_probe_failed":
                return t("continuityIssueMediaProbeFailed");
            case "media_file_unavailable":
                return t("continuityIssueMediaFileUnavailable");
            case "media_duration_mismatch":
                return t("continuityIssueMediaDurationMismatch", {
                    expected: issue.expected_duration ?? "?",
                    actual: issue.actual_duration ?? "?",
                });
            case "media_dimension_mismatch":
                return t("continuityIssueMediaDimensionMismatch", {
                    expected: `${issue.expected_width ?? "?"}×${issue.expected_height ?? "?"}`,
                    actual: `${issue.actual_width ?? "?"}×${issue.actual_height ?? "?"}`,
                });
            case "evidence_frame_extract_failed":
                return t("continuityIssueEvidenceFrameExtractFailed");
            case "evidence_extractor_unavailable":
                return t("continuityIssueEvidenceExtractorUnavailable");
            default:
                return issue.message;
        }
    }, [t]);

    const frameLabel = useCallback((frameId: string) => {
        const frame = framesById.get(frameId);
        if (!frame) return frameId;
        const action = frame.action_description.trim() || frame.frame_id;
        return `#${frame.index + 1} ${action.length > 24 ? `${action.slice(0, 24)}…` : action}`;
    }, [framesById]);

    const evidenceLabel = useCallback((label: string) => {
        if (label === "start") return t("continuityEvidenceLabelStart");
        if (label === "middle") return t("continuityEvidenceLabelMiddle");
        if (label === "end") return t("continuityEvidenceLabelEnd");
        return label;
    }, [t]);

    const actionErrorMessage = useCallback((error: unknown) => {
        const candidate = error as { response?: { status?: number; data?: { code?: unknown; detail?: unknown } } };
        if (candidate?.response?.status === 409) return t("continuityRevisionConflict");
        if (candidate?.response?.data?.code === "continuity_not_adjacent") {
            return t("continuityIssueLinkNotAdjacent");
        }
        if (candidate?.response?.data?.code === "continuity_scene_changed") {
            return t("continuityCrossSceneInheritError");
        }
        const detail = candidate?.response?.data?.detail;
        if (typeof detail === "string" && detail.trim()) return detail;
        return t("continuityActionFailed");
    }, [t]);

    const savePair = useCallback(async (pair: ContinuityAdjacentPair, draft: PairDraft) => {
        if (!data || actionBusy) return;
        const key = pairKey(pair.from_frame_id, pair.to_frame_id);
        const inherit = draft.inheritEnding && pair.same_scene;
        setActionBusy(key);
        setActionError(null);
        try {
            const updated = await api.upsertContinuityLink(projectId, {
                expected_revision: data.revision,
                from_frame_id: pair.from_frame_id,
                to_frame_id: pair.to_frame_id,
                ending_action: draft.endingAction,
                opening_action: inherit ? draft.endingAction : draft.openingAction,
                shared_features: parseFeatures(draft.sharedFeatures),
                inherit_ending_action: inherit,
            });
            onScriptCommitted?.(updated);
            setEditingKey(null);
            await load();
        } catch (error) {
            setActionError(actionErrorMessage(error));
        } finally {
            setActionBusy(null);
        }
    }, [actionBusy, actionErrorMessage, data, load, onScriptCommitted, projectId]);

    const removeLink = useCallback(async (fromFrameId: string, toFrameId: string) => {
        if (!data || actionBusy) return;
        const key = `remove:${pairKey(fromFrameId, toFrameId)}`;
        setActionBusy(key);
        setActionError(null);
        try {
            const updated = await api.removeContinuityLink(
                projectId, fromFrameId, toFrameId, data.revision,
            );
            onScriptCommitted?.(updated);
            if (editingKey === pairKey(fromFrameId, toFrameId)) setEditingKey(null);
            await load();
        } catch (error) {
            setActionError(actionErrorMessage(error));
        } finally {
            setActionBusy(null);
        }
    }, [actionBusy, actionErrorMessage, data, editingKey, load, onScriptCommitted, projectId]);

    if (!isOpen) return null;

    const staleLinks = (data?.links ?? []).filter(link => !link.adjacent);
    const summary = data?.summary;

    return (
        <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4 backdrop-blur-sm"
            onMouseDown={(event) => {
                if (event.target === event.currentTarget) onClose();
            }}
        >
            <div
                role="dialog"
                aria-modal="true"
                aria-label={t("continuityTitle")}
                className="flex max-h-[88vh] w-full max-w-3xl flex-col overflow-hidden rounded-xl border border-glass-border bg-surface shadow-2xl"
            >
                <div className="flex shrink-0 items-center gap-3 border-b border-glass-border bg-surface px-5 py-4">
                    <div
                        className="grid h-8 w-8 shrink-0 place-items-center rounded-full text-primary"
                        style={{
                            background: "rgba(100, 108, 255, 0.06)",
                            border: "1px solid rgba(100, 108, 255, 0.32)",
                        }}
                    >
                        <Link2 size={16} aria-hidden="true" />
                    </div>
                    <div className="min-w-0 flex-1">
                        <h2 className="truncate text-sm font-medium text-foreground">{t("continuityTitle")}</h2>
                        <p className="truncate text-xs text-text-muted">
                            {data
                                ? t("continuitySubtitle", {
                                    pairs: summary?.adjacent_pairs ?? 0,
                                    links: summary?.links ?? 0,
                                    media: summary?.media_checked ?? 0,
                                })
                                : t("continuityLoading")}
                        </p>
                    </div>
                    <button
                        type="button"
                        onClick={() => { void load(); }}
                        disabled={refreshing || loading}
                        className="inline-flex items-center gap-1.5 rounded-md border border-glass-border bg-glass px-2.5 py-1.5 text-xs text-text-secondary transition-colors hover:bg-hover-bg hover:text-foreground disabled:opacity-60"
                        aria-label={t("continuityRefresh")}
                        title={t("continuityRefresh")}
                    >
                        <RefreshCw size={13} aria-hidden="true" className={refreshing ? "animate-spin" : ""} />
                        {t("continuityRefresh")}
                    </button>
                    <button
                        type="button"
                        onClick={onClose}
                        className="grid h-7 w-7 place-items-center rounded-md text-text-muted transition-colors hover:bg-hover-bg hover:text-foreground"
                        aria-label={t("continuityClose")}
                        title={t("continuityClose")}
                    >
                        <X size={15} aria-hidden="true" />
                    </button>
                </div>

                <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
                    {loading && !data ? (
                        <div className="flex items-center justify-center gap-2 py-12 text-sm text-text-secondary">
                            <Loader2 size={16} className="animate-spin" aria-hidden="true" />
                            {t("continuityLoading")}
                        </div>
                    ) : loadFailed && !data ? (
                        <div className="rounded-lg border border-red-500/35 bg-red-500/10 px-4 py-5 text-sm text-red-200">
                            <p>{t("continuityLoadFailed")}</p>
                            <button
                                type="button"
                                onClick={() => { void load(true); }}
                                className="mt-3 rounded-md border border-glass-border bg-glass px-3 py-1.5 text-xs text-foreground hover:bg-hover-bg"
                            >
                                {t("continuityRetry")}
                            </button>
                        </div>
                    ) : data ? (
                        <div className="space-y-4">
                            {loadFailed ? (
                                <div className="rounded-md border border-amber-500/35 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
                                    {t("continuityRefreshFailed")}
                                </div>
                            ) : null}
                            {actionError ? (
                                <div role="alert" className="rounded-md border border-red-500/35 bg-red-500/10 px-3 py-2 text-xs text-red-200">
                                    {actionError}
                                </div>
                            ) : null}

                            {staleLinks.length > 0 ? (
                                <section
                                    data-testid="continuity-stale-links"
                                    className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-3"
                                >
                                    <div className="flex items-center gap-2 text-sm font-medium text-amber-200">
                                        <AlertTriangle size={15} aria-hidden="true" />
                                        {t("continuityStaleWarning", { count: staleLinks.length })}
                                    </div>
                                    <p className="mt-1 text-xs text-amber-100/80">{t("continuityStaleHint")}</p>
                                    <div className="mt-3 space-y-2">
                                        {staleLinks.map(link => (
                                            <div
                                                key={link.id}
                                                data-testid="continuity-stale-link"
                                                className="rounded-md border border-amber-500/30 bg-black/15 px-3 py-2 text-xs"
                                            >
                                                <div className="flex flex-wrap items-center gap-2">
                                                    <span className="font-medium text-foreground">
                                                        {frameLabel(link.from_frame_id)} → {frameLabel(link.to_frame_id)}
                                                    </span>
                                                    <span className="text-amber-200">{t("continuityNeedsReview")}</span>
                                                    <button
                                                        type="button"
                                                        onClick={() => { void removeLink(link.from_frame_id, link.to_frame_id); }}
                                                        disabled={actionBusy !== null}
                                                        className="ml-auto rounded-md border border-red-500/40 bg-red-500/10 px-2.5 py-1 text-red-200 hover:bg-red-500/20 disabled:opacity-50"
                                                    >
                                                        {t("continuityRemoveLink")}
                                                    </button>
                                                </div>
                                                {link.issues.map((issue, index) => (
                                                    <p key={`${issue.code}-${index}`} className="mt-1 text-amber-100/90">
                                                        · {issueText(issue)}
                                                    </p>
                                                ))}
                                            </div>
                                        ))}
                                    </div>
                                </section>
                            ) : null}

                            {data.frames.length === 0 ? (
                                <p className="py-8 text-center text-sm text-text-muted">{t("continuityNoFrames")}</p>
                            ) : (
                                <section>
                                    <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-text-muted">
                                        {t("continuityAdjacentTitle")}
                                    </h3>
                                    <div className="space-y-3">
                                        {data.adjacent.map(pair => {
                                            const key = pairKey(pair.from_frame_id, pair.to_frame_id);
                                            const link = pair.link_id ? linksById.get(pair.link_id) : undefined;
                                            const draft = drafts[key] ?? buildDraft(pair, link);
                                            const editing = editingKey === key;
                                            const busy = actionBusy === key;
                                            const sceneName = framesById.get(pair.from_frame_id)?.scene_name || pair.scene_id;
                                            return (
                                                <div
                                                    key={key}
                                                    data-testid="continuity-pair"
                                                    className="rounded-lg border border-glass-border bg-glass px-4 py-3"
                                                >
                                                    <div className="flex flex-wrap items-center gap-2">
                                                        <span className="text-sm font-medium text-foreground">
                                                            {frameLabel(pair.from_frame_id)} → {frameLabel(pair.to_frame_id)}
                                                        </span>
                                                        <span className={`rounded-full border px-2 py-0.5 text-[11px] ${
                                                            pair.same_scene
                                                                ? "border-primary/30 bg-primary/10 text-primary"
                                                                : "border-amber-500/35 bg-amber-500/10 text-amber-200"
                                                        }`}>
                                                            {pair.same_scene
                                                                ? t("continuitySameScene", { scene: sceneName || pair.scene_id })
                                                                : t("continuitySceneCut")}
                                                        </span>
                                                        {link ? (
                                                            <span className={`rounded-full border px-2 py-0.5 text-[11px] ${
                                                                link.status === "active"
                                                                    ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                                                                    : "border-amber-500/35 bg-amber-500/10 text-amber-200"
                                                            }`}>
                                                                {link.status === "active" ? t("continuityLinkActive") : t("continuityNeedsReview")}
                                                            </span>
                                                        ) : null}
                                                    </div>

                                                    {editing ? (
                                                        <form
                                                            className="mt-3 space-y-2.5"
                                                            onSubmit={(event) => {
                                                                event.preventDefault();
                                                                void savePair(pair, draft);
                                                            }}
                                                        >
                                                            <label className="block text-xs text-text-secondary">
                                                                {t("continuityEndingAction")}
                                                                <textarea
                                                                    aria-label={t("continuityEndingAction")}
                                                                    value={draft.endingAction}
                                                                    onChange={event => setDrafts(prev => ({
                                                                        ...prev,
                                                                        [key]: { ...draft, endingAction: event.target.value },
                                                                    }))}
                                                                    rows={2}
                                                                    maxLength={500}
                                                                    className="mt-1 w-full rounded-md border border-glass-border bg-surface px-2.5 py-1.5 text-sm text-foreground outline-none focus:border-primary/60"
                                                                />
                                                            </label>
                                                            <label className="block text-xs text-text-secondary">
                                                                {t("continuityOpeningAction")}
                                                                <textarea
                                                                    aria-label={t("continuityOpeningAction")}
                                                                    value={draft.inheritEnding ? draft.endingAction : draft.openingAction}
                                                                    disabled={draft.inheritEnding}
                                                                    onChange={event => setDrafts(prev => ({
                                                                        ...prev,
                                                                        [key]: { ...draft, openingAction: event.target.value },
                                                                    }))}
                                                                    rows={2}
                                                                    maxLength={500}
                                                                    className="mt-1 w-full rounded-md border border-glass-border bg-surface px-2.5 py-1.5 text-sm text-foreground outline-none focus:border-primary/60 disabled:opacity-60"
                                                                />
                                                            </label>
                                                            <label className="block text-xs text-text-secondary">
                                                                {t("continuitySharedFeatures")}
                                                                <input
                                                                    aria-label={t("continuitySharedFeatures")}
                                                                    value={draft.sharedFeatures}
                                                                    onChange={event => setDrafts(prev => ({
                                                                        ...prev,
                                                                        [key]: { ...draft, sharedFeatures: event.target.value },
                                                                    }))}
                                                                    placeholder={t("continuitySharedPlaceholder")}
                                                                    className="mt-1 w-full rounded-md border border-glass-border bg-surface px-2.5 py-1.5 text-sm text-foreground outline-none focus:border-primary/60"
                                                                />
                                                            </label>
                                                            <label className="flex items-start gap-2 text-xs text-text-secondary">
                                                                <input
                                                                    type="checkbox"
                                                                    checked={draft.inheritEnding}
                                                                    disabled={!pair.same_scene}
                                                                    onChange={event => setDrafts(prev => ({
                                                                        ...prev,
                                                                        [key]: { ...draft, inheritEnding: event.target.checked },
                                                                    }))}
                                                                    className="mt-0.5"
                                                                />
                                                                <span>
                                                                    {t("continuityInherit")}
                                                                    <span className="block text-[11px] text-text-muted">
                                                                        {pair.same_scene ? t("continuityInheritHint") : t("continuityInheritCrossSceneHint")}
                                                                    </span>
                                                                </span>
                                                            </label>
                                                            {link?.issues.length ? (
                                                                <ul className="space-y-1 rounded-md border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
                                                                    {link.issues.map((issue, index) => (
                                                                        <li key={`${issue.code}-${index}`}>· {issueText(issue)}</li>
                                                                    ))}
                                                                </ul>
                                                            ) : null}
                                                            <div className="flex flex-wrap items-center gap-2 pt-1">
                                                                <button
                                                                    type="submit"
                                                                    disabled={busy}
                                                                    className="rounded-md bg-primary px-3 py-1.5 text-xs font-semibold text-on-accent disabled:opacity-50"
                                                                >
                                                                    {busy ? t("continuitySaving") : t("continuitySaveLink")}
                                                                </button>
                                                                <button
                                                                    type="button"
                                                                    onClick={() => {
                                                                        setEditingKey(null);
                                                                        setDrafts(prev => ({ ...prev, [key]: buildDraft(pair, link) }));
                                                                    }}
                                                                    disabled={busy}
                                                                    className="rounded-md border border-glass-border bg-glass px-3 py-1.5 text-xs text-text-secondary hover:bg-hover-bg disabled:opacity-50"
                                                                >
                                                                    {t("continuityCancel")}
                                                                </button>
                                                                {link ? (
                                                                    <button
                                                                        type="button"
                                                                        onClick={() => { void removeLink(pair.from_frame_id, pair.to_frame_id); }}
                                                                        disabled={actionBusy !== null}
                                                                        className="ml-auto rounded-md border border-red-500/40 bg-red-500/10 px-3 py-1.5 text-xs text-red-200 hover:bg-red-500/20 disabled:opacity-50"
                                                                    >
                                                                        {t("continuityRemoveLink")}
                                                                    </button>
                                                                ) : null}
                                                            </div>
                                                        </form>
                                                    ) : link ? (
                                                        <div className="mt-2 space-y-1.5 text-xs">
                                                            <p className="text-text-secondary">
                                                                <span className="text-text-muted">{t("continuityEndingAction")}：</span>
                                                                {link.ending_action || t("continuityEmptyValue")}
                                                            </p>
                                                            <p className="text-text-secondary">
                                                                <span className="text-text-muted">{t("continuityOpeningAction")}：</span>
                                                                {link.opening_action || t("continuityEmptyValue")}
                                                            </p>
                                                            <p className="text-text-secondary">
                                                                <span className="text-text-muted">{t("continuitySharedFeatures")}：</span>
                                                                {link.shared_features.length ? link.shared_features.join(" · ") : t("continuityEmptyValue")}
                                                            </p>
                                                            {link.inherit_ending_action ? (
                                                                <p className={link.inheritance_active ? "text-primary" : "text-amber-200"}>
                                                                    {link.inheritance_active ? t("continuityInheritActive") : t("continuityInheritInactive")}
                                                                </p>
                                                            ) : null}
                                                            {link.bindings.length ? (
                                                                <p className="text-text-muted">
                                                                    {t("continuityBindingsLabel")}：
                                                                    {link.bindings.map(binding => (
                                                                        <span key={`${binding.kind}-${binding.asset_id}`} className="ml-1 inline-flex items-center gap-1">
                                                                            {binding.name}
                                                                            {binding.status === "changed" ? `（${t("continuityBindingChanged")}）` : null}
                                                                            {binding.status === "removed" ? `（${t("continuityBindingRemoved")}）` : null}
                                                                            {binding.status === "missing" ? `（${t("continuityBindingMissing")}）` : null}
                                                                        </span>
                                                                    ))}
                                                                </p>
                                                            ) : null}
                                                            {link.issues.length ? (
                                                                <ul className="space-y-1 rounded-md border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-amber-200">
                                                                    {link.issues.map((issue, index) => (
                                                                        <li key={`${issue.code}-${index}`}>· {issueText(issue)}</li>
                                                                    ))}
                                                                </ul>
                                                            ) : null}
                                                            <div className="flex flex-wrap items-center gap-2 pt-1">
                                                                <button
                                                                    type="button"
                                                                    onClick={() => setEditingKey(key)}
                                                                    disabled={actionBusy !== null}
                                                                    className="rounded-md border border-glass-border bg-glass px-2.5 py-1 text-xs text-text-secondary hover:bg-hover-bg disabled:opacity-50"
                                                                >
                                                                    {t("continuityEditLink")}
                                                                </button>
                                                                <button
                                                                    type="button"
                                                                    onClick={() => { void removeLink(pair.from_frame_id, pair.to_frame_id); }}
                                                                    disabled={actionBusy !== null}
                                                                    className="rounded-md border border-red-500/40 bg-red-500/10 px-2.5 py-1 text-xs text-red-200 hover:bg-red-500/20 disabled:opacity-50"
                                                                >
                                                                    {actionBusy === `remove:${key}` ? t("continuitySaving") : t("continuityRemoveLink")}
                                                                </button>
                                                            </div>
                                                        </div>
                                                    ) : (
                                                        <div className="mt-2 space-y-1.5 text-xs">
                                                            <p className="text-text-secondary">
                                                                <span className="text-text-muted">{t("continuityEndingAction")}：</span>
                                                                {pair.ending_action_default || t("continuityEmptyValue")}
                                                            </p>
                                                            <p className="text-text-secondary">
                                                                <span className="text-text-muted">{t("continuityOpeningAction")}：</span>
                                                                {pair.opening_action_default || t("continuityEmptyValue")}
                                                            </p>
                                                            <div className="pt-1">
                                                                <button
                                                                    type="button"
                                                                    onClick={() => setEditingKey(key)}
                                                                    disabled={actionBusy !== null}
                                                                    className="rounded-md bg-primary px-2.5 py-1 text-xs font-semibold text-on-accent disabled:opacity-50"
                                                                >
                                                                    {t("continuityCreateLink")}
                                                                </button>
                                                            </div>
                                                        </div>
                                                    )}
                                                </div>
                                            );
                                        })}
                                    </div>
                                </section>
                            )}

                            <section>
                                <h3 className="mb-2 flex items-center gap-2 text-xs font-medium uppercase tracking-wide text-text-muted">
                                    {t("continuityMediaTitle")}
                                    {data.review_status === "ok" ? (
                                        <CheckCircle2 size={13} className="text-emerald-400" aria-hidden="true" />
                                    ) : (
                                        <AlertTriangle size={13} className="text-amber-300" aria-hidden="true" />
                                    )}
                                </h3>
                                {data.media_checks.every(check => check.status === "no_selected_video") ? (
                                    <p className="rounded-md border border-glass-border bg-glass px-3 py-2 text-xs text-text-muted">
                                        {t("continuityMediaEmpty")}
                                    </p>
                                ) : (
                                    <div className="space-y-2">
                                        {data.media_checks.filter(check => check.status !== "no_selected_video").map(check => (
                                            <div
                                                key={check.frame_id}
                                                data-testid="continuity-media-check"
                                                className="rounded-md border border-glass-border bg-glass px-3 py-2 text-xs"
                                            >
                                                <div className="flex flex-wrap items-center gap-2">
                                                    <span className="font-medium text-foreground">{frameLabel(check.frame_id)}</span>
                                                    <span className={`rounded-full border px-2 py-0.5 text-[11px] ${statusTone(check.status)}`}>
                                                        {check.status === "ok"
                                                            ? t("continuityMediaOk")
                                                            : check.status === "mismatch"
                                                                ? t("continuityMediaMismatch")
                                                                : check.status === "remote"
                                                                    ? t("continuityMediaRemote")
                                                                    : t("continuityMediaUnavailable")}
                                                    </span>
                                                </div>
                                                {check.actual ? (
                                                    <p className="mt-1 font-mono text-[11px] text-text-secondary">
                                                        {check.actual.width ?? "?"}×{check.actual.height ?? "?"}
                                                        {" · "}
                                                        {(check.actual.stream_duration ?? check.actual.duration ?? 0).toFixed(2)}s
                                                        {check.expected?.duration != null ? ` / ${t("continuityMediaExpected")} ${check.expected.duration}s` : ""}
                                                    </p>
                                                ) : null}
                                                {check.issues.length ? (
                                                    <ul className="mt-1 space-y-1 text-amber-200">
                                                        {check.issues.map((issue, index) => (
                                                            <li key={`${issue.code}-${index}`}>· {issueText(issue)}</li>
                                                        ))}
                                                    </ul>
                                                ) : null}
                                            </div>
                                        ))}
                                    </div>
                                )}
                                <p className="mt-2 text-[11px] text-text-muted">{t("continuityNoAutoRetake")}</p>
                            </section>

                            <section data-testid="continuity-evidence-section">
                                <h3 className="mb-2 flex items-center gap-2 text-xs font-medium uppercase tracking-wide text-text-muted">
                                    <Eye size={13} aria-hidden="true" />
                                    {t("continuityEvidenceTitle")}
                                </h3>
                                <div className="rounded-lg border border-glass-border bg-glass px-4 py-3">
                                    <div className="flex flex-wrap items-center gap-3">
                                        <p className="min-w-0 flex-1 text-xs text-text-muted">
                                            {t("continuityEvidenceEmpty")}
                                        </p>
                                        <button
                                            type="button"
                                            data-testid="continuity-evidence-load"
                                            onClick={() => { void loadEvidence(); }}
                                            disabled={evidenceLoading}
                                            className="inline-flex items-center gap-1.5 rounded-md border border-glass-border bg-surface px-3 py-1.5 text-xs text-text-secondary transition-colors hover:bg-hover-bg hover:text-foreground disabled:opacity-60"
                                        >
                                            {evidenceLoading ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <Eye size={13} aria-hidden="true" />}
                                            {evidenceLoading
                                                ? t("continuityEvidenceExtracting")
                                                : evidence
                                                    ? t("continuityEvidenceExtractAgain")
                                                    : t("continuityEvidenceExtract")}
                                        </button>
                                    </div>

                                    {evidenceFailed ? (
                                        <div role="alert" className="mt-3 rounded-md border border-red-500/35 bg-red-500/10 px-3 py-2 text-xs text-red-200">
                                            {t("continuityEvidenceLoadFailed")}
                                        </div>
                                    ) : null}

                                    {evidence ? (
                                        <div className="mt-3 space-y-2.5">
                                            <div
                                                data-testid="continuity-evidence-model"
                                                className="rounded-md border border-primary/25 bg-primary/5 px-3 py-2 text-xs text-text-secondary"
                                            >
                                                <p className="font-medium text-foreground">{t("continuityEvidenceModelTitle")}</p>
                                                <p className="mt-0.5 text-text-muted">{t("continuityEvidenceModelHint")}</p>
                                            </div>
                                            <p className="text-[11px] text-text-muted">
                                                {t("continuityEvidenceSummary", {
                                                    shots: evidence.summary.shots_with_selected_video,
                                                    frames: evidence.summary.evidence_frames,
                                                    unavailable: evidence.summary.unavailable + evidence.summary.remote,
                                                })}
                                            </p>
                                            {evidence.evidence_checks.every(check => check.status === "no_selected_video") ? (
                                                <p className="text-xs text-text-muted">{t("continuityEvidenceNoSelected")}</p>
                                            ) : (
                                                <div className="space-y-2">
                                                    {evidence.evidence_checks
                                                        .filter(check => check.status !== "no_selected_video")
                                                        .map(check => (
                                                            <div
                                                                key={check.frame_id}
                                                                data-testid="continuity-evidence-check"
                                                                className="rounded-md border border-glass-border bg-surface/60 px-3 py-2 text-xs"
                                                            >
                                                                <div className="flex flex-wrap items-center gap-2">
                                                                    <span className="font-medium text-foreground">{frameLabel(check.frame_id)}</span>
                                                                    <span className={`rounded-full border px-2 py-0.5 text-[11px] ${evidenceTone(check.status)}`}>
                                                                        {check.status === "ok"
                                                                            ? t("continuityEvidenceOk")
                                                                            : check.status === "partial"
                                                                                ? t("continuityEvidencePartial")
                                                                                : check.status === "remote"
                                                                                    ? t("continuityEvidenceRemote")
                                                                                    : t("continuityEvidenceUnavailable")}
                                                                    </span>
                                                                    {check.source_video_url ? (
                                                                        <span className="ml-auto truncate font-mono text-[11px] text-text-muted">
                                                                            {t("continuityEvidenceSource")}：{check.task_id} · {check.source_video_url}
                                                                        </span>
                                                                    ) : null}
                                                                </div>
                                                                {check.frames.length ? (
                                                                    <div className="mt-2 grid grid-cols-3 gap-2">
                                                                        {check.frames.map(frame => (
                                                                            <figure
                                                                                key={`${check.frame_id}-${frame.label}-${frame.timestamp_seconds}`}
                                                                                data-testid="continuity-evidence-frame"
                                                                                className="overflow-hidden rounded-md border border-glass-border bg-black/20"
                                                                            >
                                                                                <img
                                                                                    src={frame.data_url}
                                                                                    alt={t("continuityEvidenceFrameAlt", {
                                                                                        label: evidenceLabel(frame.label),
                                                                                        seconds: frame.timestamp_seconds,
                                                                                    })}
                                                                                    className="aspect-video w-full object-contain"
                                                                                />
                                                                                <figcaption className="px-2 py-1 text-[10px] text-text-secondary">
                                                                                    {evidenceLabel(frame.label)} · {frame.timestamp_seconds.toFixed(2)}s
                                                                                    <span className="block truncate font-mono text-text-muted" title={frame.sha256}>
                                                                                        {t("continuityEvidenceHash")} {frame.sha256.slice(0, 12)}
                                                                                    </span>
                                                                                </figcaption>
                                                                            </figure>
                                                                        ))}
                                                                    </div>
                                                                ) : null}
                                                                {check.issues.length ? (
                                                                    <ul className="mt-1 space-y-1 text-amber-200">
                                                                        {check.issues.map((issue, index) => (
                                                                            <li key={`${issue.code}-${index}`}>· {issueText(issue)}</li>
                                                                        ))}
                                                                    </ul>
                                                                ) : null}
                                                            </div>
                                                        ))}
                                                </div>
                                            )}
                                        </div>
                                    ) : null}
                                </div>
                            </section>
                        </div>
                    ) : null}
                </div>
            </div>
        </div>
    );
}
