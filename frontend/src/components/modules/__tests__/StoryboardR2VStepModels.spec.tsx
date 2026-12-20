import type { ComponentProps } from 'react';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import axios from 'axios';
import ToastContainer from '@/components/shared/ToastContainer';
import { renderWithIntl } from '../../series/__tests__/test-utils';
import { IMAGE_MODELS, useProjectStore, type Project } from '@/store/projectStore';
import { useToastStore } from '@/store/toastStore';
import { VIDEO_R2V_MODELS } from '@/lib/modelCatalog';
import StoryboardR2V from '../StoryboardR2V';
import type ShotCard from '../storyboard-r2v/ShotCard';
import type StoryboardGenerateDialog from '../storyboard-r2v/StoryboardGenerateDialog';
import { ack, enriched, frame, project } from './frame-command-fixtures';

vi.mock('axios', () => ({ default: { post: vi.fn(), put: vi.fn(), delete: vi.fn(), get: vi.fn(), patch: vi.fn() } }));
vi.mock('../storyboard-r2v/ShotCard', () => ({
    T2I_HISTORY_LIMIT: 10,
    default: (p: ComponentProps<typeof ShotCard>) => <section aria-label={p.shot.id}>
        <textarea aria-label="prompt" value={p.shot.prompt} onChange={event => p.onUpdatePrompt(event.target.value)} />
    </section>,
}));
vi.mock('../storyboard-r2v/StoryboardGenerateDialog', () => ({ default: () => null }));
vi.mock('../storyboard-r2v/AssetDrawer', () => ({ default: () => null }));
vi.mock('../storyboard-r2v/shot-panel/TaskQueuePanel', () => ({ default: () => null }));

const promptConfig = (patch: Record<string, string> = {}) => ({
    storyboard_polish: 'keep story',
    video_polish: 'keep video',
    r2v_polish: 'keep r2v',
    entity_extraction: 'keep extract',
    style_analysis: 'keep style prompt',
    storyboard_extraction: 'keep storyboard extract',
    polish_model: 'qwen3.6-plus',
    analysis_model: 'MiniMax-M4',
    style_model: '',
    storyboard_model: '',
    ...patch,
});
const modelSettings = (patch: Record<string, string> = {}) => ({
    t2i_model: 'wan2.7-image-pro',
    i2i_model: 'wan2.7-image-pro',
    image_model: 'wan2.7-image-pro',
    i2v_model: 'happyhorse-1.1-i2v',
    r2v_model: VIDEO_R2V_MODELS[0]?.id ?? 'happyhorse-1.1-r2v',
    character_aspect_ratio: '1:1',
    scene_aspect_ratio: '16:9',
    prop_aspect_ratio: '1:1',
    storyboard_aspect_ratio: '16:9',
    ...patch,
});

const initialPrompt = promptConfig();
const initialSettings = modelSettings();

function raw(revision: number, patch: Record<string, unknown> = {}) {
    return { ...ack([frame('f1')], 'a', revision), prompt_config: initialPrompt, model_settings: initialSettings, ...patch };
}

function seed(revision = 3) {
    const value: Project = {
        ...project('a', revision),
        frames: [frame('f1')],
        prompt_config: initialPrompt,
        model_settings: initialSettings,
    };
    useProjectStore.setState({
        projects: [value],
        currentProject: value,
        currentSeries: null,
        readWatermarks: {},
        runningOps: {},
        generatingTasks: [],
        renderingFrames: new Set(),
    });
}

function installServer() {
    let revision = 3;
    let prompt = promptConfig();
    let settings = modelSettings();
    let frames = [frame('f1')] as unknown as Array<Record<string, unknown>>;
    const makeRaw = (patch: Record<string, unknown> = {}) => ({
        ...raw(revision, { prompt_config: prompt, model_settings: settings, ...patch }),
        frames,
    });
    vi.mocked(axios.get).mockImplementation(async (url) => {
        const value = String(url);
        if (value.endsWith('/projects/a/prompt_config')) {
            return { data: { revision, prompt_config: prompt, defaults: {} } };
        }
        if (value.endsWith('/projects/a')) {
            return { data: enriched(makeRaw()) };
        }
        return { data: {} };
    });
    vi.mocked(axios.put).mockImplementation(async (url, body) => {
        if (!String(url).endsWith('/projects/a/prompt_config')) throw new Error(`unexpected PUT ${url}`);
        revision += 1;
        prompt = { ...prompt, ...(body as Record<string, string>) };
        return { data: makeRaw() };
    });
    vi.mocked(axios.post).mockImplementation(async (url, body) => {
        if (String(url).endsWith('/projects/a/frames/update')) {
            const patch = body as Record<string, unknown>;
            revision += 1;
            frames = frames.map(item => item.id === patch.frame_id ? { ...item, ...patch } : item);
            return { data: makeRaw() };
        }
        if (!String(url).endsWith('/projects/a/model_settings')) throw new Error(`unexpected POST ${url}`);
        revision += 1;
        for (const [key, value] of Object.entries(body as Record<string, unknown>)) {
            if (typeof value === 'string' && value) settings = { ...settings, [key]: value };
        }
        return { data: makeRaw() };
    });
}

beforeEach(() => {
    vi.resetAllMocks();
    localStorage.clear();
    useToastStore.getState().clear();
    seed();
    installServer();
});

describe('Storyboard step model selection', () => {
    it('keeps all storyboard step model selectors enabled while frames or video tasks are pending', () => {
        const busy: Project = {
            ...project('a', 3),
            frames: [{ ...frame('f1'), status: 'pending' } as any],
            video_tasks: [{ id: 'v1', frame_id: 'f1', status: 'pending' } as any],
            prompt_config: initialPrompt,
            model_settings: initialSettings,
        };
        useProjectStore.setState({ projects: [busy], currentProject: busy });

        renderWithIntl(<StoryboardR2V />);

        expect(screen.getByTestId('step-model-storyboard')).toBeEnabled();
        expect(screen.getByTestId('step-model-storyboard-image')).toBeEnabled();
        expect(screen.getByTestId('step-model-video')).toBeEnabled();
    });

    it('flushes an unsaved frame edit before saving a step model', async () => {
        renderWithIntl(<><StoryboardR2V /><ToastContainer /></>);
        fireEvent.change(screen.getByLabelText('prompt'), { target: { value: 'edited prompt' } });
        expect(screen.getByTestId('step-model-storyboard')).toBeEnabled();

        fireEvent.change(screen.getByTestId('step-model-storyboard'), { target: { value: 'DeepSeek-Flash' } });

        await waitFor(() => expect(axios.put).toHaveBeenCalledTimes(1));
        expect(axios.post).toHaveBeenCalledWith(
            expect.stringMatching(/\/projects\/a\/frames\/update$/),
            expect.objectContaining({ frame_id: 'f1', visual_description: 'edited prompt', expected_revision: 3 }),
        );
        const postCalls = vi.mocked(axios.post).mock.calls;
        const frameCallIndex = postCalls.findIndex(([url]) => String(url).endsWith('/frames/update'));
        expect(frameCallIndex).toBeGreaterThanOrEqual(0);
        expect(vi.mocked(axios.put).mock.invocationCallOrder[0]).toBeGreaterThan(
            vi.mocked(axios.post).mock.invocationCallOrder[frameCallIndex],
        );
    });

    it('saves storyboard_model without losing other prompt fields and shows the readback value', async () => {
        renderWithIntl(<><StoryboardR2V /><ToastContainer /></>);
        fireEvent.change(screen.getByTestId('step-model-storyboard'), { target: { value: 'DeepSeek-Flash' } });

        await waitFor(() => expect(axios.put).toHaveBeenCalledTimes(1));
        const [url, body] = vi.mocked(axios.put).mock.calls[0];
        expect(String(url)).toMatch(/\/projects\/a\/prompt_config$/);
        expect(body).toEqual(expect.objectContaining({
            storyboard_polish: 'keep story',
            entity_extraction: 'keep extract',
            style_analysis: 'keep style prompt',
            analysis_model: 'MiniMax-M4',
            style_model: '',
            storyboard_model: 'DeepSeek-Flash',
        }));
        await waitFor(() => expect(useProjectStore.getState().currentProject?.prompt_config?.storyboard_model).toBe('DeepSeek-Flash'));
        expect(screen.getByTestId('step-model-storyboard')).toHaveValue('DeepSeek-Flash');
    });

    it('persists the storyboard image model as i2i_model', async () => {
        const selected = IMAGE_MODELS.find(model => model.id !== initialSettings.i2i_model)!.id;
        renderWithIntl(<><StoryboardR2V /><ToastContainer /></>);
        fireEvent.change(screen.getByTestId('step-model-storyboard-image'), { target: { value: selected } });

        await waitFor(() => expect(axios.post).toHaveBeenCalledTimes(1));
        const [url, body] = vi.mocked(axios.post).mock.calls[0];
        expect(String(url)).toMatch(/\/projects\/a\/model_settings$/);
        expect(body).toEqual(expect.objectContaining({ i2i_model: selected }));
        await waitFor(() => expect(useProjectStore.getState().currentProject?.model_settings?.i2i_model).toBe(selected));
        expect(screen.getByTestId('step-model-storyboard-image')).toHaveValue(selected);
    });

    it('persists the active video workflow model and caches it locally', async () => {
        const initial = initialSettings.r2v_model;
        const target = VIDEO_R2V_MODELS.find(model => model.id !== initial)!.id;
        renderWithIntl(<><StoryboardR2V /><ToastContainer /></>);
        fireEvent.change(screen.getByTestId('step-model-video'), { target: { value: target } });

        await waitFor(() => expect(axios.post).toHaveBeenCalledTimes(1));
        const [url, body] = vi.mocked(axios.post).mock.calls[0];
        expect(String(url)).toMatch(/\/projects\/a\/model_settings$/);
        expect(body).toEqual(expect.objectContaining({ r2v_model: target }));
        await waitFor(() => expect(useProjectStore.getState().currentProject?.model_settings?.r2v_model).toBe(target));
        expect(localStorage.getItem('storyboard-r2v-r2v-model')).toBe(target);
        expect(screen.getByTestId('step-model-video')).toHaveValue(target);
    });
});
