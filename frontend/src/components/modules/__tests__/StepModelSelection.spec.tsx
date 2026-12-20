import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { renderWithIntl } from '../../series/__tests__/test-utils';
import { LightboxProvider } from '@/components/shared/preview/LightboxProvider';
import ToastContainer from '@/components/shared/ToastContainer';
import { api } from '@/lib/api';
import { getRuntimeEnvironment } from '@/lib/runtimeEnvironment';
import { useProjectStore, IMAGE_MODELS, type Project } from '@/store/projectStore';
import { useScriptDraftStore } from '@/store/scriptDraftStore';
import { useToastStore } from '@/store/toastStore';
import ScriptProcessor from '../ScriptProcessor';
import ArtDirection from '../ArtDirection';
import Cast from '../Cast';
import { ack, enriched, frame, project } from './frame-command-fixtures';

vi.mock('@/lib/api', () => ({
    API_URL: 'http://test.invalid',
    crudApi: {},
    api: {
        updateScriptText: vi.fn(),
        getProject: vi.fn(),
        getNextEpisodeHook: vi.fn(async () => ({ has_text: false, hook: null, stale: false })),
        getPreviousEpisodeSummary: vi.fn(async () => ({ has_previous: false })),
        getPromptConfig: vi.fn(),
        updatePromptConfig: vi.fn(),
        updateModelSettings: vi.fn(),
        getSeries: vi.fn(),
        getStylePresets: vi.fn(),
        analyzeScriptForStyles: vi.fn(),
        saveArtDirection: vi.fn(),
        clearProjectArtDirection: vi.fn(),
    },
}));

const envKey = () => getRuntimeEnvironment()!.key;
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
    r2v_model: 'happyhorse-1.1-r2v',
    character_aspect_ratio: '1:1',
    scene_aspect_ratio: '16:9',
    prop_aspect_ratio: '1:1',
    storyboard_aspect_ratio: '16:9',
    ...patch,
});

function rawRevision(revision: number, patch: Record<string, unknown> = {}) {
    return {
        ...ack([frame('f1')], 'a', revision),
        prompt_config: promptConfig(),
        model_settings: modelSettings(),
        ...patch,
    };
}

function storedProject(revision: number, patch: Partial<Project> = {}): Project {
    return {
        ...project('a', revision),
        prompt_config: promptConfig(),
        model_settings: modelSettings(),
        ...patch,
    };
}

function seed(value: Project) {
    useProjectStore.setState({
        projects: [value],
        currentProject: value,
        currentSeries: null,
        readWatermarks: {},
        runningOps: {},
        generatingTasks: [],
        isAnalyzing: false,
    });
}

beforeEach(() => {
    vi.resetAllMocks();
    localStorage.clear();
    useToastStore.getState().clear();
    useScriptDraftStore.setState({ drafts: {} });
    seed(storedProject(7));
    vi.mocked(api.getNextEpisodeHook).mockResolvedValue({ has_text: false, hook: null, stale: false });
    vi.mocked(api.getPreviousEpisodeSummary).mockResolvedValue({ has_previous: false, previous_episode_id: null, previous_episode_title: null, raw_snippet: '', ai_summary: null, ai_summary_stale: false });
    vi.mocked(api.getSeries).mockResolvedValue({ id: 's', revision: 4, title: 'Series', art_direction: null });
    vi.mocked(api.getStylePresets).mockResolvedValue({ presets: [], categories: [] });
    vi.mocked(api.analyzeScriptForStyles).mockResolvedValue({ recommendations: [] });
});

describe('Script step model selection', () => {
    it('flushes a dirty script draft before saving analysis_model and preserves other prompt fields', async () => {
        const savedText = '新的原文';
        const savedPrompt = promptConfig({ analysis_model: 'DeepSeek-Flash', entity_extraction: 'keep extract' });
        vi.mocked(api.updateScriptText).mockResolvedValue({ ...rawRevision(8), original_text: savedText });
        vi.mocked(api.getPromptConfig).mockResolvedValue({ revision: 7, prompt_config: promptConfig() });
        vi.mocked(api.updatePromptConfig).mockResolvedValue({
            ...rawRevision(9), original_text: savedText, prompt_config: savedPrompt,
        });
        vi.mocked(api.getProject).mockResolvedValue(enriched({
            ...rawRevision(9), original_text: savedText, prompt_config: savedPrompt,
        }));

        renderWithIntl(<><ScriptProcessor /><ToastContainer /></>);
        fireEvent.change(screen.getByRole('textbox'), { target: { value: savedText } });
        fireEvent.change(screen.getByTestId('step-model-analysis'), { target: { value: 'DeepSeek-Flash' } });

        await waitFor(() => expect(api.updatePromptConfig).toHaveBeenCalledTimes(1));
        expect(api.updateScriptText).toHaveBeenCalledWith('a', savedText, 7);
        expect(vi.mocked(api.updateScriptText).mock.invocationCallOrder[0])
            .toBeLessThan(vi.mocked(api.updatePromptConfig).mock.invocationCallOrder[0]);
        expect(api.updatePromptConfig).toHaveBeenCalledWith('a', expect.objectContaining({
            storyboard_polish: 'keep story',
            video_polish: 'keep video',
            r2v_polish: 'keep r2v',
            entity_extraction: 'keep extract',
            style_analysis: 'keep style prompt',
            storyboard_extraction: 'keep storyboard extract',
            polish_model: 'qwen3.6-plus',
            analysis_model: 'DeepSeek-Flash',
            style_model: '',
            storyboard_model: '',
        }));
        expect(screen.getByTestId('step-model-analysis')).toHaveValue('DeepSeek-Flash');
        expect(useProjectStore.getState().currentProject?.prompt_config?.analysis_model).toBe('DeepSeek-Flash');
        expect(useProjectStore.getState().currentProject?.prompt_config?.entity_extraction).toBe('keep extract');
    });

    it('does not claim success when the committed prompt readback does not match', async () => {
        vi.mocked(api.getPromptConfig).mockResolvedValue({ revision: 7, prompt_config: promptConfig() });
        vi.mocked(api.updatePromptConfig).mockResolvedValue({
            ...rawRevision(9), prompt_config: promptConfig({ analysis_model: 'DeepSeek-Flash' }),
        });
        vi.mocked(api.getProject).mockResolvedValue(enriched({
            ...rawRevision(9), prompt_config: promptConfig({ analysis_model: 'MiniMax-M4' }),
        }));

        renderWithIntl(<><ScriptProcessor /><ToastContainer /></>);
        fireEvent.change(screen.getByTestId('step-model-analysis'), { target: { value: 'DeepSeek-Flash' } });

        await waitFor(() => expect(api.getProject).toHaveBeenCalledTimes(1));
        await waitFor(() => expect(useToastStore.getState().toasts.some(item => item.kind === 'error')).toBe(true));
        expect(screen.getByTestId('step-model-analysis')).toHaveValue('MiniMax-M4');
        expect(useProjectStore.getState().currentProject?.prompt_config?.analysis_model).toBe('MiniMax-M4');
    });

    it('does not save the model when a dirty script draft cannot be flushed', async () => {
        vi.mocked(api.updateScriptText).mockRejectedValue({ response: { status: 503 } });
        renderWithIntl(<><ScriptProcessor /><ToastContainer /></>);
        fireEvent.change(screen.getByRole('textbox'), { target: { value: '不能丢的草稿' } });
        fireEvent.change(screen.getByTestId('step-model-analysis'), { target: { value: 'DeepSeek-Flash' } });

        await waitFor(() => expect(api.updateScriptText).toHaveBeenCalledTimes(1));
        await waitFor(() => expect(useToastStore.getState().toasts.some(item => item.kind === 'error')).toBe(true));
        expect(api.updatePromptConfig).not.toHaveBeenCalled();
        expect(screen.getByRole('textbox')).toHaveValue('不能丢的草稿');
        expect(screen.getByTestId('step-model-analysis')).toHaveValue('MiniMax-M4');
    });
});

describe('Style step model selection', () => {
    const style = { id: 'p', name: 'Project style', positive_prompt: 'ink', negative_prompt: '', is_custom: false };

    function styleProject(revision = 2) {
        return storedProject(revision, {
            series_id: 's',
            read_versions: { project: revision, series: { id: 's', revision: 4 }, library: 1 },
            art_direction: { selected_style_id: 'p', style_config: style, custom_styles: [], ai_recommendations: [] },
        });
    }

    it('persists style_model through prompt config readback', async () => {
        seed(styleProject());
        const savedPrompt = promptConfig({ style_model: 'MiniMax-M4' });
        vi.mocked(api.getPromptConfig).mockResolvedValue({ revision: 2, prompt_config: promptConfig() });
        vi.mocked(api.updatePromptConfig).mockResolvedValue({ ...rawRevision(3, { series_id: 's' }), prompt_config: savedPrompt });
        vi.mocked(api.getProject).mockResolvedValue(enriched({
            ...rawRevision(3, { series_id: 's' }), prompt_config: savedPrompt,
        }, 1, 4));

        renderWithIntl(<><ArtDirection /><ToastContainer /></>);
        fireEvent.change(await screen.findByTestId('step-model-style'), { target: { value: 'MiniMax-M4' } });

        await waitFor(() => expect(api.updatePromptConfig).toHaveBeenCalledWith('a', expect.objectContaining({
            style_analysis: 'keep style prompt',
            analysis_model: 'MiniMax-M4',
            style_model: 'MiniMax-M4',
        })));
        await waitFor(() => expect(useProjectStore.getState().currentProject?.prompt_config?.style_model).toBe('MiniMax-M4'));
        expect(screen.getByTestId('step-model-style')).toHaveValue('MiniMax-M4');
    });

    it('rebases a dirty style draft onto the model-save revision before applying', async () => {
        seed(styleProject());
        const savedPrompt = promptConfig({ style_model: 'MiniMax-M4' });
        vi.mocked(api.getPromptConfig).mockResolvedValue({ revision: 2, prompt_config: promptConfig() });
        vi.mocked(api.updatePromptConfig).mockResolvedValue({ ...rawRevision(3, { series_id: 's' }), prompt_config: savedPrompt });
        vi.mocked(api.saveArtDirection).mockResolvedValue({
            ...rawRevision(4, { series_id: 's' }),
            art_direction: { selected_style_id: 'p', style_config: style, custom_styles: [], ai_recommendations: [] },
        });
        const artDirection = { selected_style_id: 'p', style_config: style, custom_styles: [], ai_recommendations: [] };
        vi.mocked(api.getProject)
            .mockResolvedValueOnce(enriched({
                ...rawRevision(3, { series_id: 's' }), prompt_config: savedPrompt, art_direction: artDirection,
            }, 1, 4))
            .mockResolvedValueOnce(enriched({
                ...rawRevision(4, { series_id: 's' }), prompt_config: savedPrompt, art_direction: artDirection,
            }, 1, 4));

        renderWithIntl(<><ArtDirection /><ToastContainer /></>);
        fireEvent.click(await screen.findByRole('button', { name: '分析剧本' }));
        await waitFor(() => expect(api.analyzeScriptForStyles).toHaveBeenCalledTimes(1));
        fireEvent.change(screen.getByTestId('step-model-style'), { target: { value: 'MiniMax-M4' } });
        await waitFor(() => expect(useProjectStore.getState().currentProject?.revision).toBe(3));
        fireEvent.click(screen.getByRole('button', { name: '应用并继续' }));

        await waitFor(() => expect(api.saveArtDirection).toHaveBeenCalledTimes(1));
        expect(vi.mocked(api.saveArtDirection).mock.calls[0][5]).toBe(3);
    });
});

describe('Cast step model selection', () => {
    it('persists the default t2i_model and confirms it in the store', async () => {
        const selected = IMAGE_MODELS.find(model => model.id !== modelSettings().t2i_model)!.id;
        const savedSettings = modelSettings({ t2i_model: selected });
        const castProject = storedProject(3, {
            characters: [{ id: 'c1', name: '甲', source: 'episode' }],
            scenes: [],
            props: [],
        });
        seed(castProject);
        vi.mocked(api.updateModelSettings).mockResolvedValue(rawRevision(4, { model_settings: savedSettings }));
        vi.mocked(api.getProject).mockResolvedValue(enriched(rawRevision(4, { model_settings: savedSettings })));

        renderWithIntl(<LightboxProvider><Cast /><ToastContainer /></LightboxProvider>);
        fireEvent.change(screen.getByTestId('step-model-cast-image'), { target: { value: selected } });

        await waitFor(() => expect(api.updateModelSettings).toHaveBeenCalledTimes(1));
        expect(vi.mocked(api.updateModelSettings).mock.calls[0][1]).toBe(selected);
        await waitFor(() => expect(useProjectStore.getState().currentProject?.model_settings?.t2i_model).toBe(selected));
        expect(screen.getByTestId('step-model-cast-image')).toHaveValue(selected);
    });
});
