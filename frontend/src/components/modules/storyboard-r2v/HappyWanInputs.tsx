"use client";

import { useTranslations } from "next-intl";
import { api } from "@/lib/api";

export type HappyWanOperation = "frames" | "last" | "text" | "reference" | "edit" | "extend";
export type HappyWanDraft = {
    operation?: HappyWanOperation;
    media?: { role: "video" | "audio" | "image"; name: string; url: string }[];
    busy?: boolean;
    error?: string;
    autoDuration?: boolean;
    promptExtend?: boolean;
    audio?: boolean;
};

interface Props {
    draft: HappyWanDraft;
    frameTab: boolean;
    update: (patch: Partial<HappyWanDraft>) => void;
}

export default function HappyWanInputs({ draft, frameTab, update }: Props) {
    const t = useTranslations("happywanStudio");
    const options: HappyWanOperation[] = frameTab ? ["frames", "last", "text"] : ["reference", "edit", "extend"];
    const operation = draft.operation ?? options[0];
    const videoOnly = operation === "extend";
    const media = draft.media ?? [];
    const uploadFiles = async (files: File[]) => {
        if (!files.length || draft.busy) return;
        update({ busy: true, error: undefined });
        try {
            const uploaded: NonNullable<HappyWanDraft["media"]> = [];
            for (const file of files) {
                const role = /\.(mp4|mov)$/i.test(file.name) ? "video" : /\.(mp3|wav)$/i.test(file.name) ? "audio" : "image";
                const receipt = await api.uploadFile(file);
                if (!receipt.local_url) throw new Error(t("uploadError"));
                uploaded.push({ name: file.name, role, url: receipt.local_url });
            }
            update({ media: [...media, ...uploaded], busy: false });
        } catch {
            update({ busy: false, error: t("uploadError") });
        }
    };
    return (
        <fieldset className="glass-panel my-2 grid gap-2 rounded-md p-3 text-sm" disabled={draft.busy}>
            <label>{t("operation")} <select className="glass-input" value={operation} onChange={e => update({ operation: e.target.value as HappyWanOperation })}>
                {options.map(value => <option key={value} value={value}>{t(value)}</option>)}
            </select></label>
            {!frameTab && <>
                <label>{t("media")} <input type="file" multiple accept={videoOnly ? ".mp4,.mov" : ".mp4,.mov,.mp3,.wav,.jpg,.jpeg,.png,.webp,.bmp"} onChange={e => {
                    const files = Array.from(e.currentTarget.files ?? []);
                    e.currentTarget.value = "";
                    void uploadFiles(files);
                }} /></label>
                {media.map((item, index) => <div className="flex items-center gap-2" key={item.url}>
                    <span>{item.name}</span><button type="button" onClick={() => update({ media: media.filter((_, i) => i !== index) })}>{t("remove")}</button>
                </div>)}
                {videoOnly && <p>{t("extendHint")}</p>}
            </>}
            <label><input type="checkbox" checked={draft.audio ?? true} onChange={e => update({ audio: e.target.checked })} /> {t("audio")}</label>
            {draft.busy && <span role="status">{t("uploading")}</span>}
            {draft.error && <span role="alert">{draft.error}</span>}
        </fieldset>
    );
}

type FrameSelection = { first?: string; last?: string };

/** Both the enablement check and submission use the same selection. */
export function happyWanMediaInput(frameTab: boolean, draft: HappyWanDraft, frames: FrameSelection, taggedImages: string[], prompt: string) {
    if (draft.busy) return;
    if (frameTab) {
        if (draft.operation === "text") {
            return prompt.trim() ? { generationMode: "t2v" as const } : undefined;
        }
        const first = draft.operation === "last" ? undefined : frames.first;
        if (!first && !frames.last) return;
        return { generationMode: "i2v" as const, imageUrl: first, lastFrameUrl: frames.last };
    }
    const media = draft.media ?? [];
    const referenceImageUrls = [...taggedImages, ...media.filter(m => m.role === "image").map(m => m.url)];
    const referenceVideoUrls = media.filter(m => m.role === "video").map(m => m.url);
    const referenceAudioUrls = media.filter(m => m.role === "audio").map(m => m.url);
    const action = draft.operation ?? "reference";
    if (action === "extend" && (referenceImageUrls.length || referenceAudioUrls.length)) return;
    if (!referenceVideoUrls.length && (action !== "reference" || !(referenceImageUrls.length || referenceAudioUrls.length))) return;
    const generationMode = action === "edit" || action === "extend" ? "v2v" : "r2v";
    const referenceTaskType = action === "edit" || action === "extend" ? action : "reference";
    return { generationMode, referenceTaskType, referenceAudioUrls, referenceImageUrls, referenceVideoUrls } as const;
}
