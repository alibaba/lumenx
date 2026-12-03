"use client";

import { useState, useEffect, useRef, useId } from "react";
import { motion } from "framer-motion";
import {
  Plus, RefreshCw, Library, FileUp, X, ChevronDown, FileText,
  Zap, Film, Sparkles, Search, Clock, MoreVertical, Gamepad2,
} from "lucide-react";
import { useProjectStore, Project, resetProjectStoreForUserSwitch } from "@/store/projectStore";
import { resetAtelierStoreForUserSwitch } from "@/store/atelierStore";
import { toast } from "@/store/toastStore";
import { useOnline } from "@/lib/useOnline";
import { rovingKeyDown } from "@/lib/a11y";
import ProjectCard, { deriveStatus, deriveCover, type DerivedStatus } from "@/components/project/ProjectCard";
import CreateProjectDialog from "@/components/project/CreateProjectDialog";
import CreativeCanvas from "@/components/canvas/CreativeCanvas";
import AppShell from "@/components/layout/AppShell";
import type { GlobalTab } from "@/components/layout/GlobalSidebar";
import dynamic from "next/dynamic";
import { api } from "@/lib/api";
import { clearPlatformToken, getPlatformToken, platformApi } from "@/lib/platformApi";
import { usePlatformStore } from "@/store/platformStore";
import { getRuntimeEnvironment, requireActiveRuntimeEnvironment, subscribeRuntimeEnvironment, RuntimeEnvironmentError } from "@/lib/runtimeEnvironment";
import { useTranslations } from "next-intl";
import TauriMenuListener from "@/components/layout/TauriMenuListener";

const ProjectClient = dynamic(() => import("@/components/project/ProjectClient"), { ssr: false });
const SeriesDetailPage = dynamic(() => import("@/components/series/SeriesDetailPage"), { ssr: false });
const ImportFileDialog = dynamic(() => import("@/components/series/ImportFileDialog"), { ssr: false });
const ProjectPackageImportDialog = dynamic(() => import("@/components/project/ProjectPackageImportDialog"), { ssr: false });
const WorkspaceSettings = dynamic(() => import("@/components/settings/WorkspaceSettings"), { ssr: false });
const AssetLibraryPage = dynamic(() => import("@/components/library/AssetLibraryPage"), { ssr: false });
const PlaygroundPage = dynamic(() => import("@/components/modules/playground/PlaygroundPage"), { ssr: false });
const ScriptEditorShell = dynamic(() => import("@/components/modules/ScriptEditor/ScriptEditorShell"), { ssr: false });
const AtelierShell = dynamic(() => import("@/components/atelier/v3/AtelierShell"), { ssr: false });
const PlatformPortal = dynamic(() => import("@/components/platform/PlatformPortal"), { ssr: false });
const AdminConsole = dynamic(() => import("@/components/platform/AdminConsole"), { ssr: false });
const AuthModal = dynamic(() => import("@/components/auth/AuthModal"), { ssr: false });

type CreatedSeriesReceipt = { id: string; revision: number; title: string };

const seriesCreateRuntime = {
  inFlight: false,
  receipt: null as CreatedSeriesReceipt | null,
  operation: 0,
  listeners: new Set<() => void>(),
};

function emitSeriesCreateRuntime() {
  seriesCreateRuntime.listeners.forEach(listener => listener());
}

function subscribeSeriesCreateRuntime(listener: () => void) {
  seriesCreateRuntime.listeners.add(listener);
  return () => {
    seriesCreateRuntime.listeners.delete(listener);
  };
}

function beginSeriesCreateOperation() {
  seriesCreateRuntime.operation += 1;
  seriesCreateRuntime.inFlight = true;
  emitSeriesCreateRuntime();
  return seriesCreateRuntime.operation;
}

function finishSeriesCreateOperation(operation: number) {
  if (seriesCreateRuntime.operation !== operation) return;
  seriesCreateRuntime.inFlight = false;
  emitSeriesCreateRuntime();
}

function setSeriesCreateReceipt(receipt: CreatedSeriesReceipt | null) {
  seriesCreateRuntime.receipt = receipt;
  emitSeriesCreateRuntime();
}

function observeCreatedSeriesReceipt(receipt: CreatedSeriesReceipt) {
  const environment = requireActiveRuntimeEnvironment().key;
  useProjectStore.setState(state => {
    const previous = state.readWatermarks[environment];
    const previousSeries = previous?.series ?? {};
    const seriesRevision = Math.max(previousSeries[receipt.id] ?? 0, receipt.revision);
    return {
      readWatermarks: {
        ...state.readWatermarks,
        [environment]: {
          library: previous?.library,
          project: previous?.project,
          series: { ...previousSeries, [receipt.id]: seriesRevision },
        },
      },
    };
  });
}

function parseCreatedSeriesReceipt(value: unknown): CreatedSeriesReceipt {
  const raw = value as Partial<CreatedSeriesReceipt> | null;
  if (!raw || typeof raw.id !== "string" || !raw.id.trim()
    || typeof raw.title !== "string"
    || typeof raw.revision !== "number" || !Number.isSafeInteger(raw.revision) || raw.revision < 0) {
    throw new Error("Invalid created series acknowledgement");
  }
  return { id: raw.id, revision: raw.revision, title: raw.title };
}

// ── Create Series Dialog ──
function CreateSeriesDialog({ isOpen, onClose }: { isOpen: boolean; onClose: () => void }) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [workflowMode, setWorkflowMode] = useState<"r2v" | "i2v_legacy">("r2v");
  // R2V v2 Phase 6 — content_mode (scripted | freeform)
  const [contentMode, setContentMode] = useState<"scripted" | "freeform">("scripted");
  // PR-3e — default per-shot generation mode (r2v=节奏优先 / i2v=画面优先)
  const [defaultGenerationMode, setDefaultGenerationMode] = useState<"r2v" | "i2v">("r2v");
  // Content production mode: 'linear' (普通剧) vs 'interactive' (互动剧/影游)
  const [productionMode, setProductionMode] = useState<"linear" | "interactive">("linear");
  const [isCreating, setIsCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [runtimeVersion, setRuntimeVersion] = useState(0);
  const fetchSeriesList = useProjectStore((state) => state.fetchSeriesList);
  const t = useTranslations("workspace");
  const tc = useTranslations("common");
  const tp = useTranslations("project");

  // a11y — dialog labelling + focus management
  const dialogRef = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const onCloseRef = useRef(onClose);
  const sessionRef = useRef(0);
  const openRef = useRef(isOpen);
  const mountedRef = useRef(false);
  onCloseRef.current = onClose;
  openRef.current = isOpen;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      sessionRef.current += 1;
    };
  }, []);

  useEffect(() => {
    if (!isOpen) return;
    try {
      const stored = window.sessionStorage.getItem("active_commercial_task");
      if (stored) {
        const task = JSON.parse(stored);
        if (task.demand_type === "interactive_game" || task.category?.includes("互动")) {
          setProductionMode("interactive");
        }
      }
    } catch {
      // ignore
    }
  }, [isOpen]);

  useEffect(() => {
    sessionRef.current += 1;
    setIsCreating(false);
    setCreateError(isOpen && seriesCreateRuntime.receipt && !seriesCreateRuntime.inFlight ? t("toastProjectsSyncFailed") : null);
  }, [isOpen, t]);

  useEffect(() => {
    if (isOpen && seriesCreateRuntime.receipt && !seriesCreateRuntime.inFlight) {
      setCreateError(t("toastProjectsSyncFailed"));
    }
  }, [isOpen, runtimeVersion, t]);

  useEffect(() => subscribeSeriesCreateRuntime(() => setRuntimeVersion(version => version + 1)), []);

  const isActiveSession = (token: number) => mountedRef.current && openRef.current && sessionRef.current === token;

  const confirmSeriesReceipt = async (receipt: CreatedSeriesReceipt) => {
    const ok = await fetchSeriesList();
    const confirmed = useProjectStore.getState().seriesList.find(series => series.id === receipt.id);
    if (!ok || !confirmed || confirmed.revision < receipt.revision) {
      throw new Error("Created series readback was not confirmed");
    }
  };

  const resetForm = () => {
    setTitle("");
    setDescription("");
    setProductionMode("linear");
    setWorkflowMode("r2v");
    setContentMode("scripted");
    setDefaultGenerationMode("r2v");
    setCreateError(null);
  };

  const acceptReceipt = (receipt: CreatedSeriesReceipt) => {
    resetForm();
    onCloseRef.current();
    window.location.hash = `#/series/${receipt.id}`;
  };

  const failCreateReadback = (message: string) => {
    setCreateError(message);
    toast.error(message);
  };

  const handleClose = () => {
    sessionRef.current += 1;
    setIsCreating(false);
    setCreateError(null);
    onCloseRef.current();
  };

  const retrySeriesReadback = async () => {
    const receipt = seriesCreateRuntime.receipt;
    if (!receipt || seriesCreateRuntime.inFlight) return;
    const session = sessionRef.current;
    const operation = beginSeriesCreateOperation();
    setIsCreating(true);
    setCreateError(null);
    try {
      await confirmSeriesReceipt(receipt);
      setSeriesCreateReceipt(null);
      if (!isActiveSession(session)) return;
      acceptReceipt(receipt);
    } catch (error) {
      if (!isActiveSession(session)) return;
      console.error("Failed to confirm created series:", error);
      failCreateReadback(t("toastProjectsSyncFailed"));
    } finally {
      finishSeriesCreateOperation(operation);
      if (isActiveSession(session)) setIsCreating(false);
    }
  };

  useEffect(() => {
    if (!isOpen) return;
    const previouslyFocused = document.activeElement as HTMLElement | null;
    // Move focus into the dialog (the title input is the first field).
    const node = dialogRef.current;
    if (node) {
      const field = node.querySelector<HTMLElement>("input, textarea");
      (field ?? node.querySelector<HTMLElement>("button:not([disabled])"))?.focus();
    }

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        handleClose();
        return;
      }
      if (e.key !== "Tab" || !dialogRef.current) return;
      const focusables = Array.from(
        dialogRef.current.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), textarea, input, select, [tabindex]:not([tabindex="-1"])'
        )
      );
      if (focusables.length === 0) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      const active = document.activeElement;
      if (e.shiftKey) {
        if (active === first || !dialogRef.current.contains(active)) {
          e.preventDefault();
          last.focus();
        }
      } else if (active === last || !dialogRef.current.contains(active)) {
        e.preventDefault();
        first.focus();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      previouslyFocused?.focus?.();
    };
  }, [isOpen]);

  if (!isOpen) return null;

  const handleCreate = async () => {
    if (!title.trim() || seriesCreateRuntime.inFlight || seriesCreateRuntime.receipt) return;
    const session = sessionRef.current;
    const operation = beginSeriesCreateOperation();
    setIsCreating(true);
    setCreateError(null);
    try {
      // Use the v2 createSeriesV2 API directly so we can pass content_mode
      const { api } = await import("@/lib/api");
      const receipt = parseCreatedSeriesReceipt(await api.createSeriesV2(title.trim(), {
        description: description.trim() || undefined,
        workflow_mode: workflowMode,
        content_mode: contentMode,
        default_generation_mode: defaultGenerationMode,
        production_mode: productionMode,
      }));
      observeCreatedSeriesReceipt(receipt);
      setSeriesCreateReceipt(receipt);
      await confirmSeriesReceipt(receipt);
      setSeriesCreateReceipt(null);
      if (!isActiveSession(session)) return;
      acceptReceipt(receipt);
    } catch (error) {
      if (!isActiveSession(session)) return;
      console.error("Failed to create series:", error);
      failCreateReadback(t("toastProjectsSyncFailed"));
    } finally {
      finishSeriesCreateOperation(operation);
      if (isActiveSession(session)) setIsCreating(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-overlay backdrop-blur-sm p-4 sm:p-6 overflow-y-auto" onClick={handleClose}>
      <motion.div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        initial={{ opacity: 0, scale: 0.95 }}
        animate={{ opacity: 1, scale: 1 }}
        className="bg-elevated border border-border rounded-2xl p-6 sm:p-8 w-full max-w-4xl shadow-2xl max-h-[90vh] flex flex-col my-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-4 shrink-0">
          <h2 id={titleId} className="text-2xl font-display font-bold text-foreground">{t("newSeries")}</h2>
          <button onClick={handleClose} aria-label={tc("close")} className="p-2 rounded-lg hover:bg-hover-bg transition-colors">
            <X size={20} className="text-text-secondary" />
          </button>
        </div>

        <div className="space-y-4 flex-1 overflow-y-auto min-h-0 pr-1 -mr-1">
          <div>
            <label className="block text-sm font-medium text-foreground mb-2">{t("seriesTitle")} *</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder={t("seriesTitlePlaceholder")}
              className="glass-input w-full"
            />
          </div>

          {/* Production Mode: Linear vs Interactive */}
          <div>
            <label className="block text-sm font-medium text-foreground mb-2">{tp("productionMode")}</label>
            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => setProductionMode("linear")}
                className={`relative p-4 rounded-xl border-2 text-left transition-all ${
                  productionMode === "linear"
                    ? "border-primary bg-primary/10"
                    : "border-border bg-surface hover:border-text-muted"
                }`}
              >
                <div className="flex items-center gap-2 mb-1.5">
                  <Film size={16} className={productionMode === "linear" ? "text-primary" : "text-text-secondary"} />
                  <span className="font-semibold text-sm text-foreground">{tp("productionLinear")}</span>
                </div>
                <p className="text-xs text-text-secondary leading-relaxed">{tp("productionLinearDesc")}</p>
                {productionMode === "linear" && (
                  <span className="absolute top-2 right-2 text-[0.625rem] font-medium text-primary bg-primary/20 px-1.5 py-0.5 rounded">
                    {tc("recommended")}
                  </span>
                )}
              </button>
              <button
                type="button"
                onClick={() => setProductionMode("interactive")}
                className={`relative p-4 rounded-xl border-2 text-left transition-all ${
                  productionMode === "interactive"
                    ? "border-purple-500 bg-purple-500/10"
                    : "border-border bg-surface hover:border-text-muted"
                }`}
              >
                <div className="flex items-center gap-2 mb-1.5">
                  <Gamepad2 size={16} className={productionMode === "interactive" ? "text-purple-400" : "text-text-secondary"} />
                  <span className="font-semibold text-sm text-foreground">{tp("productionInteractive")}</span>
                </div>
                <p className="text-xs text-text-secondary leading-relaxed">{tp("productionInteractiveDesc")}</p>
                {productionMode === "interactive" && (
                  <span className="absolute top-2 right-2 text-[0.625rem] font-medium text-purple-400 bg-purple-500/20 px-1.5 py-0.5 rounded">
                    分支模式
                  </span>
                )}
              </button>
            </div>
          </div>

          {/* Workflow Mode */}
          <div>
            <label className="block text-sm font-medium text-foreground mb-2">{tp("workflowMode")}</label>
            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => setWorkflowMode("r2v")}
                className={`relative p-4 rounded-xl border-2 text-left transition-all ${
                  workflowMode === "r2v"
                    ? "border-primary bg-primary/10"
                    : "border-border bg-surface hover:border-text-muted"
                }`}
              >
                <div className="flex items-center gap-2 mb-1.5">
                  <Zap size={16} className={workflowMode === "r2v" ? "text-primary" : "text-text-secondary"} />
                  <span className="font-semibold text-sm text-foreground">{tp("workflowR2V")}</span>
                </div>
                <p className="text-xs text-text-secondary leading-relaxed">{tp("workflowR2VDesc")}</p>
                {workflowMode === "r2v" && (
                  <span className="absolute top-2 right-2 text-[0.625rem] font-medium text-primary bg-primary/20 px-1.5 py-0.5 rounded">
                    {tc("recommended")}
                  </span>
                )}
              </button>
              <button
                type="button"
                onClick={() => setWorkflowMode("i2v_legacy")}
                className={`relative p-4 rounded-xl border-2 text-left transition-all ${
                  workflowMode === "i2v_legacy"
                    ? "border-primary bg-primary/10"
                    : "border-border bg-surface hover:border-text-muted"
                }`}
              >
                <div className="flex items-center gap-2 mb-1.5">
                  <Film size={16} className={workflowMode === "i2v_legacy" ? "text-primary" : "text-text-secondary"} />
                  <span className="font-semibold text-sm text-foreground">{tp("workflowI2V")}</span>
                </div>
                <p className="text-xs text-text-secondary leading-relaxed">{tp("workflowI2VDesc")}</p>
              </button>
            </div>
          </div>

          {/* R2V v2 Phase 6 — Content mode picker */}
          <div>
            <label className="block text-sm font-medium text-foreground mb-2">{tp("contentMode")}</label>
            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => setContentMode("scripted")}
                className={`relative p-4 rounded-xl border-2 text-left transition-all ${
                  contentMode === "scripted"
                    ? "border-primary bg-primary/10"
                    : "border-border bg-surface hover:border-text-muted"
                }`}
              >
                <div className="flex items-center gap-2 mb-1.5">
                  <span className="font-semibold text-sm text-foreground">{tp("contentScripted")}</span>
                </div>
                <p className="text-xs text-text-secondary leading-relaxed">{tp("contentScriptedDesc")}</p>
                {contentMode === "scripted" && (
                  <span className="absolute top-2 right-2 text-[0.625rem] font-medium text-primary bg-primary/20 px-1.5 py-0.5 rounded">
                    {tc("recommended")}
                  </span>
                )}
              </button>
              <button
                type="button"
                onClick={() => setContentMode("freeform")}
                className={`relative p-4 rounded-xl border-2 text-left transition-all ${
                  contentMode === "freeform"
                    ? "border-primary bg-primary/10"
                    : "border-border bg-surface hover:border-text-muted"
                }`}
              >
                <div className="flex items-center gap-2 mb-1.5">
                  <span className="font-semibold text-sm text-foreground">{tp("contentFreeform")}</span>
                </div>
                <p className="text-xs text-text-secondary leading-relaxed">{tp("contentFreeformDesc")}</p>
              </button>
            </div>
          </div>

          {/* PR-3e · Visual Control Preference picker — decides new-shot default
              tabMode (r2v=direct_r2v / i2v=t2i_i2v). Series-level setting,
              episodes inherit, shots can override individually. */}
          <div>
            <label className="block text-sm font-medium text-foreground mb-2">{tp("visualControlPref")}</label>
            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => setDefaultGenerationMode("r2v")}
                className={`relative p-4 rounded-xl border-2 text-left transition-all ${
                  defaultGenerationMode === "r2v"
                    ? "border-primary bg-primary/10"
                    : "border-border bg-surface hover:border-text-muted"
                }`}
              >
                <div className="flex items-center gap-2 mb-1.5">
                  <Zap size={16} className={defaultGenerationMode === "r2v" ? "text-primary" : "text-text-secondary"} />
                  <span className="font-semibold text-sm text-foreground">{tp("visualControlR2V")}</span>
                </div>
                <p className="text-xs text-text-secondary leading-relaxed">{tp("visualControlR2VDesc")}</p>
                {defaultGenerationMode === "r2v" && (
                  <span className="absolute top-2 right-2 text-[0.625rem] font-medium text-primary bg-primary/20 px-1.5 py-0.5 rounded">
                    {tc("recommended")}
                  </span>
                )}
              </button>
              <button
                type="button"
                onClick={() => setDefaultGenerationMode("i2v")}
                className={`relative p-4 rounded-xl border-2 text-left transition-all ${
                  defaultGenerationMode === "i2v"
                    ? "border-primary bg-primary/10"
                    : "border-border bg-surface hover:border-text-muted"
                }`}
              >
                <div className="flex items-center gap-2 mb-1.5">
                  <Film size={16} className={defaultGenerationMode === "i2v" ? "text-primary" : "text-text-secondary"} />
                  <span className="font-semibold text-sm text-foreground">{tp("visualControlI2V")}</span>
                </div>
                <p className="text-xs text-text-secondary leading-relaxed">{tp("visualControlI2VDesc")}</p>
              </button>
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-foreground mb-2">{t("description")}</label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder={t("descriptionPlaceholder")}
              rows={4}
              className="glass-input w-full resize-none"
            />
          </div>
          {createError && (
            <div role="alert" className="mt-5 rounded-lg border border-status-failed-border bg-status-failed-bg px-4 py-3 text-sm text-status-failed-fg">
              <p>{createError}</p>
              {seriesCreateRuntime.receipt && (
                <button
                  type="button"
                  onClick={retrySeriesReadback}
                  disabled={isCreating}
                  className="mt-3 glass-button text-xs disabled:opacity-50"
                >
                  {tc("sync")}
                </button>
              )}
            </div>
          )}
        </div>

        <div className="flex gap-3 pt-4 shrink-0 border-t border-border mt-4">
          <button
            onClick={handleClose}
            className="flex-1 glass-button"
          >
            {tc("cancel")}
          </button>
          <button
            onClick={handleCreate}
            disabled={!title.trim() || isCreating || seriesCreateRuntime.inFlight || !!seriesCreateRuntime.receipt}
            className="flex-1 bg-primary hover:bg-primary/90 text-foreground px-6 py-3 rounded-lg font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isCreating ? t("creating") : t("createSeries")}
          </button>
        </div>
      </motion.div>
    </div>
  );
}

// ── New Project Tile (Line B dashed add card) ──
function NewProjectTile({ onClick, episode = false }: { onClick: () => void; episode?: boolean }) {
  const t = useTranslations("workspace");
  return (
    <button
      onClick={onClick}
      className="atelier-new-tile group flex flex-col items-center justify-center gap-3.5 rounded-2xl border-[1.5px] border-dashed border-border bg-transparent cursor-pointer min-h-[240px] text-text-secondary hover:text-foreground hover:border-primary transition-all"
    >
      <span className="w-[54px] h-[54px] rounded-full grid place-items-center bg-surface shadow-sm group-hover:text-primary transition-all">
        <Plus size={24} />
      </span>
      <span className="text-[0.9375rem] font-semibold">{episode ? t("newEpisode") : t("newProject")}</span>
      <span className="font-mono text-[0.59375rem] uppercase tracking-wider text-text-muted">
        {t("fromScript") || "从脚本开始"}
      </span>
    </button>
  );
}

// localStorage key for the workspace gallery/list view preference.
const WS_VIEW_KEY = "lumenx_workspace_view";

// deriveCover is imported from ProjectCard (single source of truth).

// ── Project Row (Line B list-view item) ──
function ProjectRow({ project, crumb }: { project: Project; crumb: string }) {
  const t = useTranslations("project");
  const cover = deriveCover(project);
  const status = deriveStatus(project);
  const frameCount = project.frames?.length || 0;
  const sceneCount = project.scenes?.length || 0;

  const open = () => { window.location.hash = `#/project/${project.id}`; };

  const badge = {
    completed: { label: t("statusCompleted"), cls: "text-status-completed-fg bg-status-completed-bg border-status-completed-border" },
    processing: { label: t("statusProcessing"), cls: "text-status-processing-fg bg-status-processing-bg border-status-processing-border" },
    pending: { label: t("statusDraft"), cls: "text-status-pending-fg bg-status-pending-bg border-status-pending-border" },
  }[status];

  return (
    <div
      onClick={open}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        // Only activate from the row itself — nested controls (⋯) handle their own keys.
        if (e.target !== e.currentTarget) return;
        if (e.key === "Enter" || e.key === " ") {
          if (e.key === " ") e.preventDefault();
          open();
        }
      }}
      className="group glass-panel flex items-center gap-4 rounded-xl border border-glass-border px-3 py-2.5 cursor-pointer hover:bg-hover-bg transition-colors"
    >
      {/* Thumbnail */}
      <div className="relative w-[68px] aspect-[16/10] flex-shrink-0 rounded-lg overflow-hidden bg-surface-inset">
        {cover ? (
          <img src={cover} alt="" className="w-full h-full object-cover" />
        ) : (
          <div className="w-full h-full grid place-items-center text-text-muted">
            <FileText size={16} />
          </div>
        )}
      </div>

      {/* Name + series/episode crumb */}
      <div className="flex-1 min-w-0">
        <h3 className="font-display atelier-display text-[1rem] font-semibold leading-tight tracking-tight text-foreground truncate">
          {project.title}
        </h3>
        {crumb && (
          <div className="font-mono text-[0.59375rem] uppercase tracking-wider text-text-muted mt-0.5 truncate">
            {crumb}
          </div>
        )}
      </div>

      {/* Status badge */}
      <span className={`atelier-badge hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[0.59375rem] font-mono font-semibold uppercase tracking-wider flex-shrink-0 ${badge.cls}`}>
        <span className="w-[5px] h-[5px] rounded-full bg-current" />
        {badge.label}
      </span>

      {/* Shot count / duration */}
      <div className="hidden md:flex items-center gap-3 font-mono text-[0.625rem] text-text-secondary flex-shrink-0">
        <span className="inline-flex items-center gap-1">
          <Film size={11} className="text-text-muted" />
          {t("shotCount", { count: frameCount })}
        </span>
        <span className="inline-flex items-center gap-1">
          <Clock size={11} className="text-text-muted" />
          {sceneCount}
        </span>
      </div>

      {/* More */}
      <button
        onClick={(e) => e.stopPropagation()}
        className="w-8 h-8 rounded-lg grid place-items-center text-text-muted hover:text-foreground hover:bg-hover-bg transition-colors flex-shrink-0"
        aria-label={t("moreActions")}
      >
        <MoreVertical size={15} />
      </button>
    </div>
  );
}

// ── Episode Breadcrumb Wrapper ──
function EpisodeBreadcrumbWrapper({ seriesId, episodeId }: { seriesId: string; episodeId: string }) {
  const [seriesTitle, setSeriesTitle] = useState<string>("");
  const [episodeNumber, setEpisodeNumber] = useState<number | null>(null);
  const t = useTranslations("workspace");

  useEffect(() => {
    const fetchInfo = async () => {
      try {
        const series = await api.getSeries(seriesId);
        setSeriesTitle(series.title || "");
        const episodes = await api.getSeriesEpisodes(seriesId);
        const ep = episodes.find((e: Project) => e.id === episodeId);
        if (ep) {
          setEpisodeNumber(ep.episode_number ?? null);
        }
      } catch (error) {
        // Breadcrumb series-info is cosmetic (degrades to generic labels);
        // log only — no user-facing toast to avoid noise on this path.
        console.error("Failed to fetch series info for breadcrumb:", error);
      }
    };
    fetchInfo();
  }, [seriesId, episodeId]);

  const segments = [
    { label: "影伴", hash: "#/" },
    { label: seriesTitle || t("series"), hash: `#/series/${seriesId}` },
    { label: episodeNumber != null ? t("episodeNum", { number: episodeNumber }) : t("episodeLabel") },
  ];

  return (
    <ProjectClient id={episodeId} breadcrumbSegments={segments} />
  );
}

// ── Main Component ──
export default function Home() {
  const [isDialogOpen, setIsDialogOpen] = useState(false);
  const [dialogSeries, setDialogSeries] = useState<{ id: string; title: string } | null>(null);
  const [isSeriesDialogOpen, setIsSeriesDialogOpen] = useState(false);
  const [isImportDialogOpen, setIsImportDialogOpen] = useState(false);
  const [isPackageImportOpen, setIsPackageImportOpen] = useState(false);
  const [isSyncing, setIsSyncing] = useState(false);
  const [showCreateDropdown, setShowCreateDropdown] = useState(false);
  const [currentView, setCurrentView] = useState<'home' | 'project' | 'series' | 'series-episode' | 'library' | 'settings' | 'playground' | 'atelier' | 'platform' | 'admin' | 'studio/editor' | 'project-editor'>('platform');
  const [activeTab, setActiveTab] = useState<GlobalTab>("platform");
  const [platformAccess, setPlatformAccess] = useState<"checking" | "ready">("checking");
  const [wsSearch, setWsSearch] = useState("");
  const online = useOnline();
  const [wsStatus, setWsStatus] = useState<DerivedStatus | "all">("all");
  const [viewMode, setViewMode] = useState<"gallery" | "list">("gallery");
  const [projectId, setProjectId] = useState<string | null>(null);
  const [projectStep, setProjectStep] = useState("script");
  const [seriesId, setSeriesId] = useState<string | null>(null);
  const [episodeId, setEpisodeId] = useState<string | null>(null);
  const [seriesEpisodes, setSeriesEpisodes] = useState<Record<string, Project[]>>({});
  const projects = useProjectStore((state) => state.projects);
  const seriesList = useProjectStore((state) => state.seriesList);
  const deleteProject = useProjectStore((state) => state.deleteProject);
  const captureProjectListSync = useProjectStore((state) => state.captureProjectListSync);
  const syncProjectList = useProjectStore((state) => state.syncProjectList);
  const fetchSeriesList = useProjectStore((state) => state.fetchSeriesList);
  const platformUser = usePlatformStore((state) => state.user);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authModalInfo, setAuthModalInfo] = useState<{ title?: string; description?: string; nextAction?: () => void }>({});
  const t = useTranslations("workspace");
  const tc = useTranslations("common");

  const requireAuth = (title: string, description: string, nextAction?: () => void) => {
    if (platformUser) {
      nextAction?.();
      return;
    }
    setAuthModalInfo({ title, description, nextAction });
    setAuthModalOpen(true);
  };

  const shouldSyncWorkspaceData = [
    "home",
    "project",
    "series",
    "series-episode",
    "project-editor",
    "studio/editor",
  ].includes(currentView);

  useEffect(() => {
    if (!getPlatformToken()) {
      setPlatformAccess("ready");
      return;
    }
    let active = true;
    void usePlatformStore
      .getState()
      .initialize()
      .then(() => {
        if (active) {
          setPlatformAccess("ready");
        }
      })
      .catch(() => {
        if (!active) return;
        setPlatformAccess("ready");
      });
    return () => {
      active = false;
    };
  }, [currentView]);

  useEffect(() => {
    const handleUserChanged = () => {
      resetProjectStoreForUserSwitch();
      resetAtelierStoreForUserSwitch();
      if (shouldSyncWorkspaceData && getRuntimeEnvironment()) {
        void syncProjects();
        void syncSeries();
      }
    };
    window.addEventListener("lumenx:user_changed", handleUserChanged);
    return () => window.removeEventListener("lumenx:user_changed", handleUserChanged);
  }, [shouldSyncWorkspaceData]);

  // Sync projects and series from backend once runtime environment is active
  useEffect(() => {
    if (!shouldSyncWorkspaceData) return;
    let synced = false;
    const runSync = () => {
      if (synced) return;
      synced = true;
      syncProjects();
      void syncSeries();
    };

    if (getRuntimeEnvironment()) {
      runSync();
      return;
    }
    const unsubscribe = subscribeRuntimeEnvironment(() => {
      if (getRuntimeEnvironment()) runSync();
    });
    return unsubscribe;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shouldSyncWorkspaceData]);

  // Support ?dev_login=admin or ?dev_login=creator for instant automated auth in development & T3 Preview
  useEffect(() => {
    if (process.env.NODE_ENV === "development" && typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      const devLoginParam = params.get("dev_login");
      if (devLoginParam) {
        void usePlatformStore.getState().devLogin?.(devLoginParam === "creator" ? "creator" : "admin");
      }
    }
  }, []);

  // Hydrate the persisted gallery/list view preference (client-only to avoid
  // an SSR/CSR mismatch — default stays "gallery" on first paint).
  useEffect(() => {
    try {
      const saved = localStorage.getItem(WS_VIEW_KEY);
      if (saved === "gallery" || saved === "list") setViewMode(saved);
    } catch {
      /* localStorage unavailable — keep default */
    }
  }, []);

  // Each effect owns its reads. A newer list or unmount retires all old results.
  useEffect(() => {
    let current = true;
    if (seriesList.length === 0) {
      setSeriesEpisodes({});
      return;
    }
    const load = async () => {
      try {
        const results = await Promise.all(seriesList.map(async (series) => {
          const episodes = await api.getSeriesEpisodes(series.id);
          if (!Array.isArray(episodes)) throw new Error("Invalid episode list response");
          return [series.id, episodes] as const;
        }));
        if (current) setSeriesEpisodes(Object.fromEntries(results));
      } catch (error) {
        if (!current) return;
        console.error("Failed to load series episodes:", error);
        toast.error(t("toastEpisodesLoadFailed"), {
          body: error instanceof Error ? error.message : String(error),
        });
      }
    };
    void load();
    return () => { current = false; };
  }, [seriesList, t]);

  const syncSeries = async () => {
    try {
      if (!await fetchSeriesList()) toast.error(t("toastProjectsSyncFailed"));
    } catch (error) {
      if (error instanceof RuntimeEnvironmentError) return; // expected when no backend configured
      toast.error(t("toastProjectsSyncFailed"));
    }
  };

  const syncProjects = async () => {
    setIsSyncing(true);
    const capture = captureProjectListSync();
    try {
      const backendProjects = await api.getProjects();
      if (!Array.isArray(backendProjects)) throw new Error("Invalid project list response");
      syncProjectList(backendProjects, capture);
    } catch (error) {
      if (error instanceof RuntimeEnvironmentError) return; // expected when no backend configured
      console.error("Failed to sync projects from backend:", error);
      toast.error(t("toastProjectsSyncFailed"), {
        body: error instanceof Error ? error.message : String(error),
      });
    } finally {
      setIsSyncing(false);
    }
  };

  const syncAll = async (manual = false) => {
    setIsSyncing(true);
    try {
      await Promise.all([syncProjects(), syncSeries()]);
      if (manual) {
        const pCount = useProjectStore.getState().projects.length;
        const sCount = useProjectStore.getState().seriesList.length;
        if (pCount > 0 || sCount > 0) {
          toast.success("云端同步完成", {
            body: `已获取 ${pCount} 个独立项目，${sCount} 个剧集系列`,
            autoCloseMs: 3000,
          });
        } else {
          toast.info("云端同步完成", {
            body: "服务器当前暂无项目记录。点击「创建独立项目」或「创建系列」开始创作吧！",
            autoCloseMs: 4000,
          });
        }
      }
    } finally {
      setIsSyncing(false);
    }
  };

  const handlePlatformLogout = async () => {
    try {
      await usePlatformStore.getState().logout();
    } catch {
      clearPlatformToken();
      usePlatformStore.getState().setUser(null);
    } finally {
      window.location.hash = "#/platform";
    }
  };

  // Close dropdown when clicking outside
  useEffect(() => {
    if (!showCreateDropdown) return;
    const handleClick = () => setShowCreateDropdown(false);
    document.addEventListener("click", handleClick);
    return () => document.removeEventListener("click", handleClick);
  }, [showCreateDropdown]);

  // 监听 hash 变化
  useEffect(() => {
    const handleHashChange = () => {
      const hash = window.location.hash;
      if (/^#\/atelier(?:\?.*)?$/.test(hash)) {
        setCurrentView('atelier');
        setActiveTab('atelier');
        setProjectId(null);
        setSeriesId(null);
        setEpisodeId(null);
        return;
      }
      if (hash === '#/academy' || hash === '#/courses') {
        setCurrentView('platform');
        setActiveTab('platform');
        window.location.hash = '#/platform?section=academy';
        return;
      }
      if (hash === '#/competitions' || hash === '#/events') {
        setCurrentView('platform');
        setActiveTab('platform');
        window.location.hash = '#/platform?section=competitions';
        return;
      }
      if (hash === '#/certification') {
        setCurrentView('platform');
        setActiveTab('platform');
        window.location.hash = '#/platform?section=certification';
        return;
      }
      if (hash === '#/tasks') {
        setCurrentView('platform');
        setActiveTab('platform');
        window.location.hash = '#/platform?section=tasks';
        return;
      }
      if (hash === '#/profile' || hash === '#/users') {
        setCurrentView('platform');
        setActiveTab('platform');
        window.location.hash = '#/platform?section=users';
        return;
      }
      if (/^#\/platform(?:\?section=[^&]+)?$/.test(hash)) {
        setCurrentView('platform');
        setActiveTab('platform');
        setProjectId(null);
        setSeriesId(null);
        setEpisodeId(null);
        return;
      }
      if (hash === '#/admin') {
        setCurrentView('admin');
        setActiveTab('platform');
        setProjectId(null);
        setSeriesId(null);
        setEpisodeId(null);
        return;
      }
      // Match #/series/{id}/episode/{eid} first (more specific)
      const seriesEpisodeMatch = hash.match(/^#\/series\/([^/]+)\/episode\/([^/]+)$/);
      if (seriesEpisodeMatch) {
        setSeriesId(seriesEpisodeMatch[1]);
        setEpisodeId(seriesEpisodeMatch[2]);
        setProjectId(null);
        setCurrentView('series-episode');
        return;
      }
      // Match #/series/{id}
      const seriesMatch = hash.match(/^#\/series\/([^/]+)$/);
      if (seriesMatch) {
        setSeriesId(seriesMatch[1]);
        setEpisodeId(null);
        setProjectId(null);
        setCurrentView('series');
        return;
      }
      if (hash === '#/studio/editor') {
        setCurrentView('studio/editor');
        setActiveTab('editor' as GlobalTab);
        setProjectId(null);
        setSeriesId(null);
        setEpisodeId(null);
        return;
      }
      // Match #/project/{id}/editor
      const projectEditorMatch = hash.match(/^#\/project\/([^/]+)\/editor$/);
      if (projectEditorMatch) {
        setProjectId(projectEditorMatch[1]);
        setSeriesId(null);
        setEpisodeId(null);
        setCurrentView('project-editor');
        return;
      }
      const projectMatch = hash.match(/^#\/project\/([^/#]+)(?:#([^#]*))?$/);
      if (projectMatch) {
        setProjectId(projectMatch[1]);
        setProjectStep(projectMatch[2] || 'script');
        setSeriesId(null);
        setEpisodeId(null);
        setCurrentView('project');
        return;
      }
      if (hash === '#/library') {
        setCurrentView('library');
        setActiveTab('library');
        setProjectId(null);
        setSeriesId(null);
        setEpisodeId(null);
        return;
      }
      if (hash === '#/settings' || hash.startsWith('#/settings?') || hash.startsWith('#/settings/')) {
        setCurrentView('settings');
        setActiveTab('settings');
        setProjectId(null);
        setSeriesId(null);
        setEpisodeId(null);
        return;
      }
      if (hash === '#/playground') {
        setCurrentView('playground');
        setActiveTab('playground');
        setProjectId(null);
        setSeriesId(null);
        setEpisodeId(null);
        return;
      }
      // Menu action: open new project dialog then land on workspace
      if (hash === '#/new-project') {
        setCurrentView('home');
        setActiveTab('workspace');
        setProjectId(null);
        setSeriesId(null);
        setEpisodeId(null);
        setIsDialogOpen(true);
        // Clean URL without triggering another hashchange
        history.replaceState(null, '', '#/');
        return;
      }
      // Explicit workspace view
      if (hash === '#/workspace') {
        setCurrentView('home');
        setActiveTab('workspace');
        setProjectId(null);
        setSeriesId(null);
        setEpisodeId(null);
        return;
      }
      // Default: 任务市场 (PlatformPortal > tasks)
      setCurrentView('platform');
      setActiveTab('platform');
      setProjectId(null);
      setSeriesId(null);
      setEpisodeId(null);
    };

    handleHashChange();
    window.addEventListener('hashchange', handleHashChange);
    return () => window.removeEventListener('hashchange', handleHashChange);
  }, []);

  if (currentView === 'atelier') {
    return <AtelierShell />;
  }

  if (currentView === 'admin') {
    return <AdminConsole />;
  }

  if (platformAccess === "checking") {
    return <div className="min-h-screen bg-background text-foreground flex items-center justify-center">正在验证平台账户…</div>;
  }

  // 项目详情页 — 全屏，无 GlobalSidebar
  if (currentView === 'project' && projectId) {
    if (!platformUser) {
      return (
        <div className="min-h-screen bg-background text-foreground flex flex-col items-center justify-center p-6 text-center">
          <h2 className="text-xl font-bold mb-2">查看项目需要登录创作者账号</h2>
          <p className="text-sm text-text-secondary mb-6">登录后即可查看和编辑该项目的分镜、提示词与视频生成</p>
          <button
            type="button"
            onClick={() => requireAuth("进入项目创作需要登录创作者账号", "登录后即可查看和编辑该项目的分镜、提示词与视频生成", () => {
              window.location.hash = `#/project/${projectId}`;
            })}
            className="bg-primary text-white text-sm font-semibold px-6 py-2.5 rounded-xl shadow-sm hover:bg-primary-hover"
          >
            立即登录
          </button>
        </div>
      );
    }
    return <ProjectClient id={projectId} initialStep={projectStep} />;
  }

  // 系列集数编辑 — 全屏，BreadcrumbBar 内嵌在 ProjectClient
  if (currentView === 'series-episode' && seriesId && episodeId) {
    if (!platformUser) {
      return (
        <div className="min-h-screen bg-background text-foreground flex flex-col items-center justify-center p-6 text-center">
          <h2 className="text-xl font-bold mb-2">编辑剧集需要登录创作者账号</h2>
          <p className="text-sm text-text-secondary mb-6">登录后即可编辑该集的分镜剧本与视觉效果</p>
          <button
            type="button"
            onClick={() => requireAuth("编辑剧集需要登录创作者账号", "登录后即可编辑该集的分镜剧本与视觉效果", () => {
              window.location.hash = `#/series/${seriesId}/episode/${episodeId}`;
            })}
            className="bg-primary text-white text-sm font-semibold px-6 py-2.5 rounded-xl shadow-sm hover:bg-primary-hover"
          >
            立即登录
          </button>
        </div>
      );
    }
    return <EpisodeBreadcrumbWrapper seriesId={seriesId} episodeId={episodeId} />;
  }

  // 系列详情页 — 全屏，自带 BreadcrumbBar
  if (currentView === 'series' && seriesId) {
    return <SeriesDetailPage seriesId={seriesId} />;
  }

  const handleOpenCreateProject = (series?: { id: string; title: string }) => {
    requireAuth("开始创作需要登录创作者账号", "登录后即可创建短剧与分镜、进入节点画布并生成 AI 视频", () => {
      setDialogSeries(series || null);
      setIsDialogOpen(true);
    });
  };

  const handleOpenCreateSeries = () => {
    requireAuth("创建短剧需要登录创作者账号", "登录后即可创建剧集系列并管理分镜", () => {
      setIsSeriesDialogOpen(true);
    });
  };

  const handleOpenImportFile = () => {
    requireAuth("导入分镜需要登录创作者账号", "登录后即可上传并智能拆解分镜脚本", () => {
      setIsImportDialogOpen(true);
    });
  };

  const handleOpenImportPackage = () => {
    requireAuth("导入项目需要登录创作者账号", "登录后即可导入工程文件包并继续创作", () => {
      setIsPackageImportOpen(true);
    });
  };

  // Filter standalone projects (not belonging to any series)
  const standaloneProjects = projects.filter((p) => !p.series_id);

  const totalCount = seriesList.length + standaloneProjects.length;

  const handleTabChange = (tab: GlobalTab) => {
    setActiveTab(tab);
  };

  // Persisted gallery/list switch for the workspace.
  const changeViewMode = (mode: "gallery" | "list") => {
    setViewMode(mode);
    try { localStorage.setItem(WS_VIEW_KEY, mode); } catch { /* localStorage unavailable */ }
  };

  // Determine content based on activeTab
  const renderContent = () => {
    if (currentView === 'platform') {
      return <PlatformPortal />;
    }
    if (currentView === 'library') {
      return <AssetLibraryPage />;
    }
    if (currentView === 'settings') {
      return <WorkspaceSettings onRequestAuth={() => requireAuth("登录创作者平台", "登录后可修改创作工作区设置")} />;
    }
    if (currentView === 'playground') {
      return <PlaygroundPage />;
    }
    if (currentView === 'studio/editor') {
      return <ScriptEditorShell mode="full" />;
    }
    if (currentView === 'project-editor' && projectId) {
      return <ScriptEditorShell mode="embedded" projectId={projectId} />;
    }

    // Workspace view — Line B skeleton
    const wsAllProjects: Project[] = [...Object.values(seriesEpisodes).flat(), ...standaloneProjects];
    const wsStatusCounts: Record<"all" | DerivedStatus, number> = {
      all: wsAllProjects.length,
      completed: 0,
      processing: 0,
      pending: 0,
    };
    for (const p of wsAllProjects) wsStatusCounts[deriveStatus(p)]++;
    const wsQuery = wsSearch.trim().toLowerCase();
    const wsFiltering = wsStatus !== "all" || wsQuery.length > 0;
    const wsMatch = (p: Project, seriesTitleMatched = false) => {
      if (wsStatus !== "all" && deriveStatus(p) !== wsStatus) return false;
      // A matching series title keeps the whole series' episodes visible (search at group level).
      if (wsQuery && !seriesTitleMatched && !p.title.toLowerCase().includes(wsQuery)) return false;
      return true;
    };
    const wsStatusPills: { id: "all" | DerivedStatus; label: string; count: number }[] = [
      { id: "all", label: t("filterAll"), count: wsStatusCounts.all },
      { id: "completed", label: t("filterCompleted"), count: wsStatusCounts.completed },
      { id: "processing", label: t("filterProcessing"), count: wsStatusCounts.processing },
      { id: "pending", label: t("filterDraft"), count: wsStatusCounts.pending },
    ];
    // Precompute filtered groups once — single source of truth for the grid render
    // and the filtered-empty count below (avoids the two diverging).
    const wsSeriesGroups = seriesList.map((s) => {
      const seriesTitleMatched = wsQuery.length > 0 && s.title.toLowerCase().includes(wsQuery);
      const eps = [...(seriesEpisodes[s.id] || [])]
        .sort((a, b) => (a.episode_number || 0) - (b.episode_number || 0))
        .filter((ep) => wsMatch(ep, seriesTitleMatched));
      return { s, eps };
    });
    const wsVisibleStandalone = standaloneProjects.filter((p) => wsMatch(p));
    const wsVisibleCount =
      wsVisibleStandalone.length + wsSeriesGroups.reduce((n, g) => n + g.eps.length, 0);
    return (
      <div className="flex flex-col h-full overflow-hidden">
        {/* Page header — eyebrow + Fraunces title + actions */}
        <header className="px-4 md:px-7 pt-5 md:pt-6 pb-3 flex flex-col md:flex-row md:items-end gap-3 md:gap-5">
          <div className="flex-1 min-w-0">
            <div className="font-mono text-[0.625rem] font-medium uppercase tracking-[0.2em] text-text-muted">
              WORKSPACE · <span className="text-primary font-semibold">{t("gallery") || "画廊"}</span>
            </div>
            <h1 className="text-[1.625rem] md:text-[2.125rem] font-display atelier-display font-semibold text-foreground leading-tight tracking-tight mt-1">
              {t("title")}
            </h1>
          </div>
          <div className="flex items-center flex-wrap gap-2.5 md:pb-1">
            <button
              onClick={() => void syncAll(true)}
              disabled={isSyncing || !online}
              title={!online ? tc("offlineTooltip") : undefined}
              className="glass-button flex items-center gap-2 text-[0.8125rem] font-semibold disabled:opacity-50"
            >
              <RefreshCw size={14} className={isSyncing ? "animate-spin text-primary" : ""} />
              {isSyncing ? "同步中…" : tc("sync")}
            </button>
            <button
              onClick={handleOpenImportFile}
              disabled={!online}
              title={!online ? tc("offlineTooltip") : undefined}
              className="glass-button flex items-center gap-2 text-[0.8125rem] font-semibold disabled:opacity-50"
            >
              <FileUp size={14} />
              {t("importFile")}
            </button>
            <button
              onClick={handleOpenImportPackage}
              disabled={!online}
              title={!online ? tc("offlineTooltip") : undefined}
              className="glass-button flex items-center gap-2 text-[0.8125rem] font-semibold disabled:opacity-50"
            >
              <FileUp size={14} />
              {t("importProjectPackage")}
            </button>
            <div className="relative">
              <button
                onClick={(e) => { e.stopPropagation(); setShowCreateDropdown((v) => !v); }}
                disabled={!online}
                title={!online ? tc("offlineTooltip") : undefined}
                className="bg-primary hover:bg-primary/90 text-on-accent px-4 py-2 rounded-[10px] font-semibold flex items-center gap-2 transition-all text-[0.8125rem] shadow-[var(--glow-primary)] disabled:opacity-50"
              >
                <Plus size={14} />
                {t("new")}
                <ChevronDown size={12} />
              </button>
              {showCreateDropdown && (
                <motion.div
                  initial={{ opacity: 0, y: -4 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="absolute right-0 top-full mt-1 w-48 bg-elevated border border-glass-border rounded-xl shadow-xl z-20 overflow-hidden"
                >
                  <button
                    onClick={() => { handleOpenCreateSeries(); setShowCreateDropdown(false); }}
                    className="w-full px-4 py-2.5 text-sm text-left text-foreground hover:bg-hover-bg transition-colors flex items-center gap-2"
                  >
                    <Library size={16} className="text-primary" />
                    {t("newSeries")}
                  </button>
                  <button
                    onClick={() => { handleOpenCreateProject(); setShowCreateDropdown(false); }}
                    className="w-full px-4 py-2.5 text-sm text-left text-foreground hover:bg-hover-bg transition-colors flex items-center gap-2"
                  >
                    <FileText size={16} className="text-text-muted" />
                    {t("newProject")}
                  </button>
                  <div className="border-t border-glass-border" />
                  <button
                    onClick={() => { window.location.hash = '#/playground'; setShowCreateDropdown(false); }}
                    className="w-full px-4 py-2.5 text-sm text-left text-foreground hover:bg-hover-bg transition-colors flex items-center gap-2"
                  >
                    <Sparkles size={16} className="text-accent" />
                    Playground
                  </button>
                </motion.div>
              )}
            </div>
          </div>
        </header>

        {/* Toolbar — 状态横向筛选 + 搜索 + 视图切换 */}
        <div className="px-7 pb-2 flex flex-wrap items-center gap-3">
          <div className="inline-flex p-[3px] rounded-full bg-surface-inset atelier-pill-tabs" role="tablist" aria-label={t("statusFilterAria")} onKeyDown={rovingKeyDown}>
            {wsStatusPills.map((pill) => {
              const on = wsStatus === pill.id;
              return (
                <button
                  key={pill.id}
                  role="tab"
                  aria-selected={on}
                  tabIndex={on ? 0 : -1}
                  onClick={() => setWsStatus(pill.id)}
                  className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-[0.6875rem] font-semibold transition-colors ${
                    on ? "text-foreground atelier-pill-tab-active bg-surface shadow-sm" : "text-text-muted hover:text-foreground"
                  }`}
                >
                  {pill.label}
                  <span className={`font-mono text-[0.59375rem] ${on ? "text-text-secondary" : "text-text-muted"}`}>{pill.count}</span>
                </button>
              );
            })}
          </div>
          <div className="relative flex-1 min-w-[180px] max-w-[340px] bg-surface-inset border border-glass-border rounded-full atelier-search-input">
            <Search size={15} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-text-muted pointer-events-none" />
            <input
              type="search"
              value={wsSearch}
              onChange={(e) => setWsSearch(e.target.value)}
              placeholder={t("searchPlaceholder") || "搜索项目 / 系列…"}
              aria-label={t("searchPlaceholder") || "搜索项目 / 系列…"}
              className="w-full bg-transparent border-0 rounded-full py-2 pl-9 pr-4 text-[0.8125rem] text-foreground placeholder-text-muted focus:outline-none"
            />
          </div>
          <div className="inline-flex p-[3px] rounded-full bg-surface-inset atelier-pill-tabs ml-auto" role="group" aria-label={`${t("gallery") || "画廊"} / ${t("list") || "列表"}`}>
            <button
              type="button"
              onClick={() => changeViewMode("gallery")}
              aria-pressed={viewMode === "gallery"}
              className={`inline-flex items-center px-3.5 py-1.5 rounded-full text-[0.6875rem] font-semibold transition-colors ${
                viewMode === "gallery" ? "text-foreground atelier-pill-tab-active bg-surface shadow-sm" : "text-text-muted hover:text-foreground"
              }`}
            >
              {t("gallery") || "画廊"}
            </button>
            <button
              type="button"
              onClick={() => changeViewMode("list")}
              aria-pressed={viewMode === "list"}
              className={`inline-flex items-center px-3.5 py-1.5 rounded-full text-[0.6875rem] font-semibold transition-colors ${
                viewMode === "list" ? "text-foreground atelier-pill-tab-active bg-surface shadow-sm" : "text-text-muted hover:text-foreground"
              }`}
            >
              {t("list") || "列表"}
            </button>
          </div>
        </div>

        {/* Scrollable content area */}
        <div className="flex-1 overflow-y-auto px-7 pb-10 pt-3">
          {totalCount === 0 ? (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              className="flex flex-col items-center justify-center py-16"
            >
              <div className="glass-panel atelier-card p-10 rounded-2xl border border-glass-border text-center max-w-[620px] w-full relative overflow-hidden">
                <div className="relative z-[1] flex flex-col items-center gap-4">
                  <div className="font-mono text-[0.625rem] uppercase tracking-[0.22em] text-text-muted">
                    RENDER NOISE INTO NARRATIVE
                  </div>
                  <p className="text-[2.125rem] font-display atelier-display font-medium italic leading-[1.25] tracking-tight text-foreground">
                    {t("emptyQuote") || "\u201c每一座城市，都藏着一个还没被讲出来的故事。\u201d"}
                  </p>
                  <p className="text-[0.9375rem] text-text-secondary max-w-[440px]">
                    {t("emptyHint")}
                  </p>
                  <div className="flex gap-3 mt-2">
                    <button
                      onClick={handleOpenCreateSeries}
                      className="bg-primary hover:bg-primary/90 text-on-accent px-5 py-2.5 rounded-[10px] font-semibold flex items-center gap-2 transition-all text-[0.8125rem] shadow-[var(--glow-primary)]"
                    >
                      <Plus size={14} />
                      {t("createSeries")}
                    </button>
                    <button
                      onClick={() => handleOpenCreateProject()}
                      className="glass-button flex items-center gap-2 text-[0.8125rem] font-semibold"
                    >
                      <FileText size={14} />
                      {t("createProject")}
                    </button>
                  </div>
                </div>
              </div>
              <button
                onClick={() => void syncAll(true)}
                disabled={isSyncing}
                className="mt-5 glass-button flex items-center gap-2 text-[0.8125rem] font-semibold disabled:opacity-50"
              >
                <RefreshCw size={14} className={isSyncing ? "animate-spin text-primary" : ""} />
                {isSyncing ? "正在同步云端数据…" : t("syncFromBackend")}
              </button>
            </motion.div>
          ) : wsFiltering && wsVisibleCount === 0 ? (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              className="flex flex-col items-center justify-center py-20 text-text-muted"
            >
              <Search size={48} className="mb-3 opacity-60" />
              <p className="text-[0.9375rem] font-display atelier-display text-foreground">{t("noMatchTitle")}</p>
              <p className="text-[0.75rem] text-text-muted mt-1">{tc("noMatchHint")}</p>
              <button
                onClick={() => { setWsStatus("all"); setWsSearch(""); }}
                className="mt-4 glass-button text-[0.8125rem] font-semibold"
              >
                {tc("clearFilters")}
              </button>
            </motion.div>
          ) : (
            <div className="flex flex-col gap-2">
              {/* Per-series groups — Line B editorial gallery */}
              {wsSeriesGroups.map(({ s, eps }) => {
                if (eps.length === 0 && wsFiltering) return null;
                return (
                  <section key={`grp-${s.id}`} aria-label={s.title}>
                    <div className="flex items-baseline gap-3 mt-4 mb-4 mx-0.5">
                      <button
                        onClick={() => { window.location.hash = `#/series/${s.id}`; }}
                        className="font-display atelier-display text-[1.5rem] font-semibold tracking-tight text-foreground hover:text-primary transition-colors"
                      >
                        {s.title}
                      </button>
                      {s.production_mode === "interactive" ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[0.6875rem] font-semibold bg-purple-500/15 border border-purple-500/30 text-purple-400">
                          <Gamepad2 size={12} /> 互动影游
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[0.6875rem] font-medium bg-primary/10 border border-primary/20 text-primary/80">
                          <Film size={12} /> 普通短剧
                        </span>
                      )}
                      <span className="font-mono text-[0.625rem] uppercase tracking-wider text-text-muted">
                        {t("series")} · {t("frames", { count: eps.length })}
                      </span>
                      <span className="atelier-group-line h-px flex-1 bg-glass-border" />
                    </div>
                    {viewMode === "list" ? (
                      <div className="flex flex-col gap-1.5">
                        {eps.map((ep, i) => (
                          <div
                            key={`ep-${ep.id}`}
                            className="atelier-reveal"
                            style={{ animationDelay: `${Math.min(i * 60, 300)}ms` }}
                          >
                            <ProjectRow
                              project={ep}
                              crumb={`${s.title}${ep.episode_number ? ` · EP.${String(ep.episode_number).padStart(2, "0")}` : ""}`}
                            />
                          </div>
                        ))}
                        {!wsFiltering && (
                          <button
                            onClick={() => { setDialogSeries({ id: s.id, title: s.title }); setIsDialogOpen(true); }}
                            className="group flex items-center gap-3 rounded-xl border border-dashed border-border bg-transparent px-3 py-2.5 text-text-secondary hover:text-foreground hover:border-primary transition-colors"
                          >
                            <span className="w-8 h-8 rounded-lg grid place-items-center bg-surface group-hover:text-primary transition-colors flex-shrink-0">
                              <Plus size={15} />
                            </span>
                            <span className="text-[0.8125rem] font-semibold">{t("newEpisode")}</span>
                          </button>
                        )}
                      </div>
                    ) : (
                      <div className="grid grid-cols-[repeat(auto-fill,minmax(300px,1fr))] gap-8">
                        {eps.map((ep, i) => (
                          <div
                            key={`ep-${ep.id}`}
                            className="atelier-reveal"
                            style={{ animationDelay: `${Math.min(i * 60, 300)}ms` }}
                          >
                            <ProjectCard project={ep} onDelete={deleteProject} />
                          </div>
                        ))}
                        {!wsFiltering && <NewProjectTile episode onClick={() => { setDialogSeries({ id: s.id, title: s.title }); setIsDialogOpen(true); }} />}
                      </div>
                    )}
                  </section>
                );
              })}

              {/* Standalone projects group */}
              {(() => {
                if (standaloneProjects.length === 0) return null;
                const sp = wsVisibleStandalone;
                if (sp.length === 0 && wsFiltering) return null;
                return (
                <section aria-label={t("standaloneGroup") || "独立项目"}>
                  <div className="flex items-baseline gap-3 mt-6 mb-4 mx-0.5">
                    <span className="font-display atelier-display text-[1.5rem] font-semibold tracking-tight text-foreground">
                      {t("standaloneGroup") || "独立项目"}
                    </span>
                    <span className="font-mono text-[0.625rem] uppercase tracking-wider text-text-muted">
                      {t("frames", { count: sp.length })}
                    </span>
                    <span className="atelier-group-line h-px flex-1 bg-glass-border" />
                  </div>
                  {viewMode === "list" ? (
                    <div className="flex flex-col gap-1.5">
                      {sp.map((p, i) => (
                        <div
                          key={`p-${p.id}`}
                          className="atelier-reveal"
                          style={{ animationDelay: `${Math.min(i * 60, 300)}ms` }}
                        >
                          <ProjectRow project={p} crumb="" />
                        </div>
                      ))}
                      {!wsFiltering && (
                        <button
                          onClick={() => setIsDialogOpen(true)}
                          className="group flex items-center gap-3 rounded-xl border border-dashed border-border bg-transparent px-3 py-2.5 text-text-secondary hover:text-foreground hover:border-primary transition-colors"
                        >
                          <span className="w-8 h-8 rounded-lg grid place-items-center bg-surface group-hover:text-primary transition-colors flex-shrink-0">
                            <Plus size={15} />
                          </span>
                          <span className="text-[0.8125rem] font-semibold">{t("newProject")}</span>
                        </button>
                      )}
                    </div>
                  ) : (
                    <div className="grid grid-cols-[repeat(auto-fill,minmax(300px,1fr))] gap-8">
                      {sp.map((p, i) => (
                        <div
                          key={`p-${p.id}`}
                          className="atelier-reveal"
                          style={{ animationDelay: `${Math.min(i * 60, 300)}ms` }}
                        >
                          <ProjectCard project={p} onDelete={deleteProject} />
                        </div>
                      ))}
                      {!wsFiltering && <NewProjectTile onClick={() => setIsDialogOpen(true)} />}
                    </div>
                  )}
                </section>
                );
              })()}
            </div>
          )}
        </div>
      </div>
    );
  };

  return (
    <main className="relative h-screen w-screen bg-background flex flex-col">
      {/* Background Canvas */}
      <div className="fixed inset-0 z-0 pointer-events-none">
        <CreativeCanvas />
      </div>

      {/* Atelier atmosphere overlays — inert on non-atelier themes.
          Mounted at page level so bloom/grain cover workspace, playground, library, etc.
          SettingsPage also mounts its own copies (harmless duplicates). */}
      <div className="atelier-page-bloom" aria-hidden="true" />
      <div className="atelier-page-grain" aria-hidden="true" />

      {/* AppShell with TopNavbar + GlobalSidebar + content */}
      <div className="relative z-10 flex-1 overflow-hidden">
        <AppShell
          activeTab={activeTab}
          onTabChange={handleTabChange}
          onRequestCreate={() => handleOpenCreateProject()}
          onRequestAuth={(t, d) => requireAuth(t || "登录创作者平台", d || "登录后开始创作与认证")}
          onLogout={() => void handlePlatformLogout()}
        >
          {renderContent()}
        </AppShell>
      </div>

      {/* Global Auth Modal for on-demand login prompts */}
      <AuthModal
        isOpen={authModalOpen}
        onClose={() => setAuthModalOpen(false)}
        title={authModalInfo.title}
        description={authModalInfo.description}
        onSuccess={() => {
          authModalInfo.nextAction?.();
        }}
      />

      {/* Create Project Dialog */}
      <CreateProjectDialog
        isOpen={isDialogOpen}
        seriesId={dialogSeries?.id}
        seriesTitle={dialogSeries?.title}
        onClose={() => { setIsDialogOpen(false); setDialogSeries(null); }}
      />

      {/* Create Series Dialog */}
      <CreateSeriesDialog
        isOpen={isSeriesDialogOpen}
        onClose={() => setIsSeriesDialogOpen(false)}
      />

      {/* Import File Dialog */}
      <ImportFileDialog
        isOpen={isImportDialogOpen}
        onClose={() => setIsImportDialogOpen(false)}
        onSuccess={() => void syncSeries()}
      />

      <ProjectPackageImportDialog
        isOpen={isPackageImportOpen}
        onClose={() => setIsPackageImportOpen(false)}
      />

      {/* Tauri native menu event listener */}
      <TauriMenuListener onNewProject={() => setIsDialogOpen(true)} />
    </main>
  );
}
