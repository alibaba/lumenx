"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { Film, Image as ImageIcon, ListChecks, Loader2, RefreshCw, X } from "lucide-react";
import {
    api,
    type ProjectImageTask,
    type ProjectTaskCenterResponse,
    type ProjectTaskH3Batch,
    type ProjectTaskStageTimings,
} from "@/lib/api";

const GENERATION_KEYS: Record<string, string> = {
    queued: "taskGenQueued",
    starting: "taskGenStarting",
    inference: "taskGenInference",
    validating: "taskGenValidating",
    completed: "taskGenCompleted",
    failed: "taskGenFailed",
    uncertain: "taskGenUncertain",
    unknown: "taskGenUnknown",
};

const RELEASE_KEYS: Record<string, string> = {
    pending: "taskRelPending",
    release_pending: "taskRelReleasePending",
    releasing: "taskRelReleasing",
    release_requested: "taskRelReleaseRequested",
    released: "taskRelReleased",
    release_failed: "taskRelReleaseFailed",
    release_unconfirmed: "taskRelReleaseUnconfirmed",
    not_started: "taskRelNotStarted",
    warm: "taskRelWarm",
    warm_reused: "taskRelWarmReused",
    not_owned: "taskRelNotOwned",
};

const IMAGE_STATUS_KEYS: Record<string, string> = {
    pending: "taskImagePending",
    processing: "taskImageProcessing",
    needs_confirmation: "taskImageNeedsConfirmation",
    completed: "taskImageCompleted",
    cancelled: "taskImageCancelled",
};

const BILLING_STATUS_KEYS: Record<string, string> = {
    reserved: "taskBillReserved",
    settled: "taskBillSettled",
    released: "taskBillReleased",
};

const STAGE_FIELDS: Array<{ key: keyof ProjectTaskStageTimings; labelKey: string }> = [
    { key: "queued_at", labelKey: "taskCenterStageQueue" },
    { key: "started_at", labelKey: "taskCenterStageStart" },
    { key: "inference_at", labelKey: "taskCenterStageInference" },
    { key: "validated_at", labelKey: "taskCenterStageValidate" },
    { key: "release_started_at", labelKey: "taskCenterStageReleaseStart" },
    { key: "released_at", labelKey: "taskCenterStageReleaseDone" },
];

function formatTime(value: number | null | undefined, unknown: string): string {
    if (typeof value !== "number" || !Number.isFinite(value)) return unknown;
    const date = new Date(value * 1000);
    if (Number.isNaN(date.getTime())) return unknown;
    const pad = (input: number) => String(input).padStart(2, "0");
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} `
        + `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}

function badgeClass(tone: "neutral" | "active" | "success" | "warning" | "danger"): string {
    switch (tone) {
        case "active":
            return "border-primary/35 bg-primary/10 text-primary";
        case "success":
            return "border-emerald-500/35 bg-emerald-500/10 text-emerald-300";
        case "warning":
            return "border-amber-500/35 bg-amber-500/10 text-amber-200";
        case "danger":
            return "border-red-500/35 bg-red-500/10 text-red-300";
        default:
            return "border-glass-border bg-glass text-text-secondary";
    }
}

function generationTone(batch: ProjectTaskH3Batch): "neutral" | "active" | "success" | "warning" | "danger" {
    if (batch.generation_state === "completed") return "success";
    if (batch.generation_state === "failed") return "danger";
    if (batch.generation_state === "uncertain") return "warning";
    if (batch.generation_state === "queued" || batch.generation_state === "starting"
        || batch.generation_state === "inference" || batch.generation_state === "validating") return "active";
    return "neutral";
}

function releaseTone(batch: ProjectTaskH3Batch): "neutral" | "active" | "success" | "warning" | "danger" {
    if (batch.release_status === "released") return "success";
    if (batch.release_status === "release_failed" || batch.release_status === "release_unconfirmed") return "danger";
    if (batch.release_status === "warm" || batch.release_status === "warm_reused") return "warning";
    if (batch.release_status === "release_pending" || batch.release_status === "releasing"
        || batch.release_status === "release_requested" || batch.release_status === "pending") return "active";
    return "neutral";
}

function imageTone(task: ProjectImageTask): "neutral" | "active" | "success" | "warning" | "danger" {
    if (task.status === "completed") return "success";
    if (task.status === "needs_confirmation") return "warning";
    if (task.status === "cancelled") return "danger";
    if (task.status === "pending" || task.status === "processing") return "active";
    return "neutral";
}

export default function ProjectTaskCenter({
    projectId,
    isOpen,
    onClose,
}: {
    projectId: string;
    isOpen: boolean;
    onClose: () => void;
}) {
    const t = useTranslations("project");
    const unknown = t("taskTimeUnknown");
    const [data, setData] = useState<ProjectTaskCenterResponse | null>(null);
    const [loading, setLoading] = useState(false);
    const [refreshing, setRefreshing] = useState(false);
    const [loadFailed, setLoadFailed] = useState(false);
    const requestSeq = useRef(0);

    const load = useCallback(async () => {
        const seq = ++requestSeq.current;
        setRefreshing(true);
        setLoadFailed(false);
        try {
            const next = await api.getProjectTaskCenter(projectId);
            if (seq !== requestSeq.current) return;
            setData(next);
        } catch {
            if (seq !== requestSeq.current) return;
            setLoadFailed(true);
        } finally {
            if (seq === requestSeq.current) {
                setRefreshing(false);
                setLoading(false);
            }
        }
    }, [projectId]);

    useEffect(() => {
        if (!isOpen) return;
        setData(null);
        setLoading(true);
        setLoadFailed(false);
        void load();
        return () => {
            requestSeq.current += 1;
        };
    }, [isOpen, projectId, load]);

    useEffect(() => {
        if (!isOpen) return;
        const onKeyDown = (event: KeyboardEvent) => {
            if (event.key === "Escape") onClose();
        };
        window.addEventListener("keydown", onKeyDown);
        return () => window.removeEventListener("keydown", onKeyDown);
    }, [isOpen, onClose]);

    const hasActive = !!data && (
        data.h3_batches.some((batch) => batch.in_flight)
        || data.image_requests.some((task) => task.status === "pending" || task.status === "processing")
    );
    useEffect(() => {
        if (!isOpen || !hasActive) return;
        const timer = window.setInterval(() => { void load(); }, 2000);
        return () => window.clearInterval(timer);
    }, [isOpen, hasActive, load]);

    if (!isOpen) return null;

    const batches = data?.h3_batches ?? [];
    const images = data?.image_requests ?? [];
    const subtitle = data
        ? t("taskCenterSubtitle", { batches: batches.length, images: images.length })
        : t("taskCenterLoadingShort");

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
                aria-label={t("taskCenterTitle")}
                className="flex max-h-[86vh] w-full max-w-4xl flex-col overflow-hidden rounded-xl border border-glass-border bg-surface shadow-2xl"
            >
                <div className="flex shrink-0 items-center gap-3 border-b border-glass-border bg-surface px-5 py-4">
                    <div
                        className="grid h-8 w-8 shrink-0 place-items-center rounded-full text-primary"
                        style={{
                            background: "rgba(100, 108, 255, 0.06)",
                            border: "1px solid rgba(100, 108, 255, 0.32)",
                        }}
                    >
                        <ListChecks size={16} aria-hidden="true" />
                    </div>
                    <div className="min-w-0 flex-1">
                        <h2 className="truncate text-sm font-medium text-foreground">{t("taskCenterTitle")}</h2>
                        <p className="truncate text-xs text-text-muted">{subtitle}</p>
                    </div>
                    <button
                        type="button"
                        onClick={() => { void load(); }}
                        disabled={refreshing}
                        className="inline-flex items-center gap-1.5 rounded-md border border-glass-border bg-glass px-2.5 py-1.5 text-xs text-text-secondary transition-colors hover:bg-hover-bg hover:text-foreground disabled:opacity-60"
                        aria-label={t("taskCenterRefresh")}
                        title={t("taskCenterRefresh")}
                    >
                        <RefreshCw size={13} className={refreshing ? "animate-spin" : ""} aria-hidden="true" />
                        {t("taskCenterRefresh")}
                    </button>
                    <button
                        type="button"
                        onClick={onClose}
                        className="rounded-md p-1.5 text-text-secondary transition-colors hover:bg-hover-bg hover:text-foreground"
                        aria-label={t("taskCenterClose")}
                    >
                        <X size={15} aria-hidden="true" />
                    </button>
                </div>

                <div className="min-h-0 flex-1 overflow-y-auto p-5">
                    {loading && !data && (
                        <div className="flex items-center justify-center gap-2 py-12 text-sm text-text-secondary">
                            <Loader2 size={16} className="animate-spin" aria-hidden="true" />
                            {t("taskCenterLoading")}
                        </div>
                    )}
                    {loadFailed && (
                        <div role="alert" className="mb-4 flex items-center justify-between gap-3 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-200">
                            <span>{t("taskCenterLoadFailed")}</span>
                            <button type="button" onClick={() => { void load(); }} className="shrink-0 underline">
                                {t("taskCenterRetry")}
                            </button>
                        </div>
                    )}
                    {data && batches.length === 0 && images.length === 0 && (
                        <div className="py-12 text-center text-sm text-text-muted">{t("taskCenterEmpty")}</div>
                    )}

                    {data && batches.length > 0 && (
                        <section className="mb-6" aria-label={t("taskCenterH3")}>
                            <div className="mb-3 flex items-center gap-2 text-sm font-medium text-foreground">
                                <Film size={15} aria-hidden="true" />
                                <span>{t("taskCenterH3")}</span>
                                <span className="text-xs text-text-muted">{batches.length}</span>
                            </div>
                            <div className="space-y-3">
                                {batches.map((batch) => {
                                    const generationKey = GENERATION_KEYS[batch.generation_state] ?? "taskGenUnknown";
                                    const releaseKey = batch.release_status
                                        ? (RELEASE_KEYS[batch.release_status] ?? "taskRelUnknown")
                                        : "taskRelNone";
                                    return (
                                        <article
                                            key={batch.batch_id}
                                            data-testid="task-h3-batch"
                                            className="rounded-lg border border-glass-border bg-background/40 p-4"
                                        >
                                            <div className="flex flex-wrap items-start justify-between gap-2">
                                                <div className="min-w-0">
                                                    <div className="font-mono text-xs break-all text-foreground">{batch.batch_id}</div>
                                                    <div className="mt-1 text-xs text-text-muted">
                                                        {batch.instance_id ?? t("taskInstanceUnassigned")}
                                                        {" · "}
                                                        {batch.completed_count}/{batch.total_count}
                                                    </div>
                                                </div>
                                                <div className="flex flex-wrap items-center gap-1.5">
                                                    <span
                                                        data-testid="task-generation-state"
                                                        className={`rounded-full border px-2 py-0.5 text-[11px] ${badgeClass(generationTone(batch))}`}
                                                    >
                                                        {t("taskGenerationLabel")}：{t(generationKey)}
                                                    </span>
                                                    <span
                                                        data-testid="task-release-state"
                                                        className={`rounded-full border px-2 py-0.5 text-[11px] ${badgeClass(releaseTone(batch))}`}
                                                    >
                                                        {t("taskReleaseLabel")}：{t(releaseKey)}
                                                    </span>
                                                    {batch.in_flight && (
                                                        <span className={`rounded-full border px-2 py-0.5 text-[11px] ${badgeClass("active")}`}>
                                                            {t("taskInFlight")}
                                                        </span>
                                                    )}
                                                </div>
                                            </div>
                                            {batch.current_step && (
                                                <p className="mt-2 text-xs text-text-secondary">{batch.current_step}</p>
                                            )}
                                            {batch.error && (
                                                <p className="mt-2 rounded-md border border-red-500/25 bg-red-500/10 px-2.5 py-1.5 text-xs text-red-200">
                                                    {batch.error}
                                                </p>
                                            )}
                                            <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
                                                {STAGE_FIELDS.map((stage) => (
                                                    <div
                                                        key={stage.key}
                                                        data-testid={`task-stage-${stage.key}`}
                                                        className="rounded-md border border-glass-border/70 bg-surface/40 px-2.5 py-1.5"
                                                    >
                                                        <div className="text-[10px] uppercase tracking-wide text-text-muted">
                                                            {t(stage.labelKey)}
                                                        </div>
                                                        <div className="mt-0.5 font-mono text-[11px] text-text-secondary">
                                                            {formatTime(batch.stage_timings?.[stage.key], unknown)}
                                                        </div>
                                                    </div>
                                                ))}
                                            </div>
                                        </article>
                                    );
                                })}
                            </div>
                        </section>
                    )}

                    {data && images.length > 0 && (
                        <section aria-label={t("taskCenterImages")}>
                            <div className="mb-3 flex items-center gap-2 text-sm font-medium text-foreground">
                                <ImageIcon size={15} aria-hidden="true" />
                                <span>{t("taskCenterImages")}</span>
                                <span className="text-xs text-text-muted">{images.length}</span>
                            </div>
                            <div className="space-y-3">
                                {images.map((task) => {
                                    const statusKey = IMAGE_STATUS_KEYS[task.status] ?? "taskImagePending";
                                    const billingKey = task.billing
                                        ? (BILLING_STATUS_KEYS[task.billing.status] ?? "taskBillSettled")
                                        : null;
                                    const billingSourceKey = task.billing_source === "platform_credits"
                                        ? "taskBillingPlatform"
                                        : task.billing_source === "byok"
                                            ? "taskBillingByok"
                                            : "taskBillingNone";
                                    return (
                                        <article
                                            key={task.id}
                                            data-testid="task-image-request"
                                            className="rounded-lg border border-glass-border bg-background/40 p-4"
                                        >
                                            <div className="flex flex-wrap items-start justify-between gap-2">
                                                <div className="min-w-0">
                                                    <div className="text-sm text-foreground">
                                                        {task.asset_type} · {task.asset_id}
                                                    </div>
                                                    <div className="mt-1 font-mono text-[11px] break-all text-text-muted">
                                                        {task.client_request_id}
                                                    </div>
                                                </div>
                                                <span
                                                    data-testid="task-image-status"
                                                    className={`rounded-full border px-2 py-0.5 text-[11px] ${badgeClass(imageTone(task))}`}
                                                >
                                                    {t(statusKey)}
                                                </span>
                                            </div>
                                            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-text-muted">
                                                <span>
                                                    {t("taskCreatedAt")}：{formatTime(task.created_at, unknown)}
                                                </span>
                                                <span>
                                                    {t("taskMembersProgress", {
                                                        done: task.completed_members,
                                                        total: task.member_count,
                                                    })}
                                                </span>
                                                <span>{t("taskProgress", { progress: task.progress })}</span>
                                                <span>{t(billingSourceKey)}</span>
                                            </div>
                                            {task.reason && (
                                                <p className="mt-2 text-xs text-amber-200">{task.reason}</p>
                                            )}
                                            {task.billing && billingKey && (
                                                <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-text-secondary">
                                                    <span>{t("taskBillingStatus", { status: t(billingKey) })}</span>
                                                    <span>{t("taskBillingReserved", { units: task.billing.reserved_units })}</span>
                                                    <span>
                                                        {task.billing.settled_units == null
                                                            ? t("taskBillingSettledUnknown")
                                                            : t("taskBillingSettled", { units: task.billing.settled_units })}
                                                    </span>
                                                    <span>
                                                        {task.billing.settlement_delta_units == null
                                                            ? t("taskBillingDeltaUnknown")
                                                            : t("taskBillingDelta", { delta: task.billing.settlement_delta_units })}
                                                    </span>
                                                </div>
                                            )}
                                        </article>
                                    );
                                })}
                            </div>
                        </section>
                    )}
                </div>
            </div>
        </div>
    );
}
