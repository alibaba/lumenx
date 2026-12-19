import rawCatalog from "@/generated/modelCatalog.json";
import { getLegacyModelId } from "@/lib/modelCatalog";

type DurationConfig = { type: string; min?: number; max?: number; step?: number; supports_auto?: boolean };
type Wan3CatalogModel = {
    duration?: DurationConfig | null;
    params?: {
        resolution?: { options?: string[] };
        dynamicRange?: { options?: string[] };
        ratio?: { options?: string[] };
    };
};

type Wan3Catalog = { models: Record<string, Wan3CatalogModel> };

const CATALOG = rawCatalog as Wan3Catalog;
const ORDERED_PARAMS = new Set(["duration", "resolution", "ratio", "seed", "prompt_extend", "watermark", "audio"]);

export function isWan3VideoModelId(modelId: string): boolean {
    const legacy = getLegacyModelId(modelId) ?? modelId;
    return legacy === "wan3.0-video" || legacy === "wan3.0-video-prime";
}

export const ORDERED_VIDEO_CANONICAL_IDS = new Set([
    "wan/wan3.0-video#video", "wan/wan3.0-video-prime#video",
    "happywan/happywan#video", "happywan/happywan-prime#video",
]);

export function isHappyWanVideoModelId(modelId: string): boolean {
    return modelId === "happywan" || modelId === "happywan-prime"
        || modelId === "happywan/happywan#video" || modelId === "happywan/happywan-prime#video";
}

export function isHappyWan4K(modelId: string, resolution: unknown): boolean {
    return resolution === "4K" && (modelId === "happywan-prime" || modelId === "happywan/happywan-prime#video");
}

export function happyWanRangeOptions(modelId: string, resolution: unknown): string[] {
    if (!isHappyWan4K(modelId, resolution)) return [];
    return catalogModel(modelId)?.params?.dynamicRange?.options ?? [];
}

export function happyWanRatioAllowed(resolution: unknown, mode: string | undefined, ratio: unknown): boolean {
    if (mode === "v2v") return ratio === undefined || ratio === "adaptive";
    const cinema = ratio === "UHD" || ratio === "DCI";
    if (resolution !== "4K") return !cinema;
    // 16:9 maps to the same 4K canvas as UHD; frames cannot request either.
    return mode !== "i2v" || (!cinema && ratio !== "16:9");
}

export function isOrderedVideoModelId(modelId: string): boolean {
    return isWan3VideoModelId(modelId) || isHappyWanVideoModelId(modelId);
}

export function orderedVideoCountsValid(modelId: string, roles: readonly string[]): boolean {
    const happy = isHappyWanVideoModelId(modelId);
    const videos = roles.filter(role => role === "reference_video").length;
    const audio = roles.filter(role => role === "reference_audio").length;
    return roles.length - audio - videos <= (happy ? 50 : 10)
        && videos <= (happy ? 10 : 5) && audio <= (happy ? 10 : 5);
}

export function validateOrderedVideoRoles(modelId: string, mode: string, roles: readonly string[], taskType?: unknown): boolean {
    if (!orderedVideoCountsValid(modelId, roles)) return false;
    if (mode === "t2v") return roles.length === 0;
    if (mode === "i2v") {
        if (roles.length === 1) return roles[0] === "first_frame" || isHappyWanVideoModelId(modelId) && roles[0] === "last_frame";
        return roles.length === 2 && roles[0] === "first_frame" && roles[1] === "last_frame";
    }
    const refs = roles.length > 0 && roles.every(role => ["reference_image", "reference_video", "reference_audio"].includes(role));
    if (mode === "r2v") return refs;
    return mode === "v2v" && isHappyWanVideoModelId(modelId) && refs && roles.includes("reference_video")
        && (taskType === "edit" || taskType === "extend" && roles.every(role => role === "reference_video"));
}

function catalogModel(modelId: string): Wan3CatalogModel | null {
    const legacy = getLegacyModelId(modelId) ?? modelId;
    return CATALOG.models[legacy] ?? null;
}

function validDuration(value: unknown, config: DurationConfig | null | undefined): boolean {
    if (typeof value !== "number" || !Number.isFinite(value)) return false;
    if (value === -1) return !!config?.supports_auto;
    if (!config || typeof config.min !== "number" || typeof config.max !== "number" || typeof config.step !== "number") return false;
    if (value < config.min || value > config.max) return false;
    const offset = (value - config.min) / config.step;
    return Number.isInteger(offset);
}

function validOption(value: unknown, options: string[] | undefined): boolean {
    return typeof value === "string" && !!options?.includes(value);
}

export function validateWan3GenerationParams(modelId: string, value: unknown, mode?: string): boolean {
    if (!isOrderedVideoModelId(modelId)) return false;
    if (mode === "v2v" && !isHappyWanVideoModelId(modelId)) return false;
    if (value === undefined) return mode !== "v2v";
    if (!value || typeof value !== "object" || Array.isArray(value)) return false;
    const record = value as Record<string, unknown>;
    const happy = isHappyWanVideoModelId(modelId);
    if (Object.keys(record).some(key => !ORDERED_PARAMS.has(key) && !(happy && (key === "reference_task_type" || key === "dynamic_range")))) return false;
    if (happy && !happyWanRatioAllowed(record.resolution, mode, record.ratio)) return false;
    if (record.dynamic_range === "hdr" && !isHappyWan4K(modelId, record.resolution)) return false;
    const taskType = record.reference_task_type;
    if (taskType !== undefined && (typeof taskType !== "string" || !["auto", "reference", "edit", "extend"].includes(taskType))) return false;
    if (happy && mode === "v2v" && taskType !== "edit" && taskType !== "extend") return false;
    if (mode && mode !== "v2v" && (taskType === "edit" || taskType === "extend")) return false;
    if (mode && mode !== "r2v" && taskType === "reference") return false;
    if ((taskType === "edit" || taskType === "extend") && record.ratio !== undefined && record.ratio !== "adaptive") return false;
    if (taskType === "edit" && record.duration !== undefined && record.duration !== -1) return false;
    const model = catalogModel(modelId);
    if (!model) return false;
    for (const [key, item] of Object.entries(record)) {
        if (key === "duration" && !validDuration(item, model.duration)) return false;
        if (key === "resolution" && !validOption(item, model.params?.resolution?.options)) return false;
        if (key === "dynamic_range" && !validOption(item, model.params?.dynamicRange?.options)) return false;
        if (key === "ratio" && !validOption(item, model.params?.ratio?.options)) return false;
        if (key === "seed" && (typeof item !== "number" || !Number.isSafeInteger(item) || (item < 0 && item !== -1) || item > 2147483647)) return false;
        if ((key === "prompt_extend" || key === "watermark" || key === "audio") && typeof item !== "boolean") return false;
    }
    return true;
}
