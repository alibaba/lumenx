import { fireEvent, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { api, type VideoTask } from '@/lib/api';
import { renderWithIntl } from '../../series/__tests__/test-utils';
import XiangongyunWebUI from '../storyboard-r2v/XiangongyunWebUI';

it('hands off manually and reports the measured size of the imported original', async () => {
    const importVideo = vi.spyOn(api, 'importShotVideo').mockResolvedValue({
        imported_video: { stream_duration: 15, width: 1344, height: 756, fps: 24 },
    } as VideoTask);
    const automatic = vi.spyOn(api, 'batchGenerateXiangongyun');
    const onImported = vi.fn().mockResolvedValue(undefined);
    try {
        renderWithIntl(<XiangongyunWebUI projectId="p" frameId="f" prompt="Toy train" duration={5} ratio="16:9"
            makeReadGuard={() => () => true} onImported={onImported} />);
        fireEvent.click(screen.getByText('用仙宫云 WebUI 出片／导入原片'));
        expect(screen.getByRole('link', { name: '打开 WebUI 镜像页' })).toHaveAttribute('href', expect.stringContaining('xiangongyun.com'));
        expect(screen.getByRole('link', { name: '打开 WebUI 镜像页' }).getAttribute('href')).not.toMatch(/[0-9a-f]{8}-[0-9a-f]{4}-/);
        fireEvent.change(screen.getByLabelText('时长'), { target: { value: '15' } });
        expect((screen.getByLabelText('复制参数和提示词', { selector: 'textarea' }) as HTMLTextAreaElement).value).toContain('15 秒一镜到底');
        const file = new File(['fixture'], 'original.mp4', { type: 'video/mp4' });
        fireEvent.change(screen.getByLabelText('导入原始 MP4'), { target: { files: [file] } });
        expect(await screen.findByText(/已导入候选/)).toHaveTextContent('1344 × 756');
        expect(screen.queryByText(/实测未确认同时符合所选时长/)).not.toBeInTheDocument();
        expect(importVideo).toHaveBeenCalledWith('p', 'f', file);
        expect(onImported).toHaveBeenCalledOnce();
        expect(automatic).not.toHaveBeenCalled();
    } finally {
        importVideo.mockRestore();
        automatic.mockRestore();
    }
});

it('warns when the imported original misses the requested duration', async () => {
    const importVideo = vi.spyOn(api, 'importShotVideo').mockResolvedValue({
        imported_video: { stream_duration: 12, width: 1344, height: 756, fps: 24 },
    } as VideoTask);
    try {
        renderWithIntl(<XiangongyunWebUI projectId="p" frameId="f" prompt="Toy train" duration={15} ratio="16:9"
            makeReadGuard={() => () => true} onImported={vi.fn().mockResolvedValue(undefined)} />);
        fireEvent.click(screen.getByText('用仙宫云 WebUI 出片／导入原片'));
        const file = new File(['fixture'], 'original.mp4', { type: 'video/mp4' });
        fireEvent.change(screen.getByLabelText('导入原始 MP4'), { target: { files: [file] } });
        expect(await screen.findByText(/实测未确认同时符合所选时长/)).toBeInTheDocument();
    } finally {
        importVideo.mockRestore();
    }
});
