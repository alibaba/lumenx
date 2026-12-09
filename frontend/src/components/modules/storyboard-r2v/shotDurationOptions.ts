import type { DurationConfig } from "@/lib/modelCatalog";

export function shotDurationOptions(config: DurationConfig | undefined, resolution?: string): number[] {
    if (config?.type === "fixed") return [config.value];
    if (config?.type === "buttons") {
        return config.options_by_resolution?.[resolution?.toUpperCase() ?? ""] ?? config.options;
    }
    if (config?.type === "slider") {
        return Array.from({ length: Math.floor((config.max - config.min) / config.step) + 1 },
            (_, index) => config.min + index * config.step);
    }
    return [];
}
