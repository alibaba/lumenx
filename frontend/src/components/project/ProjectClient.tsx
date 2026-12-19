"use client";

import { useEffect, useState, useMemo } from "react";
import { Palette, Layout, Film, BookOpen, Users, Video, Settings, Key, MessageSquareCode, Clapperboard, ListChecks } from "lucide-react";
import { useTranslations } from "next-intl";
import { projectReadFailureKey, useProjectStore } from "@/store/projectStore";
import { usePlatformStore } from "@/store/platformStore";
import PipelineSidebar from "@/components/layout/PipelineSidebar";
import EpisodeMiniList from "@/components/layout/EpisodeMiniList";
import type { BreadcrumbSegment } from "@/components/layout/BreadcrumbBar";
// PropertiesPanel removed in R2V v2 — chrome is owned per-step now.
// ScriptProcessor right rail will become "Previously on..."; other steps
// have their own SidePanelHeader-driven side columns.
import ScriptProcessor from "@/components/modules/ScriptProcessor";
import Cast from "@/components/modules/Cast";
import VideoGenerator from "@/components/modules/VideoGenerator";
import VideoAssembly from "@/components/modules/VideoAssembly";
import { mergeVideoDisplayState } from "@/lib/mergeFreshness";
import { getRuntimeEnvironment } from "@/lib/runtimeEnvironment";
import { persistenceFailure, type PersistenceFailure } from "@/lib/persistenceFeedback";
import { scriptDraftKey, useScriptDraftStore } from "@/store/scriptDraftStore";
import ConsistencyVault from "@/components/modules/ConsistencyVault";
import ArtDirection from "@/components/modules/ArtDirection";
import StoryboardComposer from "@/components/modules/StoryboardComposer";
import ModelSettingsModal from "@/components/common/ModelSettingsModal";
import EnvConfigDialog from "@/components/project/EnvConfigDialog";
import PromptConfigModal from "@/components/project/PromptConfigModal";
import ProjectTaskCenter from "@/components/project/ProjectTaskCenter";
import StoryboardR2V from "@/components/modules/StoryboardR2V";
import EntityConfirmModal from "@/components/modules/EntityConfirmModal";
import dynamic from "next/dynamic";

const CreativeCanvas = dynamic(() => import("@/components/canvas/CreativeCanvas"), { ssr: false });

// PR-3m · Steps 7-9 (Voice / Final Mix / Export) deprecated. Their
// functionality moved into:
//   - Voice  → Cast voice binding + Storyboard DialogueAudioRow (PR-3g-3j)
//   - Mix    → Assembly Mix phase tab (PR-3k)
//   - Export → Assembly Export phase tab (PR-3k)
// Both legacy and unified projects now share the 6-step shape.
const LEGACY_STEPS = [
    { id: "script", labelKey: "stepScript", defaultLabel: "Script", icon: BookOpen },
    { id: "art_direction", labelKey: "stepArtDirection", defaultLabel: "Art Direction", icon: Palette },
    { id: "assets", labelKey: "stepAssets", defaultLabel: "Assets", icon: Users },
    { id: "storyboard", labelKey: "stepStoryboard", defaultLabel: "Storyboard", icon: Layout },
    { id: "motion", labelKey: "stepMotion", defaultLabel: "Motion", icon: Video },
    { id: "assembly", labelKey: "stepAssembly", defaultLabel: "Assembly", icon: Film },
] as const;

// PR-3f (r2v-workflow-v3) — Unified workflow: 5 steps including Cast.
// Per-shot tabMode toggle (t2i_i2v vs direct_r2v) inside Storyboard
// replaces the project-level i2v_legacy / r2v split. Backend enum
// value remains "r2v" for backward compat — UI normalizes to "Unified".
// Legacy `assets` step is dropped — Cast supersedes ConsistencyVault
// for unified projects (ConsistencyVault stays only for legacy workflow).
const UNIFIED_STEPS = [
    { id: "script", labelKey: "stepScript", defaultLabel: "Script", icon: BookOpen },
    { id: "art_direction", labelKey: "stepArtDirection", defaultLabel: "Art Direction", icon: Palette },
    { id: "cast", labelKey: "stepCast", defaultLabel: "Cast", icon: Users },
    { id: "storyboard_r2v", labelKey: "stepStoryboard", defaultLabel: "Storyboard", icon: Clapperboard },
    { id: "assembly", labelKey: "stepAssembly", defaultLabel: "Assembly", icon: Film },
] as const;

export default function ProjectClient({ id, breadcrumbSegments, initialStep = "script" }: {
    id: string; breadcrumbSegments?: BreadcrumbSegment[]; initialStep?: string;
}) {
    const [requestedStep, setActiveStep] = useState(initialStep);
    const [modelSettingsOpen, setModelSettingsOpen] = useState(false);
    const platformUser = usePlatformStore((state) => state.user);
    const [envDialogOpen, setEnvDialogOpen] = useState(false);
    const [promptConfigOpen, setPromptConfigOpen] = useState(false);
    const [taskCenterOpen, setTaskCenterOpen] = useState(false);
    const t = useTranslations("project");
    const tp = useTranslations("pipeline");

    const selectProject = useProjectStore((state) => state.selectProject);
    const currentProject = useProjectStore((state) => state.currentProject);
    const readFailed = useProjectStore(state => {
        // The access gate keeps children mounted while clearing the environment.
        const environment = getRuntimeEnvironment();
        return environment ? !!state.runningOps[projectReadFailureKey(id, environment.key)] : false;
    });

    // R2V v2 Phase 6 — content_mode lives on the parent series; fetch on
    // mount when project has series_id, default to "scripted" otherwise.
    const [seriesContentMode, setSeriesContentMode] = useState<"scripted" | "freeform">("scripted");
    useEffect(() => {
        const sid = currentProject?.series_id;
        const projectId = currentProject?.id;
        if (!sid || !projectId || readFailed || currentProject?.sharedAssetsNeedRefresh) {
            setSeriesContentMode("scripted");
            return;
        }
        let cancelled = false;
        import("@/lib/api").then(({ api }) => api.getSeries(sid))
            .then(s => {
                const accepted = useProjectStore.getState().applySeriesReadSnapshot(projectId, sid, s);
                if (!cancelled) setSeriesContentMode(accepted && s?.content_mode === "freeform" ? "freeform" : "scripted");
            })
            .catch(() => { if (!cancelled) setSeriesContentMode("scripted"); });
        return () => { cancelled = true; };
    }, [currentProject?.id, currentProject?.series_id, currentProject?.read_versions?.series?.revision, currentProject?.sharedAssetsNeedRefresh, readFailed]);

    const steps = useMemo(() => {
        // PR-3f routing: backend enum "r2v" → unified workbench (5 steps).
        // Anything else (i2v_legacy, missing) → legacy 9-step path. Old
        // projects without workflow_mode default to legacy for backward
        // compat (spec §3.2).
        let stepDefs: ReadonlyArray<{ id: string; labelKey: string; defaultLabel: string; icon: any }>;
        if (currentProject?.workflow_mode !== "r2v") {
            stepDefs = LEGACY_STEPS;
        } else if (seriesContentMode === "freeform") {
            // Phase 6 — freeform mode: skip Script step, episodes start at Style
            stepDefs = UNIFIED_STEPS.filter(s => s.id !== "script");
        } else {
            stepDefs = UNIFIED_STEPS;
        }

        const base = stepDefs.map((s, i) => {
            let localizedName = s.defaultLabel;
            try {
                localizedName = tp(s.labelKey as any) || s.defaultLabel;
            } catch {
                localizedName = s.defaultLabel;
            }
            return {
                id: s.id,
                icon: s.icon,
                label: `${i + 1}. ${localizedName}`,
            };
        });

        // Per-step stage status (conservative signals from project state —
        // NOT wizard done-checks; see storyboard-r2v-unified mock). Script
        // has no field on the episode, so it stays status-less (honest —
        // don't fabricate a "done" we can't verify). Assembly is soft-gated
        // (lock + label) when there are no shots yet, but stays CLICKABLE
        // (no navigation behavior change).
        const frames = currentProject?.frames ?? [];
        const chars = currentProject?.characters ?? [];
        const bound = chars.filter(c => c.voice_id).length;
        const frameCount = frames.length;
        const hasArt = !!currentProject?.art_direction;
        const mergeDisplay = mergeVideoDisplayState(currentProject, getRuntimeEnvironment()?.key ?? "");
        const statusFor = (id: string): { status?: "ready" | "warn" | "idle" | "gated"; statusLabel?: string } => {
            switch (id) {
                case "art_direction":
                    return hasArt ? { status: "ready", statusLabel: tp("railArtReady") } : { status: "idle" };
                case "cast":
                    return chars.length > 0
                        ? (bound > 0
                            ? { status: "ready", statusLabel: tp("railCastBound", { n: chars.length, m: bound }) }
                            : { status: "ready", statusLabel: tp("railCast", { n: chars.length }) })
                        : { status: "idle" };
                case "storyboard_r2v":
                case "storyboard":
                    return frameCount > 0 ? { status: "ready", statusLabel: tp("railShots", { n: frameCount }) } : { status: "idle" };
                case "assembly":
                    if (mergeDisplay.kind === "current") return { status: "ready", statusLabel: tp("railAssembled") };
                    if (mergeDisplay.kind === "stale") return { status: "warn", statusLabel: tp("railMergedStale") };
                    if (mergeDisplay.kind === "unknown") return { status: "warn", statusLabel: tp("railMergedUnknown") };
                    return frameCount > 0 ? { status: "ready", statusLabel: tp("railAssemblyReady") } : { status: "gated", statusLabel: tp("railAssemblyGated") };
                default:
                    return {};
            }
        };
        return base.map(s => ({ ...s, ...statusFor(s.id) }));
    }, [currentProject, seriesContentMode, tp]);

    // Keep the route's intent while the target project/series is loading, then
    // expose only steps that its workflow actually supports.
    const activeStep = steps.some(step => step.id === requestedStep) ? requestedStep : steps[0].id;
    useEffect(() => {
        setActiveStep(initialStep);
    }, [id, initialStep]);

    const handleBackToHome = () => {
        window.location.hash = '';
    };

    // Cross-module step navigation event (used by intra-module
    // affordances like Storyboard's "画风" pill that wants to jump
    // to Art Direction without prop-drilling setActiveStep into
    // every leaf component).
    useEffect(() => {
        const handler = (e: Event) => {
            const detail = (e as CustomEvent<string>).detail;
            if (typeof detail !== "string") return;
            if (steps.some((s) => s.id === detail)) {
                setActiveStep(detail);
            }
        };
        document.addEventListener("lumenx:navigateStep", handler);
        return () => document.removeEventListener("lumenx:navigateStep", handler);
    }, [steps]);

    useEffect(() => {
        selectProject(id);
    }, [id, selectProject]);

    if (!currentProject || currentProject.id !== id) {
        return (
            <div className="flex items-center justify-center h-screen bg-background">
                <div className="text-center">
                    <p className="text-text-secondary mb-4">{t("notFound")}</p>
                    <button
                        onClick={handleBackToHome}
                        className="text-primary hover:underline"
                    >
                        {t("backToList")}
                    </button>
                </div>
            </div>
        );
    }

    const segments = breadcrumbSegments || [{ label: "影伴", hash: "#/workspace" }, { label: currentProject.title }];

    const settingsActions = (
        <>
            <button
                onClick={() => setTaskCenterOpen(true)}
                className="p-2 hover:bg-hover-bg rounded-lg transition-colors group"
                title={t("taskCenterTitle")}
                aria-label={t("taskCenterTitle")}
            >
                <ListChecks size={16} className="text-text-secondary group-hover:text-primary transition-colors" />
            </button>
            {!platformUser && (
                <button
                    onClick={() => setEnvDialogOpen(true)}
                    className="p-2 hover:bg-hover-bg rounded-lg transition-colors group"
                    title={t("apiKeyConfig")}
                >
                    <Key size={16} className="text-text-secondary group-hover:text-green-400 transition-colors" />
                </button>
            )}
            <button
                onClick={() => setPromptConfigOpen(true)}
                className="p-2 hover:bg-hover-bg rounded-lg transition-colors group"
                title="Prompt Configuration"
            >
                <MessageSquareCode size={16} className="text-text-secondary group-hover:text-purple-400 transition-colors" />
            </button>
            <button
                onClick={() => setModelSettingsOpen(true)}
                className="p-2 hover:bg-hover-bg rounded-lg transition-colors group"
                title="Model Settings"
            >
                <Settings size={16} className="text-text-secondary group-hover:text-foreground transition-colors" />
            </button>
        </>
    );

    return (
        <main className="flex h-screen w-screen bg-background overflow-hidden relative">
            {/* Background Canvas */}
            <div className="absolute inset-0 z-0 pointer-events-auto">
                <CreativeCanvas />
            </div>

            {/* Left Sidebar — unified PipelineSidebar with integrated breadcrumb */}
            <div className="relative z-20 h-full flex flex-col overflow-hidden">
                <PipelineSidebar
                    activeStep={activeStep}
                    onStepChange={setActiveStep}
                    steps={steps}
                    projectLabel={currentProject.title}
                    projectSubLabel={currentProject.episode_number ? `EP.${String(currentProject.episode_number).padStart(2, "0")}` : undefined}
                    breadcrumbSegments={segments}
                    headerActions={settingsActions}
                    topSlot={
                        currentProject?.series_id ? (
                            <EpisodeMiniList
                                seriesId={currentProject.series_id}
                                currentProjectId={id}
                                activeStep={activeStep}
                            />
                        ) : null
                    }
                />
            </div>

            {/* Model Settings Modal */}
            <ModelSettingsModal
                isOpen={modelSettingsOpen}
                onClose={() => setModelSettingsOpen(false)}
            />

            {/* Prompt Config Modal */}
            <PromptConfigModal
                isOpen={promptConfigOpen}
                onClose={() => setPromptConfigOpen(false)}
            />

            {/* Project Task Center */}
            <ProjectTaskCenter
                projectId={id}
                isOpen={taskCenterOpen}
                onClose={() => setTaskCenterOpen(false)}
            />

            {/* Environment Config Dialog */}
            <EnvConfigDialog
                isOpen={envDialogOpen && !platformUser}
                onClose={() => setEnvDialogOpen(false)}
            />

            {/* Main Content Area — no z-index to avoid trapping fixed modals in a stacking context */}
            <div className="flex-1 flex overflow-hidden relative">
                <div className="flex-1 overflow-hidden relative">
                    {/* Global Atelier atmosphere — shared across every step so the
                        pipeline reads as one surface (bloom + grain, pointer-events
                        none, content sits above on z-10). */}
                    <div className="atelier-page-bloom" aria-hidden="true" />
                    <div className="atelier-page-grain" aria-hidden="true" />
                    <div className="relative z-10 h-full flex flex-col overflow-hidden">
                        {(readFailed || currentProject.sharedAssetsNeedRefresh) && (
                            <div role="alert" className="shrink-0 flex items-center justify-between gap-3 border-b border-amber-500/20 bg-amber-500/10 px-5 py-2 text-sm text-amber-200">
                                <span>{t('readUnconfirmed')}</span>
                                <button className="shrink-0 underline" onClick={() => selectProject(id)}>{t('readAgain')}</button>
                            </div>
                        )}
                        {activeStep === "script" && <ScriptProcessor />}
                        {activeStep === "art_direction" && <ArtDirection />}
                        {activeStep === "cast" && <Cast />}
                        {activeStep === "assets" && <ConsistencyVault />}  {/* legacy i2v only */}
                        {activeStep === "storyboard" && <StoryboardComposer key={currentProject?.id} />}
                        {activeStep === "storyboard_r2v" && <StoryboardR2V key={currentProject?.id} />}
                        {activeStep === "motion" && <VideoGenerator />}
                        {activeStep === "assembly" && <VideoAssembly />}
                    </div>
                </div>
            </div>

            <EntityExtractionConfirm />
        </main>
    );
}

function EntityExtractionConfirm() {
    const ts = useTranslations("script");
    const tPersistence = useTranslations("persistence");
    const pendingExtraction = useProjectStore((s) => s.pendingExtraction);
    const owner = useProjectStore((s) => s.pendingExtractionOwner);
    const currentProject = useProjectStore((s) => s.currentProject);
    const confirmExtraction = useProjectStore((s) => s.confirmExtraction);
    const discardExtraction = useProjectStore((s) => s.discardExtraction);
    const [failure, setFailure] = useState<{ sessionId: string; kind: PersistenceFailure } | null>(null);
    const [isConfirming, setIsConfirming] = useState(false);

    const handleConfirm = async () => {
        if (isConfirming) return;
        setIsConfirming(true);
        try {
            const acknowledged = await confirmExtraction();
            const environment = getRuntimeEnvironment();
            if (!owner) {
                discardExtraction();
                return;
            }
            if (!acknowledged || environment?.key !== owner.environment || environment.generation !== owner.generation) return;
            const refreshed = useProjectStore.getState().currentProject;
            if (refreshed?.id !== owner.projectId) return;
            useScriptDraftStore.getState().acknowledgeExtraction(
                scriptDraftKey(owner.projectId), owner.projectId, owner.revision, acknowledged.originalText, acknowledged.revision,
            );
            if (useProjectStore.getState().pendingExtractionOwner) return;
            if (refreshed?.series_id) {
                document.dispatchEvent(new CustomEvent("lumenx:openReconcile"));
            }
        } catch (error) {
            if (!owner || useProjectStore.getState().pendingExtractionOwner !== owner) return;
            const environment = getRuntimeEnvironment();
            if (environment?.key !== owner.environment || environment.generation !== owner.generation) return;
            const kind = persistenceFailure(error);
            setFailure({ sessionId: owner.sessionId, kind });
            if (kind === 'conflict') useScriptDraftStore.getState().markConflict(scriptDraftKey(owner.projectId));
            const { toast } = await import("@/store/toastStore");
            toast.error(ts("analysisFailedShort"));
        } finally {
            setIsConfirming(false);
        }
    };

    const handleDiscard = () => {
        if (isConfirming) return;
        discardExtraction();
        import("@/store/toastStore").then(({ toast }) => toast.info(ts("extractionDiscarded")));
    };

    return (
        <EntityConfirmModal
            isOpen={!!pendingExtraction}
            preview={pendingExtraction}
            currentCounts={{
                characters: currentProject?.characters?.length ?? 0,
                scenes: currentProject?.scenes?.length ?? 0,
                props: currentProject?.props?.length ?? 0,
            }}
            onConfirm={handleConfirm}
            onDiscard={handleDiscard}
            isConfirming={isConfirming}
            error={failure && failure.sessionId === owner?.sessionId ? tPersistence(failure.kind) : undefined}
            discardLabel={failure?.sessionId === owner?.sessionId && failure?.kind === 'conflict' ? ts('extractionReviewDraft') : undefined}
        />
    );
}
