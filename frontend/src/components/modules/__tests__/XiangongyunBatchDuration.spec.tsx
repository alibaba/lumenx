import { fireEvent, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { api } from '@/lib/api';
import { renderWithIntl } from '../../series/__tests__/test-utils';
import XiangongyunBatchBar from '../storyboard-r2v/XiangongyunBatchBar';

it('blocks unsaved edits then submits each selected shot’s duration and explicit single-take direction', async () => {
    const status = vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue({
        verified: true, balance: 10, instances: [{ id: "i", name: "H3", gpu_model: "4090", status: "running" }], active_batch: null,
        capability: { account_bound: true, contract_configured: true, matching_instance: true, inference_ready: true, standalone: false },
    });
    const submit = vi.spyOn(api, 'batchGenerateXiangongyun').mockResolvedValue({
        batch_id: 'batch', instance_id: 'instance', total_count: 2, task_ids: ['t1', 't2'], tasks: [], status: 'booting',
    });
    const props = {
        projectId: 'p', selectedShotIds: ['a', 'b'], totalShotsCount: 2, currentModel: 'xiangongyun-h3-i2v',
        onSelectAllShots: vi.fn(), onClearSelection: vi.fn(),
        shots: [{ id: 'a', prompt: 'First', imageUrl: '/first.png' }, { id: 'b', prompt: 'Second', imageUrl: '/second.png' }],
        resolveShotSettings: (id: string) => id === 'a'
            ? { duration: 4, resolution: '768p' }
            : { duration: 15, resolution: '1080p', singleShot: true },
    };
    try {
        const view = renderWithIntl(<XiangongyunBatchBar {...props} blockedReason="正在保存" />);
        const button = screen.getByRole('button', { name: /批量生成/ });
        expect(button).toBeDisabled();
        fireEvent.click(button);
        expect(submit).not.toHaveBeenCalled();
        await screen.findByText(/推理已就绪/);
        view.rerender(<XiangongyunBatchBar {...props} />);
        fireEvent.click(button);
        await waitFor(() => expect(submit).toHaveBeenCalledOnce());
        expect(submit).toHaveBeenCalledWith('p', expect.objectContaining({ items: [
            expect.objectContaining({ frame_id: 'a', duration: 4, resolution: '768p', prompt: 'First' }),
            expect.objectContaining({ frame_id: 'b', duration: 15, resolution: '1080p', prompt: expect.stringContaining('One continuous take') }),
        ] }));
    } finally {
        status.mockRestore();
        submit.mockRestore();
    }
});

it('sends the saved active storyboard image as an R2V reference when no asset tag exists', async () => {
    const status = vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue({
        verified: true, balance: 10, instances: [{ id: "i", name: "H3", gpu_model: "4090", status: "shutdown" }], active_batch: null,
        capability: { account_bound: true, contract_configured: true, matching_instance: true, inference_ready: false, standalone: false },
    });
    const submit = vi.spyOn(api, 'batchGenerateXiangongyun').mockResolvedValue({
        batch_id: 'batch', instance_id: 'instance', total_count: 1, task_ids: ['t1'], tasks: [], status: 'queued',
    });
    const props = {
        projectId: 'p', selectedShotIds: ['a'], totalShotsCount: 1, currentModel: 'xiangongyun-h3-r2v',
        onSelectAllShots: vi.fn(), onClearSelection: vi.fn(),
        shots: [{ id: 'a', prompt: 'Toy train', imageUrl: 'uploads/storyboard.png', t2iImageUrl: 'uploads/selected.png' }],
        resolveShotSettings: () => ({ duration: 5, resolution: '768p' }),
    };
    try {
        renderWithIntl(<XiangongyunBatchBar {...props} />);
        const button = await screen.findByRole('button', { name: /批量生成/ });
        await waitFor(() => expect(button).not.toBeDisabled());
        fireEvent.click(button);
        await waitFor(() => expect(submit).toHaveBeenCalledOnce());
        expect(submit).toHaveBeenCalledWith('p', {
            model: 'xiangongyun-h3-r2v',
            auto_shutdown: true,
            client_request_id: expect.stringMatching(/^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i),
            items: [{
                frame_id: 'a', prompt: 'Toy train', generation_mode: 'r2v', duration: 5, resolution: '768p',
                image_url: 'uploads/storyboard.png', reference_image_urls: ['uploads/selected.png'],
            }],
        });
    } finally {
        status.mockRestore();
        submit.mockRestore();
    }
});
