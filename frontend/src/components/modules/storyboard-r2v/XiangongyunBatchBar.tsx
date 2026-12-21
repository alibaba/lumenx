"use client";

import React, { useEffect, useState, useCallback, useRef } from "react";
import { Server, Power, Loader2, AlertTriangle, Play, RefreshCw } from "lucide-react";
import {
    api,
    type XiangongyunServerStatusResponse,
    type XiangongyunBatchStatus,
    type XiangongyunBatchGenerateItem,
    type XiangongyunBatchGenerateRequest,
    type XiangongyunBatchPreviewResponse,
} from "@/lib/api";
import { toast } from "@/store/toastStore";
import { SINGLE_SHOT_PROMPT } from "@/lib/singleShotPrompt";

const H3_R2V_MODEL = "xiangongyun-h3-r2v";
const FORMAL_DURATIONS = [5, 15] as const;
type FormalDurationMode = "shot" | "5" | "15";
const formalDurationForShot = (duration: unknown): 5 | 15 => Number(duration) === 15 ? 15 : 5;
const TERMINAL_BATCH_STATES = ["completed", "failed", "cancelled"];

interface XiangongyunBatchBarProps {
    projectId: string;
    readEnvironment?: string;
    accountId?: string;
    onCapability?: (status: { projectId: string; automatic: boolean; personalFormal?: boolean; accountId?: string }) => void;
    selectedShotIds: string[];
    onSelectAllShots: (maxLimit?: number) => void;
    onClearSelection: () => void;
    totalShotsCount: number;
    shots: Array<{
        id: string;
        prompt: string;
        imageUrl?: string;
        image_url?: string;
        [k: string]: any;
    }>;
    currentModel: string;
    resolveShotSettings: (id: string) => { duration: number; resolution?: string; singleShot?: boolean } | undefined;
    blockedReason?: string;
    resolveReferenceUrls?: (shot: any) => string[];
    onBatchSubmitted?: (taskIds: string[]) => void;
    onRefreshProject?: () => void;
}

function stagingRequestKey(projectId: string, value?: string | null) {
    const key = `h3-staging-pending:${projectId}`;
    try {
        if (value === null) sessionStorage.removeItem(key);
        else if (value !== undefined) sessionStorage.setItem(key, value);
        else return sessionStorage.getItem(key);
    } catch {
        // The mounted batch bar still retains the pending request in memory.
    }
    return null;
}

type IdentifiedBatchRequest = XiangongyunBatchGenerateRequest & { client_request_id: string };

function formalRequestKey(scope: string, payload?: IdentifiedBatchRequest | null): string | null {
    const key = `h3-formal-48g-pending:${scope}`;
    try {
        if (payload === null) sessionStorage.removeItem(key);
        else if (payload) sessionStorage.setItem(key, JSON.stringify(payload));
        else {
            const stored = sessionStorage.getItem(key);
            if (stored) {
                const requestId = JSON.parse(stored)?.client_request_id;
                if (typeof requestId === "string" && requestId) return requestId;
            }
        }
    } catch {
        // The mounted batch bar still retains the pending request in memory.
    }
    return null;
}

function releaseNeedsConfirmation(batch: XiangongyunBatchStatus) {
    return batch.release_status !== "released" && batch.release_status !== "not_started"
        && batch.release_status !== "warm" && batch.release_status !== "warm_reused";
}

function batchInProgress(batch: XiangongyunBatchStatus, staging: boolean, formal: boolean) {
    if (staging) return releaseNeedsConfirmation(batch);
    if (formal) return !TERMINAL_BATCH_STATES.includes(batch.status) || releaseNeedsConfirmation(batch);
    return ["queued", "booting", "running"].includes(batch.status)
        || ["pending", "releasing", "release_failed", "release_unconfirmed"].includes(batch.release_status ?? "");
}

export default function XiangongyunBatchBar({
    projectId,
    readEnvironment,
    accountId,
    selectedShotIds,
    onSelectAllShots,
    onClearSelection,
    shots,
    currentModel,
    resolveShotSettings,
    blockedReason,
    resolveReferenceUrls,
    onBatchSubmitted,
    onRefreshProject,
    onCapability,
}: XiangongyunBatchBarProps) {
    const [serverStatus, setServerStatus] = useState<XiangongyunServerStatusResponse | null>(null);
    const [loadingStatus, setLoadingStatus] = useState(false);
    const [chosenInstanceId, setChosenInstanceId] = useState("");
    const [autoShutdown, setAutoShutdown] = useState(true);
    const [formalDurationMode, setFormalDurationMode] = useState<FormalDurationMode>("shot");
    const [submitting, setSubmitting] = useState(false);
    const [uncertainProject, setUncertainProject] = useState<string | null>(null);
    const [formalPending, setFormalPending] = useState(false);
    const [activeBatches, setActiveBatches] = useState<XiangongyunBatchStatus[]>([]);
    const [shuttingDown, setShuttingDown] = useState(false);
    const [manualReleaseBatchId, setManualReleaseBatchId] = useState<string | null>(null);
    const [formalPreview, setFormalPreview] = useState<XiangongyunBatchPreviewResponse | null>(null);
    const [previewLoading, setPreviewLoading] = useState(false);
    const [regenerateFrameIds, setRegenerateFrameIds] = useState<Set<string>>(new Set());
    const [provisionConfirmed, setProvisionConfirmed] = useState(false);

    const statusSequence = useRef(0);
    const submissionLock = useRef(false);
    const mounted = useRef(false);
    const pendingStagingKey = useRef<string | null>(null);
    const pendingFormalRequest = useRef<IdentifiedBatchRequest | null>(null);
    const formalBatchIds = useRef<Set<string>>(new Set());
    const refreshProject = useRef(onRefreshProject);
    refreshProject.current = onRefreshProject;
    const formalScope = JSON.stringify(accountId ? [readEnvironment, projectId, accountId] : [readEnvironment, projectId]);
    const capability = serverStatus?.capability;
    const staging = capability?.staging === true;
    const formal = !staging && capability?.formal_48g === true;
    const personalFormal = formal && capability.personal_formal_48g === true;
    const instances = serverStatus?.instances;
    const formalInstanceId = instances?.length === 1 ? instances[0].id
        : instances?.find(instance => instance.id === chosenInstanceId)?.id ?? "";
    const restricted = staging || formal;
    const limit = staging ? 1 : 10;
    const formalConcurrencyLimit = formal ? capability?.concurrency_limit ?? 1 : 1;
    const formalConcurrent = formal && formalConcurrencyLimit > 1;
    const batchTracked = (batch: XiangongyunBatchStatus) => formal || formalBatchIds.current.has(batch.batch_id);
    const isBatchActive = activeBatches.some(batch => batchInProgress(batch, staging, batchTracked(batch)));
    const selectedShots = shots.filter(s => selectedShotIds.includes(s.id));
    const referenceUrls = (shot: typeof shots[number], r2v: boolean): string[] => {
        const direct = Array.isArray(shot.referenceUrls) ? shot.referenceUrls : (shot.reference_image_urls || []);
        const resolved = r2v && resolveReferenceUrls ? resolveReferenceUrls(shot) : direct;
        // R2V ignores image_url. Use the saved active image if no tagged assets resolve.
        const fallback = shot.t2iImageUrl || shot.t2i_image_url || shot.imageUrl || shot.image_url;
        return resolved.length ? Array.from(new Set<string>(resolved)) : r2v && fallback ? [fallback] : [];
    };
    const selectedFormalRefs = new Map(formal
        ? selectedShots.map(shot => [shot.id, referenceUrls(shot, true)])
        : []);
    const selectedFormalDurations = new Map<string, 5 | 15>(formal
        ? selectedShots.map(shot => [shot.id, formalDurationMode === "shot"
            ? formalDurationForShot(resolveShotSettings(shot.id)?.duration)
            : formalDurationForShot(formalDurationMode)])
        : []);
    const selectedFormalTotalDuration = Array.from(selectedFormalDurations.values())
        .reduce((total, duration) => total + duration, 0);
    const formalReferencesReady = formal && selectedShots.length > 0
        && selectedShots.every(shot => {
            const refs = selectedFormalRefs.get(shot.id) ?? [];
            return refs.length === 1 && Boolean(refs[0]?.trim());
        });
    const provisioning = personalFormal ? capability?.personal_provisioning : undefined;
    const provisionRequired = Boolean(personalFormal && (instances?.length ?? 0) === 0
        && provisioning?.available === true);
    const canProvisionSubmit = provisionRequired && provisionConfirmed;
    const admissionReady = capability?.admission_open === true && capability.reservation_blocked === false;
    const formalReady = canProvisionSubmit || (admissionReady && !capability?.pilot_blocker);
    const personalPayload = personalFormal ? {
        formal_mode: "personal" as const,
        ...(formalInstanceId ? { instance_id: formalInstanceId } : {}),
        ...(provisionRequired ? { auto_provision: true } : {}),
    } : {};
    const selectedInstance = instances?.find(instance => instance.id === formalInstanceId);
    const selectedActiveOverlap = formalConcurrent && selectedShotIds.some(id =>
        activeBatches.some(batch => batchInProgress(batch, false, true) && (batch.frame_ids ?? []).includes(id)));
    const previewBlocked = Boolean(formal && formalPreview && !formalPreview.can_submit);
    const canSubmit = Boolean(serverStatus?.verified && capability?.contract_configured && !blockedReason
        && !submitting && !(formalConcurrent ? false : isBatchActive) && !formalPending && uncertainProject !== projectId
        && !previewBlocked
        && selectedShotIds.length > 0 && selectedShotIds.length <= limit
        && (!personalFormal || (Boolean(accountId) && (formalInstanceId
            ? selectedInstance?.available !== false : canProvisionSubmit)))
        && (!staging || (capability.admission_open && !capability.reservation_blocked && currentModel === H3_R2V_MODEL))
        && (!formal || (!loadingStatus && formalReady && currentModel === H3_R2V_MODEL
            && formalReferencesReady && !selectedActiveOverlap)));

    const refreshServerStatus = useCallback(async () => {
        if (!projectId || !mounted.current) return;
        const sequence = ++statusSequence.current;
        setLoadingStatus(true);
        try {
            const data = await api.getXiangongyunServerStatus(projectId);
            if (sequence !== statusSequence.current) return;
            setServerStatus(data);
            const incomingBatches = Array.isArray(data.active_batches)
                ? [...data.active_batches]
                : (data.active_batch ? [data.active_batch] : []);
            if (data.active_batch && !incomingBatches.some(batch => batch.batch_id === data.active_batch!.batch_id)) {
                incomingBatches.push(data.active_batch);
            }
            const pendingFormal = pendingFormalRequest.current?.client_request_id ?? formalRequestKey(formalScope);
            const recoveredBatch = pendingFormal
                ? incomingBatches.find(batch => batch.client_request_id === pendingFormal)
                : undefined;
            const recovered = Boolean(recoveredBatch);
            setFormalPending(Boolean(pendingFormal) && !recovered);
            if (recovered && recoveredBatch) {
                pendingFormalRequest.current = null;
                if (formalRequestKey(formalScope) === pendingFormal) formalRequestKey(formalScope, null);
                formalBatchIds.current.add(recoveredBatch.batch_id);
                refreshProject.current?.();
            }
            onCapability?.({ projectId, automatic: !data.capability?.staging && !data.capability?.formal_48g
                && (!pendingFormal || recovered) && Boolean(data.capability?.standalone),
                ...(data.capability?.personal_formal_48g ? { personalFormal: true } : {}),
                ...(accountId ? { accountId } : {}) });
            if (data.capability?.staging) {
                const pending = pendingStagingKey.current ?? stagingRequestKey(projectId);
                const matched = pending
                    ? incomingBatches.find(batch => batch.client_request_id === pending)
                    : undefined;
                if (matched) {
                    pendingStagingKey.current = null;
                    stagingRequestKey(projectId, null);
                    setUncertainProject(null);
                } else if (pending) {
                    setUncertainProject(projectId);
                }
            }
            if (data.active_batch) formalBatchIds.current.add(data.active_batch.batch_id);
            if (data.capability?.formal_48g) {
                incomingBatches.forEach(batch => formalBatchIds.current.add(batch.batch_id));
            }
            setActiveBatches(incomingBatches);
        } catch (err: any) {
            if (sequence !== statusSequence.current) return;
            setServerStatus(previous => previous?.capability?.formal_48g ? { ...previous, verified: false } : null);
            setFormalPending(Boolean(pendingFormalRequest.current ?? formalRequestKey(formalScope)));
            onCapability?.({ projectId, automatic: false, ...(accountId ? { accountId } : {}) });
            console.error("Failed to load Xiangongyun server status:", err);
        } finally {
            if (sequence === statusSequence.current) setLoadingStatus(false);
        }
    }, [projectId, formalScope, onCapability, accountId]);

    useEffect(() => {
        mounted.current = true;
        return () => { mounted.current = false; };
    }, []);

    useEffect(() => {
        if (!provisionRequired) setProvisionConfirmed(false);
    }, [provisionRequired]);

    useEffect(() => {
        refreshServerStatus();
        const interval = setInterval(refreshServerStatus, 10000);
        return () => { statusSequence.current++; clearInterval(interval); };
    }, [refreshServerStatus]);

    // Poll progress for each tracked in-flight batch
    useEffect(() => {
        const targets = activeBatches.filter(batch => {
            const tracked = formal || formalBatchIds.current.has(batch.batch_id);
            if (staging || tracked) return batchInProgress(batch, staging, tracked);
            return !TERMINAL_BATCH_STATES.includes(batch.status)
                || ["releasing", "pending"].includes(batch.release_status ?? "");
        }).map(batch => batch.batch_id);
        if (!targets.length) return;

        let current = true;
        const pollTimer = setTimeout(async () => {
            const results = await Promise.all(targets.map(async batchId => {
                try {
                    return { batchId, fresh: await api.getXiangongyunBatchStatus(projectId, batchId) };
                } catch (err) {
                    console.error("Error polling batch status:", err);
                    return { batchId, fresh: null };
                }
            }));
            if (!current) return;
            const freshMap = new Map(results.filter(item => item.fresh).map(item => [item.batchId, item.fresh!]));
            if (!freshMap.size) return;
            const previousById = new Map(activeBatches.map(batch => [batch.batch_id, batch]));
            setActiveBatches(previous => previous.map(batch => freshMap.get(batch.batch_id) ?? batch));
            let needsServerRefresh = false;
            for (const [batchId, fresh] of Array.from(freshMap.entries())) {
                const previous = previousById.get(batchId);
                if (!previous) continue;
                const tracked = formal || formalBatchIds.current.has(batchId);
                const completed = fresh.status === "completed" && previous.status !== "completed";
                const failed = fresh.status === "failed" && previous.status !== "failed";
                if (completed) toast.success("仙宫云批次已全部生成完成！");
                if (failed) toast.error(`仙宫云批次执行失败: ${fresh.error || "未知异常"}`);
                if (completed || failed) refreshProject.current?.();
                if (completed || failed || ((staging || tracked) && !batchInProgress(fresh, staging, tracked))) {
                    needsServerRefresh = true;
                }
            }
            if (needsServerRefresh) void refreshServerStatus();
        }, 1500);

        return () => { current = false; clearTimeout(pollTimer); };
    }, [activeBatches, projectId, refreshServerStatus, staging, formal]);

    const buildBatchItems = (): XiangongyunBatchGenerateItem[] => selectedShots.map(s => {
        const genMode = currentModel.endsWith("-r2v") ? "r2v" as const : "i2v" as const;
        const refs = formal ? (selectedFormalRefs.get(s.id) ?? []) : referenceUrls(s, genMode === "r2v");
        const settings = resolveShotSettings(s.id);
        return {
            frame_id: s.id,
            prompt: s.prompt + (settings?.singleShot ? SINGLE_SHOT_PROMPT : ""),
            image_url: formal ? "" : s.imageUrl || s.image_url || "",
            duration: formal ? selectedFormalDurations.get(s.id) ?? 5 : settings?.duration ?? 5,
            resolution: formal ? "768p" : settings?.resolution ?? "768p",
            generation_mode: genMode,
            // Staging resolves the saved media from the committed frame and prompt tags.
            ...(!staging && refs.length > 0 ? { reference_image_urls: refs } : {}),
        };
    });

    const formalPreviewPayload: (XiangongyunBatchGenerateRequest & { regenerate_frame_ids?: string[] }) | null =
        formal && selectedShots.length > 0
            ? {
                items: buildBatchItems(),
                model: currentModel,
                auto_shutdown: true,
                regenerate_frame_ids: selectedShots.filter(shot => regenerateFrameIds.has(shot.id)).map(shot => shot.id),
                ...personalPayload,
            }
            : null;
    const formalPreviewKey = formalPreviewPayload ? JSON.stringify(formalPreviewPayload) : "";

    useEffect(() => {
        if (!formal || !formalPreviewPayload) {
            setFormalPreview(null);
            setPreviewLoading(false);
            return;
        }
        let current = true;
        setPreviewLoading(true);
        api.previewXiangongyunBatch(projectId, formalPreviewPayload)
            .then(data => { if (current) setFormalPreview(data); })
            .catch(() => { if (current) setFormalPreview(null); })
            .finally(() => { if (current) setPreviewLoading(false); });
        return () => { current = false; };
    // The serialized payload changes only when the previewed plan changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [projectId, formal, formalPreviewKey]);

    const handleBatchGenerate = async () => {
        if (!canSubmit || submissionLock.current) return;
        if (pendingFormalRequest.current ?? formalRequestKey(formalScope)) {
            setFormalPending(true);
            void refreshServerStatus();
            return;
        }
        if (!restricted && (serverStatus?.balance ?? 0) <= 0) {
            toast.warning(`仙宫云余额不足 (当前: ¥${serverStatus?.balance?.toFixed(2) ?? '0.00'})，请先在仙宫云充值`);
            return;
        }

        const items = buildBatchItems();
        const submitItems = formal && formalPreview
            ? items.filter(item => {
                const previewItem = formalPreview.items.find(row => row.frame_id === item.frame_id);
                return previewItem ? previewItem.will_generate : true;
            })
            : items;

        if (formal && submitItems.length === 0) {
            toast.warning("所选镜头均可复用已完成结果，无需重新生成；如需重拍请标记重拍。");
            return;
        }
        if (staging && (items.length !== 1 || items[0].duration !== 5 || items[0].resolution !== "768p")) {
            toast.warning("H3 预发布仅支持单镜 5 秒、768p 和一张已保存参考图。");
            return;
        }
        const requestId = globalThis.crypto.randomUUID();
        const release = restricted || autoShutdown;
        const payload: IdentifiedBatchRequest = {
            items: submitItems,
            client_request_id: requestId,
            auto_shutdown: release,
            model: currentModel,
            ...personalPayload,
        };
        submissionLock.current = true;
        setSubmitting(true);
        if (staging) {
            pendingStagingKey.current = requestId;
            stagingRequestKey(projectId, requestId);
        }
        if (formal) {
            pendingFormalRequest.current = payload;
            formalRequestKey(formalScope, payload);
        }
        try {
            const resp = await api.batchGenerateXiangongyun(projectId, payload, ...(staging ? [true] : []));
            if (restricted) {
                statusSequence.current++;
                setLoadingStatus(false);
            }
            if (formal) {
                pendingFormalRequest.current = null;
                if (formalRequestKey(formalScope) === requestId) formalRequestKey(formalScope, null);
                formalBatchIds.current.add(resp.batch_id);
                setFormalPending(false);
            }
            if (staging) {
                pendingStagingKey.current = null;
                stagingRequestKey(projectId, null);
                setUncertainProject(null);
            }
            if (!mounted.current) return;
            toast.success(`已提交仙宫云批次，包含 ${resp.total_count} 个分镜视频`);
            const submittedBatch: XiangongyunBatchStatus = {
                batch_id: resp.batch_id,
                project_id: projectId,
                instance_id: resp.instance_id,
                frame_ids: submitItems.map(item => item.frame_id),
                task_ids: resp.task_ids,
                auto_shutdown: release,
                status: staging ? "admission_held" : resp.status === "queued" ? "queued" : "booting",
                ...(formal ? { client_request_id: requestId } : {}),
                current_step: staging ? "已接纳，等待预发布调度" : "等待兼容的 H3 算力",
                completed_count: 0,
                total_count: resp.total_count,
            };
            setActiveBatches(previous => {
                if (!formal) return [submittedBatch];
                if (previous.some(batch => batch.batch_id === resp.batch_id)) return previous;
                return [...previous, submittedBatch];
            });
            onBatchSubmitted?.(resp.task_ids);
            onClearSelection();
            onRefreshProject?.();
        } catch (err: any) {
            if (!err.response || err.response.status >= 500 || (formal && err.response.status === 408)) {
                if (formal) {
                    if (pendingFormalRequest.current?.client_request_id !== requestId) return;
                    setFormalPending(true);
                } else {
                    setUncertainProject(projectId);
                }
                void refreshServerStatus();
                toast.warning("批次接纳结果待确认，请核对批次和镜头任务，不要重复提交。");
                return;
            }
            if (staging) {
                pendingStagingKey.current = null;
                stagingRequestKey(projectId, null);
                setUncertainProject(null);
                void refreshServerStatus();
            }
            if (formal) {
                pendingFormalRequest.current = null;
                if (formalRequestKey(formalScope) === requestId) formalRequestKey(formalScope, null);
                setFormalPending(false);
                void refreshServerStatus();
            }
            const msg = err.response?.data?.detail || err.message || "提交仙宫云批次失败";
            toast.error(msg);
        } finally {
            submissionLock.current = false;
            setSubmitting(false);
        }
    };

    const handleShutdownServer = async () => {
        if (!runningInstance || !confirm(`确定要关闭 ${runningInstance.name} 并释放 GPU 吗？磁盘仍可能计费。`)) {
            return;
        }
        setShuttingDown(true);
        try {
            const res = await api.shutdownXiangongyunServer(projectId, runningInstance.id);
            toast.success(res.message || "关机指令已成功发送给仙宫云");
            refreshServerStatus();
        } catch (err: any) {
            toast.error(err.response?.data?.detail || err.message || "关机请求失败");
        } finally {
            setShuttingDown(false);
        }
    };

    const handleManualRelease = async (batch: XiangongyunBatchStatus) => {
        const instanceId = batch.instance_id;
        if (!instanceId || manualReleaseBatchId) return;
        if (!confirm(`确定要人工释放实例 ${instanceId} 的 GPU 吗？未完成的任务不会自动重发，磁盘仍可能计费。`)) {
            return;
        }
        setManualReleaseBatchId(batch.batch_id);
        try {
            const res = await api.shutdownXiangongyunServer(projectId, instanceId, batch.batch_id);
            toast.success(res.message || "已发送 GPU 释放请求，正在核实仙宫云状态");
            await refreshServerStatus();
        } catch (err: any) {
            toast.error(err.response?.data?.detail || err.message || "人工释放请求失败");
            await refreshServerStatus();
        } finally {
            setManualReleaseBatchId(null);
        }
    };

    const runningInstance = serverStatus?.instances?.find(
        i => i.status?.toLowerCase() === "running"
    );
    const stoppedInstance = serverStatus?.instances?.[0];

    return (
        <div className="w-full bg-slate-900/90 border border-emerald-500/30 rounded-xl p-3 mb-4 backdrop-blur-md shadow-lg transition-all">
            {/* Header / Server Status Row */}
            <div className="flex flex-wrap items-center justify-between gap-3 pb-2.5 border-b border-slate-700/50">
                <div className="flex items-center gap-2 text-sm">
                    <Server className="w-4 h-4 text-emerald-400" />
                    <span className="font-semibold text-slate-100">仙宫云算力调度台</span>
                    {restricted ? (
                        <span role="status" className="text-xs text-slate-300">
                            {formal ? `H3 48G · ${selectedShots.length > 1 ? "多镜" : "单镜"} R2V${selectedShots.length === 0 ? "" : selectedShots.length === 1 ? ` · ${selectedFormalDurations.get(selectedShots[0].id)} 秒` : ` · 共 ${selectedFormalTotalDuration} 秒（${selectedShots.map(shot => selectedFormalDurations.get(shot.id)).join("+")}）`} · 768p` : "H3 预发布"} · {(formal ? serverStatus?.verified && formalReady : capability?.admission_open) ? "接纳开放" : provisionRequired ? "可创建实例" : "暂停接纳"}
                        </span>
                    ) : serverStatus?.verified ? (
                        <>
                            <span className="text-slate-400 text-xs">|</span>
                            {runningInstance ? (
                                <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                                    <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                                    运行中: {runningInstance.name || runningInstance.gpu_model || "RTX 4090"} · {serverStatus.capability?.inference_ready ? "推理已就绪" : "推理未确认就绪"}
                                </span>
                            ) : stoppedInstance ? (
                                <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium bg-slate-700/50 text-slate-300 border border-slate-600">
                                    <span className="w-2 h-2 rounded-full bg-slate-400" />
                                    已自动匹配 {stoppedInstance.gpu_model || "RTX 4090"} (生成时自动开机)
                                </span>
                            ) : (
                                <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium bg-primary/15 text-primary border border-primary/30">
                                    {serverStatus.capability?.contract_configured ? "无匹配的 H3 实例" : "未配置已验证的 H3 推理服务"}
                                </span>
                            )}
                            <span className="text-xs text-slate-400">
                                余额: <strong className="text-emerald-400">¥{(serverStatus.balance ?? 0).toFixed(2)}</strong>
                            </span>
                        </>
                    ) : (
                        <span className="inline-flex items-center gap-1 text-xs text-amber-400">
                            <AlertTriangle className="w-3 h-3" />
                            {serverStatus?.capability?.account_bound ? "仙宫云管理状态读取失败" : "仙宫云未绑定，请先配置 Access Token"}
                        </span>
                    )}
                </div>

                <div className="flex items-center gap-2">
                    {!restricted && runningInstance && (
                        <button
                            type="button"
                            onClick={handleShutdownServer}
                            disabled={shuttingDown || isBatchActive}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium text-rose-300 bg-rose-950/40 hover:bg-rose-900/60 border border-rose-500/30 rounded-lg transition-colors disabled:opacity-50"
                            title="关机并释放 GPU，停止计费"
                        >
                            {shuttingDown ? <Loader2 className="w-3 h-3 animate-spin" /> : <Power className="w-3 h-3" />}
                            关机释放GPU
                        </button>
                    )}
                    <button
                        type="button"
                        onClick={refreshServerStatus}
                        disabled={loadingStatus}
                        className="p-1 text-slate-400 hover:text-slate-200 transition-colors"
                        title="刷新服务器状态"
                    >
                        <RefreshCw className={`w-3.5 h-3.5 ${loadingStatus ? "animate-spin" : ""}`} />
                    </button>
                </div>
            </div>

            {(formalPending || uncertainProject === projectId) && <p role="status">正在核对原批次接纳结果，重复提交已暂停。</p>}
            {formal && (!serverStatus?.verified || !capability.contract_configured) && <p role="status">无法核验 H3 48G 算力配置。</p>}
            {formal && capability.reservation_blocked && !capability.pilot_blocker && <p role="status">H3 48G 算力正在保留，待确认释放后可提交。</p>}
            {formal && capability.pilot_blocker && !provisionRequired && <p role="status">{capability.pilot_blocker}</p>}
            {provisionRequired && provisioning && (
                <div role="group" aria-label="H3 实例创建确认"
                    className="my-2 rounded-lg border border-amber-500/40 bg-amber-950/30 p-2.5 text-xs text-amber-100">
                    <p>当前账号没有可用的 H3 48G 实例。确认后将使用你的仙宫云凭证创建一台新实例：</p>
                    <p className="mt-1 text-amber-200">
                        {provisioning.gpu_model}
                        {provisioning.data_center_name ? ` · ${provisioning.data_center_name}` : ""}
                        {typeof provisioning.price_per_hour === "number" ? ` · 约 ¥${provisioning.price_per_hour.toFixed(2)}/小时` : ""}
                        {typeof provisioning.gpu_price_per_hour === "number" && typeof provisioning.image_price_per_hour === "number"
                            ? `（GPU ¥${provisioning.gpu_price_per_hour.toFixed(2)} + 镜像 ¥${provisioning.image_price_per_hour.toFixed(2)}）`
                            : ""}
                        （以仙宫云实际账单为准）
                        {typeof provisioning.balance === "number" ? ` · 当前余额 ¥${provisioning.balance.toFixed(2)}` : ""}
                    </p>
                    <p className="mt-1 text-amber-200/80">生成完成后自动关机释放 GPU；实例保留在仙宫云账号中，关机实例可能产生存储费用。</p>
                    <label className="mt-2 flex items-center gap-1.5 text-amber-100">
                        <input type="checkbox" checked={provisionConfirmed}
                            onChange={event => setProvisionConfirmed(event.target.checked)}
                            disabled={submitting || formalPending} />
                        我确认创建 H3 实例并承担仙宫云实际费用
                    </label>
                </div>
            )}
            {personalFormal && capability.formal_blocker_code === "credential_required" && (
                <a className="text-sm text-emerald-300 underline" href="#/platform?section=xiangongyun">绑定仙宫云账号</a>
            )}
            {personalFormal && instances && instances.length > 0 && (
                <label className="my-2 flex flex-wrap items-center gap-2 text-xs text-slate-200">
                    仙宫云实例
                    <select className="rounded bg-slate-800 px-2 py-1" value={formalInstanceId}
                        onChange={event => setChosenInstanceId(event.target.value)} disabled={submitting || formalPending}>
                        <option value="" disabled>选择实例</option>
                        {instances.map(instance => (
                            <option key={instance.id} value={instance.id} disabled={instance.available === false}>
                                {instance.name}{instance.data_center_name ? ` · ${instance.data_center_name}` : ""} ({instance.id}){instance.available === false ? " · 使用中" : ""}
                            </option>
                        ))}
                    </select>
                </label>
            )}
            {personalFormal && instances && instances.length > 0 && formalInstanceId && selectedInstance?.available === false && (
                <p role="status">该实例已有在途 H3 任务，请选择其他实例。</p>
            )}
            {formalConcurrent && selectedActiveOverlap && (
                <p role="status">所选分镜已在其他在途 H3 批次中，请等待该批次结束或改选其他分镜。</p>
            )}
            {formal && currentModel !== H3_R2V_MODEL && <p role="status">请选择 H3 R2V 模型。</p>}
            {formal && selectedShotIds.length > 0 && !formalReferencesReady && <p role="status">H3 48G 需要为每个镜头保存一张参考图，请在分镜卡片的「添加参考图」中上传并保存。</p>}
            {formal && (
                <div className="my-2 flex flex-wrap items-center gap-2 text-xs text-slate-200">
                    <label className="flex flex-wrap items-center gap-2">
                        镜头时长
                        <select aria-label="H3 48G 时长" className="rounded bg-slate-800 px-2 py-1" value={formalDurationMode}
                            onChange={event => setFormalDurationMode(
                                event.target.value === "5" ? "5" : event.target.value === "15" ? "15" : "shot")}
                            disabled={submitting || formalPending || (!formalConcurrent && isBatchActive)}>
                            <option value="shot">跟随各分镜（自动匹配 5/15 秒）</option>
                            {FORMAL_DURATIONS.map(duration => (
                                <option key={duration} value={String(duration)}>全部 {duration} 秒</option>
                            ))}
                        </select>
                    </label>
                    {selectedShots.length > 0 && (
                        <span role="status" className="text-slate-400">
                            成片合计 <strong className="text-emerald-300">{selectedFormalTotalDuration} 秒</strong>
                            {selectedShots.length > 1 ? `（${selectedShots.map(shot => selectedFormalDurations.get(shot.id)).join(" + ")}）` : ""}
                            ；H3 48G 仅支持单镜 5 或 15 秒，分镜设置不足 15 秒时按 5 秒生成
                        </span>
                    )}
                </div>
            )}

            {formal && selectedShots.length > 0 && (
                <section aria-label="H3 48G 生成预检" data-testid="formal-preview" className="my-2 rounded-lg border border-slate-700/60 bg-slate-950/40 p-2.5 text-xs text-slate-300">
                    {previewLoading && <p role="status">正在核验生成计划…</p>}
                    {!previewLoading && formalPreview && (
                        <>
                            <div className="flex flex-wrap items-center gap-2">
                                <strong className="text-slate-100">生成计划</strong>
                                <span>{formalPreview.selected_shot_count} 镜 · 本次 {formalPreview.selected_duration_sec} 秒</span>
                                <span>本次生成 {formalPreview.selected_generate_count} 镜，复用 {formalPreview.selected_reuse_count} 镜</span>
                                <span>全片 {formalPreview.all_shots_count} 镜 · {formalPreview.all_shots_duration_sec} 秒</span>
                                <span className={formalPreview.can_submit ? "text-emerald-300" : "text-rose-300"}>
                                    {formalPreview.can_submit ? "可提交" : "存在阻塞项"}
                                </span>
                            </div>
                            <ul className="mt-1.5 space-y-1">
                                {formalPreview.items.map(item => (
                                    <li key={item.frame_id} className="flex flex-wrap items-center gap-2">
                                        <span className="font-mono text-slate-400">{item.frame_id}</span>
                                        <span>{item.duration} 秒 · {item.resolution}</span>
                                        <span>参考图 {item.reference_count} 张</span>
                                        <span className={item.status === "blocked" ? "text-rose-300" : "text-emerald-300"}>
                                            {item.status === "blocked" ? "待处理"
                                                : item.status === "reused" ? "复用已完成结果"
                                                : item.reuse_evidence === "missing" ? "待人工选择（保留旧版或重拍）"
                                                : item.reusable && item.regenerate ? "重拍（保留旧候选）" : "可生成"}
                                        </span>
                                        {item.reusable && item.reuse_task_id && item.status !== "blocked" && (
                                            <button
                                                type="button"
                                                onClick={() => setRegenerateFrameIds(previous => {
                                                    const next = new Set(previous);
                                                    if (next.has(item.frame_id)) next.delete(item.frame_id);
                                                    else next.add(item.frame_id);
                                                    return next;
                                                })}
                                                disabled={submitting || formalPending}
                                                className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-200 hover:bg-slate-700 disabled:opacity-50"
                                            >
                                                {item.regenerate ? "取消重拍" : "重拍"}
                                            </button>
                                        )}
                                        {item.status === "reused" && item.reuse_task_id && (
                                            <span className="text-slate-500">原任务 {item.reuse_task_id}</span>
                                        )}
                                        {item.reasons.map(reason => (
                                            <span key={reason.code} className="text-amber-300">{reason.message}</span>
                                        ))}
                                        {(item.warnings ?? []).map(warning => (
                                            <span key={warning.code} className="text-amber-300">{warning.message}</span>
                                        ))}
                                    </li>
                                ))}
                            </ul>
                            {formalPreview.blocking_reasons.length > 0 && (
                                <p className="mt-1.5 text-rose-300" role="alert">
                                    {formalPreview.blocking_reasons.map(reason => reason.message).join("；")}
                                </p>
                            )}
                            <p className="mt-1.5 text-slate-400">{formalPreview.billing.note}</p>
                        </>
                    )}
                    {!previewLoading && !formalPreview && (
                        <p role="status">生成预检暂不可用，提交时仍会校验。</p>
                    )}
                </section>
            )}

            {/* Active Batch Progress Cards (one per in-flight batch) */}
            {activeBatches.filter(batch => batchInProgress(batch, staging, batchTracked(batch))).map(batch => (
                <div key={batch.batch_id} className="my-2 p-2.5 rounded-lg bg-emerald-950/40 border border-emerald-500/40 flex items-center justify-between text-xs text-emerald-200 animate-pulse">
                    <div className="flex items-center gap-2">
                        <Loader2 className="w-4 h-4 animate-spin text-emerald-400" />
                        <span><strong>{batch.status === "queued" ? "批次排队中:" : "批次状态:"}</strong> {batch.current_step}</span>
                    </div>
                    <div className="font-mono font-medium">
                        进度: {batch.completed_count ?? 0} / {batch.total_count ?? 0}
                    </div>
                </div>
            ))}

            {activeBatches.map(batch => {
                const manualReleaseAvailable = Boolean(formal && batch.instance_id
                    && ["warm", "release_unconfirmed", "release_failed"].includes(batch.release_status ?? ""));
                const manualReleaseButton = manualReleaseAvailable ? (
                    <button
                        type="button"
                        onClick={() => void handleManualRelease(batch)}
                        disabled={manualReleaseBatchId !== null}
                        className="ml-2 inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium text-rose-200 bg-rose-950/50 hover:bg-rose-900/70 border border-rose-500/30 rounded disabled:opacity-50"
                        title="向仙宫云发送一次 GPU 释放请求，并核实关机状态"
                    >
                        {manualReleaseBatchId === batch.batch_id
                            ? <Loader2 className="w-3 h-3 animate-spin" />
                            : <Power className="w-3 h-3" />}
                        {batch.release_status === "warm" ? "立即释放 GPU" : "手动释放 GPU"}
                    </button>
                ) : null;
                if (["releasing", "release_requested", "release_pending"].includes(batch.release_status ?? "")) {
                    return <p key={`${batch.batch_id}-release`} role="status">正在核实仙宫云 GPU 释放状态…</p>;
                }
                if (batch.release_status === "warm") {
                    return (
                        <p key={`${batch.batch_id}-warm`} role="status">
                            实例保温复用中{batch.warm_until ? `（约 ${Math.max(1, Math.ceil((batch.warm_until - Date.now() / 1000) / 60))} 分钟内继续提交可直接复用）` : ""}，超时自动释放 GPU。{manualReleaseButton}
                        </p>
                    );
                }
                if (batch.release_status === "released") {
                    return <p key={`${batch.batch_id}-released`} role="status">已确认仙宫云 GPU 释放。</p>;
                }
                if (batch.release_status === "release_failed" || batch.release_status === "release_unconfirmed") {
                    return (
                        <p key={`${batch.batch_id}-unconfirmed`} role="status">
                            未能确认仙宫云 GPU 释放，可手动重试或到仙宫云控制台检查。{manualReleaseButton}
                        </p>
                    );
                }
                return null;
            })}

            {/* Selection & Batch Action Row */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-2 text-xs">
                <div className="flex items-center gap-2">
                    <span className="text-slate-300">
                        已选分镜: <strong className={selectedShotIds.length > limit ? "text-rose-400" : "text-emerald-400"}>
                            {selectedShotIds.length}
                        </strong> / {limit}
                    </span>
                    <button
                        type="button"
                        onClick={() => onSelectAllShots(limit)}
                        className="px-2 py-1 text-slate-300 bg-slate-800 hover:bg-slate-700 rounded transition-colors"
                    >
                        选择待生成 (前{limit}镜)
                    </button>
                    {selectedShotIds.length > 0 && (
                        <button
                            type="button"
                            onClick={onClearSelection}
                            className="px-2 py-1 text-slate-400 hover:text-slate-200 transition-colors"
                        >
                            清空
                        </button>
                    )}
                    {selectedShotIds.length > limit && (
                        <span className="text-rose-400 font-medium">
                            (单批次最多 {limit} 个)
                        </span>
                    )}
                </div>

                <div className="flex items-center gap-3">
                    <label className="flex items-center gap-1.5 cursor-pointer text-slate-300 select-none">
                        <input
                            type="checkbox"
                            checked={restricted || autoShutdown}
                            disabled={restricted}
                            onChange={(e) => setAutoShutdown(e.target.checked)}
                            className="rounded border-slate-700 text-emerald-500 focus:ring-emerald-400/50 bg-slate-800"
                        />
                        <span>{formal && (capability?.warm_idle_sec ?? 0) > 0
                            ? `生成后实例保温复用，超时自动关机释放（${Math.max(1, Math.round((capability?.warm_idle_sec ?? 0) / 60))} 分钟）`
                            : "生成后自动关机释放算力 (防扣费)"}</span>
                    </label>

                    <button
                        type="button"
                        onClick={handleBatchGenerate}
                        title={blockedReason}
                        disabled={!canSubmit}
                        className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg font-medium text-slate-900 bg-emerald-400 hover:bg-emerald-300 disabled:bg-slate-700 disabled:text-slate-500 transition-all shadow-md"
                    >
                        {submitting ? (
                            <>
                                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                正在加入队列...
                            </>
                        ) : (
                            <>
                                <Play className="w-3.5 h-3.5 fill-current" />
                                {provisionRequired ? "创建实例并提交 H3 48G 批次" : formal ? "提交 H3 48G 批次" : staging ? "提交 H3 预发布批次" : "启动服务器并批量生成"} ({selectedShotIds.length}/{limit})
                            </>
                        )}
                    </button>
                </div>
            </div>
        </div>
    );
}
