"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, Loader2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { toast } from "@/store/toastStore";
import type { LlmModelOption } from "@/lib/llmModels";

export interface StepModelOption {
    id: string;
    label: string;
}

interface StepModelSelectProps {
    label: string;
    value: string;
    options: ReadonlyArray<StepModelOption | LlmModelOption>;
    onSave: (value: string) => Promise<void>;
    disabled?: boolean;
    testId?: string;
    title?: string;
}

/** Compact step-header model selector. It commits through the caller's
 * confirmed readback path and keeps the previous display until that succeeds. */
export default function StepModelSelect({
    label,
    value,
    options,
    onSave,
    disabled = false,
    testId,
    title,
}: StepModelSelectProps) {
    const t = useTranslations("stepModels");
    const [saving, setSaving] = useState(false);
    const savingRef = useRef(false);
    const mountedRef = useRef(true);

    useEffect(() => {
        mountedRef.current = true;
        return () => { mountedRef.current = false; };
    }, []);

    const selectableOptions = useMemo(() => {
        if (value && !options.some(option => option.id === value)) {
            return [{ id: value, label: value }, ...options];
        }
        return options;
    }, [options, value]);
    const selectedLabel = selectableOptions.find(option => option.id === value)?.label ?? value;

    const handleChange = async (next: string) => {
        if (savingRef.current || disabled || next === value) return;
        savingRef.current = true;
        setSaving(true);
        try {
            await onSave(next);
        } catch (error) {
            console.error("Failed to save step model:", error);
            if (mountedRef.current) toast.error(t("saveFailed"));
        } finally {
            if (mountedRef.current) setSaving(false);
            savingRef.current = false;
        }
    };

    return (
        <label
            className="inline-flex items-center gap-1.5 rounded-full border border-primary/25 bg-surface-inset px-2.5 py-1 font-mono text-[0.59375rem] text-text-secondary transition-colors hover:border-primary/50 focus-within:border-primary/60 focus-within:ring-2 focus-within:ring-primary/55"
            title={title ?? selectedLabel}
        >
            <span className="text-text-muted">{label}</span>
            <select
                aria-label={label}
                data-testid={testId}
                value={value}
                disabled={disabled || saving}
                onChange={(event) => void handleChange(event.target.value)}
                className="max-w-[11.5rem] cursor-pointer appearance-none bg-transparent text-primary outline-none disabled:cursor-not-allowed disabled:opacity-50"
            >
                {selectableOptions.map((option) => (
                    <option key={option.id} value={option.id} className="bg-surface text-foreground">
                        {option.label}
                    </option>
                ))}
            </select>
            {saving
                ? <Loader2 size={10} className="animate-spin text-primary" aria-hidden="true" />
                : <ChevronDown size={10} className="shrink-0 text-primary/70" aria-hidden="true" />}
        </label>
    );
}
