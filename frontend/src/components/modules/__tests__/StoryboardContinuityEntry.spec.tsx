import type { ComponentProps } from 'react';
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import axios from 'axios';
import { toast } from '@/store/toastStore';
import { useProjectStore } from '@/store/projectStore';
import { renderWithIntl } from '../../series/__tests__/test-utils';
import StoryboardR2V from '../StoryboardR2V';
import ShotCard from '../storyboard-r2v/ShotCard';
import { ack, project } from './frame-command-fixtures';

vi.mock('axios', () => ({ default: { post: vi.fn(), put: vi.fn(), delete: vi.fn(), get: vi.fn(), patch: vi.fn() } }));
vi.mock('../storyboard-r2v/ShotCard', () => ({
    T2I_HISTORY_LIMIT: 10,
    default: (p: ComponentProps<typeof ShotCard>) => <section data-testid="shot" aria-label={p.shot.id}>
        <button disabled={p.structureDisabled || p.index === p.totalShots - 1} onClick={p.onMoveDown}>down</button>
    </section>,
}));
vi.mock('../storyboard-r2v/AssetDrawer', () => ({ default: () => null }));
vi.mock('../storyboard-r2v/StoryboardGenerateDialog', () => ({ default: () => null }));
vi.mock('../storyboard-r2v/shot-panel/TaskQueuePanel', () => ({ default: () => null }));
vi.mock('../storyboard-r2v/ShotContinuityPanel', () => ({
    default: ({ isOpen, projectId, onClose }: {
        isOpen: boolean; projectId: string; onClose: () => void;
        onScriptCommitted?: (script: unknown) => void;
    }) => isOpen ? (
        <div role="dialog" aria-label="continuity-mock" data-project={projectId}>
            <button type="button" onClick={onClose}>close-continuity</button>
        </div>
    ) : null,
}));

beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    useProjectStore.setState({
        projects: [project()], currentProject: project(), runningOps: {},
        readWatermarks: {}, renderingFrames: new Set(),
    });
});

afterEach(() => {
    vi.restoreAllMocks();
});

describe('StoryboardR2V continuity entry', () => {
    it('opens and closes the continuity panel from the storyboard header', () => {
        renderWithIntl(<StoryboardR2V />);
        const trigger = screen.getByTestId('storyboard-continuity-open');
        expect(trigger).toHaveAccessibleName('镜头衔接');
        fireEvent.click(trigger);
        const dialog = screen.getByRole('dialog', { name: 'continuity-mock' });
        expect(dialog).toHaveAttribute('data-project', 'a');
        fireEvent.click(within(dialog).getByRole('button', { name: 'close-continuity' }));
        expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });

    it('warns that continuity links need review after reordering shots', async () => {
        const warning = vi.spyOn(toast, 'warning').mockImplementation(() => '');
        vi.mocked(axios.put).mockResolvedValueOnce({
            data: {
                ...ack([{ ...project().frames[1] }, { ...project().frames[0] }]),
                continuity_links: [{ from_frame_id: 'f1', to_frame_id: 'f2' }],
            },
        });
        renderWithIntl(<StoryboardR2V />);
        const firstShot = screen.getAllByTestId('shot')[0];
        await act(async () => {
            fireEvent.click(within(firstShot).getByRole('button', { name: 'down' }));
        });
        await waitFor(() => expect(warning).toHaveBeenCalledWith(
            '重排后存在失效衔接，请在“镜头衔接”中复核。',
        ));
        expect(axios.put).toHaveBeenCalledWith(
            expect.stringContaining('/projects/a/frames/reorder'),
            { frame_ids: ['f2', 'f1'] },
        );
    });
});
