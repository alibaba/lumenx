import { api } from '@/lib/api';
import { frameCommandSnapshot } from '@/lib/frameCommandSnapshot';
import { ProjectReadbackError, readProjectOnce } from '@/lib/projectReadback';
import type { Project } from '@/store/projectStore';

export type PromptModelField = 'polish_model' | 'analysis_model' | 'style_model' | 'storyboard_model';
export type ProjectModelSettingField = 't2i_model' | 'i2i_model' | 'i2v_model' | 'r2v_model';

const PROMPT_TEXT_FIELDS = [
    'storyboard_polish',
    'video_polish',
    'r2v_polish',
    'entity_extraction',
    'style_analysis',
    'storyboard_extraction',
] as const;
const PROMPT_MODEL_FIELDS: PromptModelField[] = ['polish_model', 'analysis_model', 'style_model', 'storyboard_model'];

interface SaveOptions {
    isCurrent?: () => boolean;
}

function readbackOptions(options?: SaveOptions) {
    return options?.isCurrent ? { isCurrent: () => options.isCurrent!() } : {};
}

/** Persist one prompt model while preserving every other prompt/model field. */
export async function savePromptModel(
    projectId: string,
    field: PromptModelField,
    value: string,
    options?: SaveOptions,
): Promise<Project> {
    const current = await api.getPromptConfig(projectId);
    const serverConfig = (current?.prompt_config ?? {}) as Record<string, unknown>;
    const payload: Record<string, string> = {};
    for (const key of PROMPT_TEXT_FIELDS) {
        payload[key] = typeof serverConfig[key] === 'string' ? serverConfig[key] as string : '';
    }
    for (const key of PROMPT_MODEL_FIELDS) {
        payload[key] = typeof serverConfig[key] === 'string' ? serverConfig[key] as string : '';
    }
    payload[field] = value;

    const ack = await api.updatePromptConfig(projectId, payload);
    const parsed = frameCommandSnapshot(projectId, ack);
    const snapshot = await readProjectOnce(projectId, parsed.revision, readbackOptions(options));
    const committed = (snapshot.prompt_config as Record<string, unknown> | undefined)?.[field];
    if ((typeof committed === 'string' ? committed : '') !== value) {
        throw new ProjectReadbackError('Prompt model readback did not match the saved value');
    }
    return snapshot;
}

/** Persist one project image/video default and verify the committed readback. */
export async function saveProjectModelSetting(
    projectId: string,
    field: ProjectModelSettingField,
    value: string,
    options?: SaveOptions,
): Promise<Project> {
    const ack = await api.updateModelSettings(
        projectId,
        field === 't2i_model' ? value : undefined,
        field === 'i2i_model' ? value : undefined,
        field === 'i2v_model' ? value : undefined,
        undefined,
        undefined,
        undefined,
        undefined,
        undefined,
        field === 'r2v_model' ? value : undefined,
    );
    const parsed = frameCommandSnapshot(projectId, ack);
    const snapshot = await readProjectOnce(projectId, parsed.revision, readbackOptions(options));
    const settings = snapshot.model_settings as Record<string, unknown> | undefined;
    if (settings?.[field] !== value) {
        throw new ProjectReadbackError('Model setting readback did not match the saved value');
    }
    return snapshot;
}
