"use client";

import { useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { api, type VideoTask } from "@/lib/api";

/** The prebuilt image page is account specific, so the console entry stays the stable target. */
const WEBUI_PAGE = process.env.NEXT_PUBLIC_XIANGONGYUN_WEBUI_URL || "https://www.xiangongyun.com/console/instance";
/** The 768p tier exports 1344 × 756, so both short sides belong to that tier. */
const ACCEPTED_SHORT_SIDES = [756, 768];
/** Same tolerance the H3 batch path uses before it accepts a clip as on-spec. */
const DURATION_TOLERANCE_SECONDS = 0.5;
const DURATIONS = Array.from({ length: 12 }, (_, index) => index + 4);

export default function XiangongyunWebUI({ projectId, frameId, prompt, duration, ratio, makeReadGuard, onImported }: {
    projectId: string;
    frameId: string;
    prompt: string;
    duration: number;
    ratio: string;
    makeReadGuard: () => () => boolean;
    onImported: (isCurrent: () => boolean) => Promise<unknown>;
}) {
    const t = useTranslations("storyboardR2V");
    const [durationOverride, setDuration] = useState<number>();
    const seconds = durationOverride ?? (DURATIONS.includes(duration) ? duration : 15);
    const [result, setResult] = useState<VideoTask["imported_video"]>();
    const [message, setMessage] = useState("");
    const [busy, setBusy] = useState(false);
    const lock = useRef(false);
    const promptText = `${prompt.trim()}\n${t("h3ContinuousPrompt", { seconds })}`;
    const shortSide = result ? Math.min(result.width, result.height) : null;
    const sizeMatches = shortSide !== null && ACCEPTED_SHORT_SIDES.includes(shortSide);
    const durationMatches = result?.stream_duration != null
        && Math.abs(result.stream_duration - seconds) <= DURATION_TOLERANCE_SECONDS;

    async function importFile(file: File) {
        if (lock.current) return;
        const isCurrent = makeReadGuard();
        if (!isCurrent()) return;
        lock.current = true;
        setBusy(true);
        setMessage("");
        setResult(undefined);
        try {
            const task = await api.importShotVideo(projectId, frameId, file);
            if (!isCurrent()) return;
            setResult(task.imported_video);
            try {
                await onImported(isCurrent);
            } catch {
                if (isCurrent()) setMessage(t("h3RefreshImport"));
            }
        } catch {
            if (isCurrent()) setMessage(t("h3ImportError"));
        } finally {
            lock.current = false;
            setBusy(false);
        }
    }

    return <details className="mx-5 mb-4 rounded-lg border border-glass-border p-3 text-sm text-text-secondary">
        <summary className="cursor-pointer font-medium text-foreground">{t("h3WebUIHeading")}</summary>
        <p className="mt-2">{t("h3WebUIGuide")}</p>
        <div className="mt-2 flex flex-wrap items-center gap-3">
            <a className="underline" href={WEBUI_PAGE} target="_blank" rel="noopener noreferrer">{t("h3OpenWebUI")}</a>
            <label>{t("h3Duration")} <select value={seconds} onChange={event => setDuration(Number(event.target.value))} className="bg-surface-inset">
                {DURATIONS.map(value => <option key={value} value={value}>{value} s</option>)}
            </select></label>
            <span>{ratio}</span>
            <button className="underline disabled:opacity-50" type="button" disabled={!prompt.trim()} onClick={async () => {
                try {
                    await navigator.clipboard.writeText(`${t("h3CopySettings", { seconds, ratio })}\n\n${promptText}`);
                    setMessage(t("h3Copied"));
                } catch {
                    setMessage(t("h3CopyFailed"));
                }
            }}>{t("h3CopyWebUI")}</button>
            <label>{t("h3ImportOriginal")} <input type="file" accept=".mp4,video/mp4" disabled={busy} onChange={event => {
                const file = event.currentTarget.files?.[0];
                event.currentTarget.value = "";
                if (file) void importFile(file);
            }} /></label>
        </div>
        <textarea className="mt-2 w-full rounded bg-surface-inset p-2" readOnly aria-label={t("h3CopyWebUI")} value={promptText} rows={2} />
        {result && <p role="status" className="mt-2">{t("h3ImportedStats", {
            duration: result.stream_duration == null ? "—" : result.stream_duration.toFixed(3),
            width: result.width, height: result.height, fps: result.fps ?? "—",
        })} {sizeMatches && durationMatches ? null : t("h3SpecMismatch")}</p>}
        {(busy || message) && <p role="status" className="mt-2">{busy ? t("h3Importing") : message}</p>}
    </details>;
}
