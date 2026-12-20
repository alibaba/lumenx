"use client";
import { useRef, useState } from "react";
import { Loader2, Upload, X } from "lucide-react";
import { useTranslations } from "next-intl";
import PreviewImage from "@/components/shared/preview/PreviewImage";
import { debugLog } from "@/lib/debugLog";

export const MAX_UPLOAD_BYTES = 8 * 1024 * 1024;
export const ALLOWED_UPLOAD_TYPES = ["image/jpeg", "image/png", "image/webp"];

export type ReferenceUploadError =
    | "type"
    | "size"
    | "network"
    | { code: "type" | "size" | "network" | "not_found" | "server"; detail: string };

export function formatUploadError(err: ReferenceUploadError, t: ReturnType<typeof useTranslations>): string {
    const code = typeof err === "string" ? err : err.code;
    const detail = typeof err === "string" ? "" : err.detail;
    const base =
        code === "type" ? t("t2iHeroUploadInvalidType") :
        code === "size" ? t("t2iHeroUploadTooLarge") :
        code === "not_found" ? t("t2iUploadErrNotFound") :
        code === "server" ? t("t2iUploadErrServer") :
        t("t2iHeroUploadFailed");
    return detail ? `${base}（${detail}）` : base;
}

interface ShotReferenceImagesProps {
    urls: string[];
    max: number;
    uploadingDisabled: boolean;
    onAdd: (file: File) => Promise<ReferenceUploadError | void>;
    onRemove?: (url: string) => Promise<ReferenceUploadError | void> | void;
    label?: string;
    hint?: string;
}

export default function ShotReferenceImages({
    urls, max, uploadingDisabled, onAdd, onRemove, label, hint,
}: ShotReferenceImagesProps) {
    const t = useTranslations("storyboardR2V");
    const inputRef = useRef<HTMLInputElement | null>(null);
    const [uploading, setUploading] = useState(false);
    const [uploadError, setUploadError] = useState<ReferenceUploadError | null>(null);
    const atLimit = urls.length >= max;

    const handleFile = async (file: File) => {
        setUploadError(null);
        if (atLimit) {
            setUploadError({ code: "type", detail: t("referenceImagesLimit", { count: max }) });
            return;
        }
        if (!ALLOWED_UPLOAD_TYPES.includes(file.type)) {
            setUploadError("type");
            return;
        }
        if (file.size > MAX_UPLOAD_BYTES) {
            setUploadError("size");
            return;
        }
        setUploading(true);
        try {
            const result = await onAdd(file);
            if (result) setUploadError(result);
        } catch (error) {
            debugLog.error("Studio", "Reference image upload failed", error);
            setUploadError("network");
        } finally {
            setUploading(false);
        }
    };

    return (
        <div className="px-3 py-2">
            <div className="flex flex-wrap items-center gap-2 rounded-lg border border-glass-border bg-black/20 px-3 py-2">
                <span className="font-mono text-chrome-sm uppercase tracking-tight text-text-muted">
                    {label ?? t("referenceImagesLabel")}
                </span>
                {urls.length === 0 ? (
                    <span className="font-sans text-body-sm text-text-muted">{hint ?? t("referenceImagesHint")}</span>
                ) : (
                    <div className="flex flex-wrap items-center gap-1.5">
                        {urls.map((url, index) => (
                            <div key={`${url}-${index}`} className="relative h-12 w-12 overflow-hidden rounded border border-glass-border bg-black/30">
                                <PreviewImage src={url} alt={`reference ${index + 1}`} className="h-full w-full object-cover" noLightbox />
                                {onRemove ? (
                                    <button
                                        type="button"
                                        onClick={() => { setUploadError(null); void onRemove(url); }}
                                        disabled={uploadingDisabled || uploading}
                                        aria-label={`${t("referenceImagesRemove")} ${index + 1}`}
                                        title={t("referenceImagesRemove")}
                                        className="absolute right-0 top-0 grid h-4 w-4 place-items-center bg-black/70 text-text-secondary hover:text-white disabled:opacity-50"
                                    >
                                        <X size={10} aria-hidden="true" />
                                    </button>
                                ) : null}
                            </div>
                        ))}
                    </div>
                )}
                <button
                    type="button"
                    onClick={() => inputRef.current?.click()}
                    disabled={uploadingDisabled || uploading || atLimit}
                    aria-label={t("referenceImagesAdd")}
                    className="ml-auto inline-flex min-h-[28px] items-center gap-1.5 rounded-md border border-glass-border bg-black/20 px-2.5 py-1 font-mono text-chrome-sm text-text-secondary transition-colors hover:border-primary/45 hover:text-primary disabled:opacity-50"
                >
                    {uploading ? <Loader2 size={12} className="animate-spin" aria-hidden="true" /> : <Upload size={12} aria-hidden="true" />}
                    {t("referenceImagesAdd")}
                </button>
                <input
                    ref={inputRef}
                    type="file"
                    accept={ALLOWED_UPLOAD_TYPES.join(",")}
                    className="sr-only"
                    onChange={(event) => {
                        const file = event.target.files?.[0];
                        if (file) void handleFile(file);
                        event.target.value = "";
                    }}
                />
                {uploadError ? (
                    <p role="alert" className="basis-full font-sans text-body-sm text-status-failed-fg">
                        {formatUploadError(uploadError, t)}
                    </p>
                ) : null}
            </div>
        </div>
    );
}
