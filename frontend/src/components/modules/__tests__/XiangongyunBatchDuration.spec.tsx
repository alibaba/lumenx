import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { api, type XiangongyunBatchPreviewResponse, type XiangongyunBatchStatus, type XiangongyunServerStatusResponse } from '@/lib/api';
import { renderWithIntl } from '../../series/__tests__/test-utils';
import XiangongyunBatchBar from '../storyboard-r2v/XiangongyunBatchBar';

const formalProps = {
    projectId: 'formal-p', readEnvironment: 'local', selectedShotIds: ['a'], totalShotsCount: 2,
    currentModel: 'xiangongyun-h3-r2v', onSelectAllShots: vi.fn(), onClearSelection: vi.fn(),
    shots: [{ id: 'a', prompt: 'Toy train', imageUrl: 'uploads/storyboard.png', t2iImageUrl: 'uploads/selected.png' }, { id: 'b', prompt: 'Snow day' }],
    resolveShotSettings: () => ({ duration: 5, resolution: '1080p' }),
};
const formalStatus = {
    verified: true, balance: null, instances: [], active_batch: null,
    capability: {
        account_bound: true, contract_configured: true, matching_instance: true, inference_ready: null,
        standalone: true, formal_48g: true, admission_open: true, reservation_blocked: false,
    },
} satisfies XiangongyunServerStatusResponse;
const formalResponse = {
    batch_id: 'formal-batch', instance_id: null, total_count: 1, task_ids: ['t1'], tasks: [], status: 'queued',
};
const formalPreview: XiangongyunBatchPreviewResponse = {
    project_id: 'formal-p', definition: 'H3 48G formal batch preview v1', formal_48g: true, formal_mode: 'pool',
    model: 'xiangongyun-h3-r2v', can_submit: true, selected_shot_count: 1,
    selected_generate_count: 1, selected_reuse_count: 0, all_shots_count: 2,
    selected_duration_sec: 5, all_shots_duration_sec: 10,
    items: [{
        frame_id: 'a', status: 'ready', duration: 5, resolution: '768p', prompt: 'Toy train',
        reference_count: 1, reference_urls: ['uploads/selected.png'], reasons: [],
        reusable: false, regenerate: false, will_generate: true, reuse_task_id: null, reuse_video_url: null,
    }],
    blocking_reasons: [], capacity: { limit: 1, active_batches: 0 },
    billing: { platform_credits: null, gpu_billing: 'separate', note: 'H3 48G 由仙宫云按实例实际使用计费；本预览不将平台积分或 GPU 费用估算为确定金额。' },
};
const formalButton = () => screen.getByRole('button', { name: /提交 H3 48G 批次/ });
const refreshStatus = () => fireEvent.click(screen.getByTitle('刷新服务器状态'));
const formalStorageKey = `h3-formal-48g-pending:${JSON.stringify(['local', 'formal-p'])}`;

function formalBatch(overrides: Partial<XiangongyunBatchStatus> = {}): XiangongyunBatchStatus {
    return {
        batch_id: formalResponse.batch_id, project_id: formalProps.projectId, instance_id: 'instance',
        frame_ids: ['a'], task_ids: ['t1'], auto_shutdown: true, status: 'completed',
        current_step: '完成', release_status: 'released', completed_count: 1, total_count: 1, ...overrides,
    };
}

beforeEach(() => {
    vi.spyOn(api, 'previewXiangongyunBatch').mockResolvedValue(formalPreview);
});

afterEach(() => {
    sessionStorage.removeItem(formalStorageKey);
    vi.useRealTimers();
    vi.restoreAllMocks();
});

it('uses the normal route, pinned settings, one saved reference and automatic release for formal 48G', async () => {
    vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue(formalStatus);
    const submit = vi.spyOn(api, 'batchGenerateXiangongyun').mockResolvedValue(formalResponse);
    const onCapability = vi.fn();
    renderWithIntl(<XiangongyunBatchBar {...formalProps} onCapability={onCapability} />);
    const button = await screen.findByRole('button', { name: /提交 H3 48G 批次/ });
    expect(onCapability).toHaveBeenLastCalledWith({ projectId: 'formal-p', automatic: false });
    expect(screen.getByText(/单镜 R2V · 5 秒 · 768p/)).toBeVisible();
    expect(screen.getByText(/成片合计/)).toHaveTextContent('成片合计 5 秒');
    expect(screen.getByRole('checkbox', { name: /自动关机/ })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: /自动关机/ })).toBeDisabled();
    fireEvent.click(button);
    await waitFor(() => expect(submit).toHaveBeenCalledExactlyOnceWith('formal-p', {
        items: [{
            frame_id: 'a', prompt: 'Toy train', image_url: '', generation_mode: 'r2v',
            duration: 5, resolution: '768p', reference_image_urls: ['uploads/selected.png'],
        }],
        client_request_id: expect.stringMatching(/^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i),
        model: 'xiangongyun-h3-r2v', auto_shutdown: true,
    }));
});

it('requires a choice among personal instances and keeps ambiguous requests scoped to their account', async () => {
    const instances = ['gpu-one', 'gpu-two'].map((id, index) => ({
        id, name: id, gpu_model: 'RTX 4090 D', status: 'shutdown',
        data_center_id: index + 1, data_center_name: ['浙江一区', '测试二区'][index],
    }));
    const status = vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue({
        ...formalStatus, instances, capability: { ...formalStatus.capability, personal_formal_48g: true },
    });
    const submit = vi.spyOn(api, 'batchGenerateXiangongyun').mockRejectedValue(new Error('lost receipt'));
    const first = renderWithIntl(<XiangongyunBatchBar {...formalProps} accountId="creator-one" />);
    const select = await screen.findByRole('combobox', { name: '仙宫云实例' });
    expect(formalButton()).toBeDisabled();
    expect(screen.getByRole('option', { name: 'gpu-two · 测试二区 (gpu-two)' })).toHaveValue('gpu-two');
    fireEvent.change(select, { target: { value: 'gpu-two' } });
    fireEvent.click(formalButton());
    await screen.findByText(/正在核对原批次接纳结果/);
    expect(submit).toHaveBeenCalledExactlyOnceWith('formal-p', expect.objectContaining({
        formal_mode: 'personal', instance_id: 'gpu-two', auto_shutdown: true,
        items: [expect.objectContaining({ duration: 5, resolution: '768p' })],
    }));
    first.unmount();
    status.mockResolvedValue({
        ...formalStatus, instances: [instances[0]], capability: { ...formalStatus.capability, personal_formal_48g: true },
    });
    const second = renderWithIntl(<XiangongyunBatchBar {...formalProps} accountId="creator-two" />);
    await waitFor(() => expect(formalButton()).toBeEnabled());
    expect(screen.getByRole('combobox', { name: '仙宫云实例' })).toHaveValue('gpu-one');
    second.unmount();
    renderWithIntl(<XiangongyunBatchBar {...formalProps} accountId="creator-one" />);
    await screen.findByText(/正在核对原批次接纳结果/);
    expect(formalButton()).toBeDisabled();
    sessionStorage.removeItem(`h3-formal-48g-pending:${JSON.stringify(['local', 'formal-p', 'creator-one'])}`);
});

it('links missing personal credentials to the existing binding form', async () => {
    vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue({
        ...formalStatus, verified: false, instances: [], capability: {
            ...formalStatus.capability, account_bound: false, admission_open: false, personal_formal_48g: true,
            formal_blocker_code: 'credential_required', pilot_blocker: '未绑定仙宫云凭证',
        },
    });
    renderWithIntl(<XiangongyunBatchBar {...formalProps} />);
    expect(await screen.findByRole('link', { name: '绑定仙宫云账号' })).toHaveAttribute('href', '#/platform?section=xiangongyun');
    expect(formalButton()).toBeDisabled();
});

it.each([
    ['closed admission', { admission_open: false }, true],
    ['occupied reservation', { reservation_blocked: true }, true],
    ['preflight blocker', { pilot_blocker: '48G 库存不可用' }, true],
    ['unconfigured contract', { contract_configured: false }, true],
    ['unverified status', {}, false],
] as const)('blocks formal 48G for %s', async (_reason, capability, verified) => {
    vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue({
        ...formalStatus, verified, capability: { ...formalStatus.capability, ...capability },
    });
    const submit = vi.spyOn(api, 'batchGenerateXiangongyun');
    renderWithIntl(<XiangongyunBatchBar {...formalProps} />);
    const button = await screen.findByRole('button', { name: /提交 H3 48G 批次/ });
    expect(button).toBeDisabled();
    if ('pilot_blocker' in capability) expect(screen.getByText(capability.pilot_blocker)).toBeVisible();
    fireEvent.click(button);
    expect(submit).not.toHaveBeenCalled();
});

it('blocks formal 48G for unsaved changes, I2V, multiple shots or an invalid reference count', async () => {
    vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue(formalStatus);
    const submit = vi.spyOn(api, 'batchGenerateXiangongyun');
    const view = renderWithIntl(<XiangongyunBatchBar {...formalProps} blockedReason="正在保存" />);
    await screen.findByRole('button', { name: /提交 H3 48G 批次/ });
    expect(formalButton()).toBeDisabled();
    view.rerender(<XiangongyunBatchBar {...formalProps} currentModel="xiangongyun-h3-i2v" />);
    expect(formalButton()).toBeDisabled();
    view.rerender(<XiangongyunBatchBar {...formalProps} selectedShotIds={['a', 'b']} />);
    expect(formalButton()).toBeDisabled();
    view.rerender(<XiangongyunBatchBar {...formalProps} selectedShotIds={['b']} />);
    expect(formalButton()).toBeDisabled();
    view.rerender(<XiangongyunBatchBar {...formalProps} resolveReferenceUrls={() => ['uploads/one.png', 'uploads/two.png']} />);
    expect(formalButton()).toBeDisabled();
    expect(submit).not.toHaveBeenCalled();
});

it('recovers the original formal request after a lost response and remount, and waits for release', async () => {
    const status = vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue(formalStatus);
    const submit = vi.spyOn(api, 'batchGenerateXiangongyun').mockRejectedValue(new Error('response lost'));
    const refreshProject = vi.fn();
    const first = renderWithIntl(<XiangongyunBatchBar {...formalProps} />);
    await screen.findByRole('button', { name: /提交 H3 48G 批次/ });
    fireEvent.click(formalButton());
    await screen.findByText(/正在核对原批次接纳结果/);
    const payload = submit.mock.calls[0][1];
    expect(JSON.parse(sessionStorage.getItem(formalStorageKey)!)).toEqual(payload);
    first.unmount();

    renderWithIntl(<XiangongyunBatchBar {...formalProps}
        shots={[{ id: 'a', prompt: 'Edited after submit', imageUrl: 'uploads/other.png' }]}
        onRefreshProject={refreshProject} />);
    await screen.findByText(/正在核对原批次接纳结果/);
    fireEvent.click(formalButton());
    expect(submit).toHaveBeenCalledOnce();
    expect(JSON.parse(sessionStorage.getItem(formalStorageKey)!)).toEqual(payload);

    status.mockResolvedValue({ ...formalStatus, active_batch: formalBatch({ client_request_id: 'another-request' }) });
    await act(async () => { refreshStatus(); });
    expect(formalButton()).toBeDisabled();
    expect(JSON.parse(sessionStorage.getItem(formalStorageKey)!)).toEqual(payload);

    vi.useFakeTimers();
    const original = formalBatch({ client_request_id: payload.client_request_id, release_status: 'release_requested' });
    const poll = vi.spyOn(api, 'getXiangongyunBatchStatus').mockResolvedValue({ ...original, release_status: 'release_unconfirmed' });
    status.mockResolvedValue({ ...formalStatus, active_batch: original });
    await act(async () => { refreshStatus(); });
    expect(refreshProject).toHaveBeenCalledOnce();
    expect(sessionStorage.getItem(formalStorageKey)).toBeNull();
    expect(formalButton()).toBeDisabled();
    expect(screen.getByText(/正在核实仙宫云 GPU 释放状态/)).toBeVisible();
    await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
    expect(poll).toHaveBeenCalledWith('formal-p', 'formal-batch');
    expect(formalButton()).toBeDisabled();
    expect(screen.getByText(/未能确认仙宫云 GPU 释放/)).toBeVisible();

    const released = { ...original, release_status: 'released' as const };
    status.mockResolvedValue({ ...formalStatus, active_batch: released });
    poll.mockResolvedValue(released);
    await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
    expect(formalButton()).toBeEnabled();
    expect(screen.getByText(/已确认仙宫云 GPU 释放/)).toBeVisible();
    expect(submit).toHaveBeenCalledOnce();
});

it('preserves staging admission without a balance and keeps the legacy balance gate', async () => {
    const { formal_48g: _formal, ...capability } = formalStatus.capability;
    const status = vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue({
        ...formalStatus, capability: { ...capability, staging: true },
    });
    const submit = vi.spyOn(api, 'batchGenerateXiangongyun').mockResolvedValue(formalResponse);
    const staging = renderWithIntl(<XiangongyunBatchBar {...formalProps} resolveShotSettings={() => ({ duration: 5, resolution: '768p' })} />);
    fireEvent.click(await screen.findByRole('button', { name: /提交 H3 预发布批次/ }));
    await waitFor(() => expect(submit).toHaveBeenCalledExactlyOnceWith('formal-p', expect.objectContaining({
        items: [{ frame_id: 'a', prompt: 'Toy train', image_url: 'uploads/storyboard.png', generation_mode: 'r2v', duration: 5, resolution: '768p' }],
        auto_shutdown: true,
    }), true));
    staging.unmount();

    status.mockResolvedValue({ ...formalStatus, capability });
    renderWithIntl(<XiangongyunBatchBar {...formalProps} />);
    const button = screen.getByRole('button', { name: /批量生成/ });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);
    expect(submit).toHaveBeenCalledOnce();
});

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
        resolveShotSettings: () => ({ duration: 15, resolution: '768p' }),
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
                frame_id: 'a', prompt: 'Toy train', generation_mode: 'r2v', duration: 15, resolution: '768p',
                image_url: 'uploads/storyboard.png', reference_image_urls: ['uploads/selected.png'],
            }],
        });
    } finally {
        status.mockRestore();
        submit.mockRestore();
    }
});

it('follows each shot duration by default and shows the exact total for multiple formal shots', async () => {
    vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue(formalStatus);
    const submit = vi.spyOn(api, 'batchGenerateXiangongyun').mockResolvedValue({
        ...formalResponse, total_count: 2, task_ids: ['t1', 't2'],
    });
    const shots = [
        { id: 'a', prompt: 'Toy train', t2iImageUrl: 'uploads/selected.png' },
        { id: 'b', prompt: 'Snow day', t2iImageUrl: 'uploads/second.png' },
    ];
    renderWithIntl(<XiangongyunBatchBar {...formalProps} selectedShotIds={['a', 'b']} shots={shots}
        resolveShotSettings={(id) => ({ duration: id === 'a' ? 15 : 5, resolution: '1080p' })} />);
    expect(await screen.findByText(/多镜 R2V · 共 20 秒（15\+5） · 768p/)).toBeVisible();
    expect(screen.getByText(/成片合计/)).toHaveTextContent('成片合计 20 秒');
    await waitFor(() => expect(formalButton()).toBeEnabled());
    fireEvent.click(formalButton());
    await waitFor(() => expect(submit).toHaveBeenCalledExactlyOnceWith('formal-p', expect.objectContaining({
        auto_shutdown: true,
        items: [
            expect.objectContaining({ frame_id: 'a', duration: 15, resolution: '768p',
                reference_image_urls: ['uploads/selected.png'] }),
            expect.objectContaining({ frame_id: 'b', duration: 5, resolution: '768p',
                reference_image_urls: ['uploads/second.png'] }),
        ],
    })));
});

it('allows explicitly overriding every formal shot to a uniform 5 or 15 seconds', async () => {
    vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue(formalStatus);
    const submit = vi.spyOn(api, 'batchGenerateXiangongyun').mockResolvedValue({
        ...formalResponse, total_count: 2, task_ids: ['t1', 't2'],
    });
    renderWithIntl(<XiangongyunBatchBar {...formalProps} selectedShotIds={['a', 'b']} shots={[
        { id: 'a', prompt: 'Toy train', t2iImageUrl: 'uploads/selected.png' },
        { id: 'b', prompt: 'Snow day', t2iImageUrl: 'uploads/second.png' },
    ]} resolveShotSettings={(id) => ({ duration: id === 'a' ? 15 : 3, resolution: '1080p' })} />);
    const duration = await screen.findByRole('combobox', { name: 'H3 48G 时长' });
    fireEvent.change(duration, { target: { value: '5' } });
    expect(screen.getByText(/共 10 秒（5\+5）/)).toBeVisible();
    await waitFor(() => expect(formalButton()).toBeEnabled());
    fireEvent.click(formalButton());
    await waitFor(() => expect(submit).toHaveBeenCalledExactlyOnceWith('formal-p', expect.objectContaining({
        items: [expect.objectContaining({ duration: 5 }), expect.objectContaining({ duration: 5 })],
    })));
});

it('shows warm instance reuse and allows another formal batch without waiting for release', async () => {
    vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue({
        ...formalStatus,
        active_batch: formalBatch({ release_status: 'warm', warm_until: Date.now() / 1000 + 300 }),
        capability: { ...formalStatus.capability, warm_idle_sec: 600 },
    });
    const submit = vi.spyOn(api, 'batchGenerateXiangongyun').mockResolvedValue(formalResponse);
    renderWithIntl(<XiangongyunBatchBar {...formalProps} />);
    await screen.findByText(/实例保温复用中/);
    expect(screen.getByRole('checkbox', { name: /保温复用/ })).toBeDisabled();
    expect(formalButton()).toBeEnabled();
    fireEvent.click(formalButton());
    await waitFor(() => expect(submit).toHaveBeenCalledOnce());
});

it('offers manual GPU release for unconfirmed and warm formal batches', async () => {
    const failed = formalBatch({
        batch_id: 'failed-batch', status: 'failed', current_step: '执行结果待核验',
        release_status: 'release_unconfirmed',
    });
    const status = vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue({
        ...formalStatus, active_batch: failed, active_batches: [failed],
    });
    const shutdown = vi.spyOn(api, 'shutdownXiangongyunServer').mockResolvedValue({ status: 'shutdown_requested' });
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true);
    const view = renderWithIntl(<XiangongyunBatchBar {...formalProps} />);
    const button = await screen.findByRole('button', { name: '手动释放 GPU' });
    fireEvent.click(button);
    await waitFor(() => expect(shutdown).toHaveBeenCalledExactlyOnceWith('formal-p', 'instance', 'failed-batch'));
    expect(confirm).toHaveBeenCalledOnce();
    view.unmount();

    const warm = formalBatch({
        batch_id: 'warm-batch', release_status: 'warm', warm_until: Date.now() / 1000 + 300,
    });
    status.mockResolvedValue({
        ...formalStatus, active_batch: warm, active_batches: [warm],
        capability: { ...formalStatus.capability, warm_idle_sec: 600 },
    });
    renderWithIntl(<XiangongyunBatchBar {...formalProps} />);
    const warmButton = await screen.findByRole('button', { name: '立即释放 GPU' });
    fireEvent.click(warmButton);
    await waitFor(() => expect(shutdown).toHaveBeenLastCalledWith('formal-p', 'instance', 'warm-batch'));
});

it('tracks multiple concurrent formal batches in one project and allows a disjoint batch while capacity remains', async () => {
    const first = formalBatch({
        batch_id: 'multi-1', frame_ids: ['a'], status: 'running', current_step: '镜头 1 生成中',
        release_status: undefined, completed_count: 0, total_count: 1,
    });
    const second = formalBatch({
        batch_id: 'multi-2', frame_ids: ['b'], status: 'queued', current_step: '等待兼容的 H3 算力',
        release_status: undefined, completed_count: 0, total_count: 1,
    });
    vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue({
        ...formalStatus, active_batch: second, active_batches: [first, second],
        capability: { ...formalStatus.capability, concurrency_limit: 5 },
    });
    const submit = vi.spyOn(api, 'batchGenerateXiangongyun').mockResolvedValue({
        ...formalResponse, batch_id: 'multi-3', task_ids: ['t3'],
    });
    const shots = [
        ...formalProps.shots,
        { id: 'c', prompt: 'Third shot', t2iImageUrl: 'uploads/third.png' },
    ];
    const view = renderWithIntl(<XiangongyunBatchBar {...formalProps} shots={shots} selectedShotIds={['a']} />);
    await screen.findByText('镜头 1 生成中');
    expect(screen.getByText('等待兼容的 H3 算力')).toBeVisible();
    expect(screen.getByText(/所选分镜已在其他在途 H3 批次中/)).toBeVisible();
    expect(formalButton()).toBeDisabled();

    view.rerender(<XiangongyunBatchBar {...formalProps} shots={shots} selectedShotIds={['c']} />);
    expect(screen.queryByText(/所选分镜已在其他在途 H3 批次中/)).toBeNull();
    expect(formalButton()).toBeEnabled();
    fireEvent.click(formalButton());
    await waitFor(() => expect(submit).toHaveBeenCalledExactlyOnceWith('formal-p', expect.objectContaining({
        items: [expect.objectContaining({ frame_id: 'c' })],
    })));
    expect(screen.getByText('镜头 1 生成中')).toBeVisible();
    expect(screen.getAllByText(/等待兼容的 H3 算力/)).toHaveLength(2);
});


it('shows the formal preview plan and blocks submission when preview finds a problem', async () => {
    vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue(formalStatus);
    const preview = vi.spyOn(api, 'previewXiangongyunBatch').mockResolvedValue({
        ...formalPreview,
        can_submit: false,
        items: [{
            ...formalPreview.items[0],
            status: 'blocked',
            reference_count: 0,
            reference_urls: [],
            reasons: [{ code: 'reference_required', message: 'H3 48G 需要为每个镜头保存一张参考图' }],
        }],
        blocking_reasons: [{ code: 'capacity_blocked', message: 'H3 原批次尚未终结并确认释放' }],
    });
    renderWithIntl(<XiangongyunBatchBar {...formalProps} />);
    expect(await screen.findByText('存在阻塞项')).toBeVisible();
    expect(screen.getByText(/本次 5 秒/)).toBeVisible();
    expect(screen.getByText(/全片 2 镜 · 10 秒/)).toBeVisible();
    expect(screen.getAllByText(/需要为每个镜头保存一张参考图/).length).toBeGreaterThan(0);
    expect(screen.getByText(/H3 原批次尚未终结并确认释放/)).toBeVisible();
    expect(screen.getByText(/不将平台积分或 GPU 费用估算为确定金额/)).toBeVisible();
    expect(formalButton()).toBeDisabled();
    expect(preview).toHaveBeenCalledWith('formal-p', expect.objectContaining({
        model: 'xiangongyun-h3-r2v', auto_shutdown: true,
        items: [expect.objectContaining({ frame_id: 'a', duration: 5, resolution: '768p' })],
    }));
});


it('reuses matching completed shots and submits only an explicitly retaken shot', async () => {
    const status = vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue({
        ...formalStatus, capability: { ...formalStatus.capability, concurrency_limit: 5 },
    });
    const shots = [
        { id: 'a', prompt: 'Toy train', t2iImageUrl: 'uploads/selected.png' },
        { id: 'b', prompt: 'Snow day', t2iImageUrl: 'uploads/second.png' },
    ];
    const preview = vi.spyOn(api, 'previewXiangongyunBatch').mockImplementation(async (_projectId, payload) => {
        const regenerate = payload.regenerate_frame_ids ?? [];
        const items = shots.map(shot => {
            const reused = shot.id === 'a' && !regenerate.includes('a');
            return {
                frame_id: shot.id, status: reused ? 'reused' as const : 'ready' as const,
                duration: 5, resolution: '768p', prompt: shot.prompt, reference_count: 1,
                reference_urls: [shot.t2iImageUrl], reasons: [], reusable: shot.id === 'a',
                regenerate: regenerate.includes(shot.id), will_generate: !reused,
                reuse_task_id: shot.id === 'a' ? 'done-a' : null,
                reuse_video_url: shot.id === 'a' ? 'video/done-a.mp4' : null,
            };
        });
        const generateCount = items.filter(item => item.will_generate).length;
        return {
            ...formalPreview,
            selected_shot_count: 2, selected_generate_count: generateCount,
            selected_reuse_count: 2 - generateCount, can_submit: generateCount > 0,
            items,
        };
    });
    const submit = vi.spyOn(api, 'batchGenerateXiangongyun').mockResolvedValue({
        ...formalResponse, total_count: 2, task_ids: ['t1', 't2'],
    });
    const first = renderWithIntl(<XiangongyunBatchBar {...formalProps} selectedShotIds={['a', 'b']} shots={shots}
        resolveShotSettings={() => ({ duration: 5, resolution: '1080p' })} />);
    expect(await screen.findByText('复用已完成结果')).toBeVisible();
    expect(screen.getByText(/本次生成 1 镜，复用 1 镜/)).toBeVisible();
    expect(screen.getByText(/原任务 done-a/)).toBeVisible();
    fireEvent.click(formalButton());
    await waitFor(() => expect(submit).toHaveBeenCalledExactlyOnceWith('formal-p', expect.objectContaining({
        items: [expect.objectContaining({ frame_id: 'b', reference_image_urls: ['uploads/second.png'] })],
    })));
    expect(submit.mock.calls[0][1].items.map(item => item.frame_id)).toEqual(['b']);
    expect(preview).toHaveBeenLastCalledWith('formal-p', expect.objectContaining({ regenerate_frame_ids: [] }));
    first.unmount();

    submit.mockClear();
    renderWithIntl(<XiangongyunBatchBar {...formalProps} selectedShotIds={['a', 'b']} shots={shots}
        resolveShotSettings={() => ({ duration: 5, resolution: '1080p' })} />);
    await screen.findByText('复用已完成结果');
    fireEvent.click(screen.getByRole('button', { name: '重拍' }));
    await waitFor(() => expect(preview).toHaveBeenLastCalledWith('formal-p', expect.objectContaining({ regenerate_frame_ids: ['a'] })));
    expect(await screen.findByText('重拍（保留旧候选）')).toBeVisible();
    await waitFor(() => expect(formalButton()).toBeEnabled());
    fireEvent.click(formalButton());
    await waitFor(() => expect(submit).toHaveBeenCalledOnce());
    expect(submit.mock.calls[0][1].items.map(item => item.frame_id)).toEqual(['a', 'b']);
    status.mockRestore();
});

it('asks for a manual choice when an old result lacks media version evidence', async () => {
    vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue(formalStatus);
    vi.spyOn(api, 'previewXiangongyunBatch').mockResolvedValue({
        ...formalPreview,
        can_submit: true,
        selected_generate_count: 1,
        selected_reuse_count: 0,
        items: [{
            ...formalPreview.items[0],
            status: 'ready',
            reusable: false,
            will_generate: true,
            reuse_evidence: 'missing',
            reuse_task_id: null,
            reuse_video_url: null,
            reuse_candidate_task_id: 'old-a',
            reuse_candidate_video_url: 'video/old-a.mp4',
            warnings: [{
                code: 'reuse_evidence_missing',
                message: '旧结果缺少素材版本证据，未自动复用；保留旧版本请取消选择该镜头，重拍请保持选中',
            }],
        }],
    });
    const submit = vi.spyOn(api, 'batchGenerateXiangongyun').mockResolvedValue(formalResponse);
    renderWithIntl(<XiangongyunBatchBar {...formalProps} />);
    expect(await screen.findByText('待人工选择（保留旧版或重拍）')).toBeVisible();
    expect(screen.getByText(/旧结果缺少素材版本证据/)).toBeVisible();
    await waitFor(() => expect(formalButton()).toBeEnabled());
    fireEvent.click(formalButton());
    await waitFor(() => expect(submit).toHaveBeenCalledExactlyOnceWith('formal-p', expect.objectContaining({
        items: [expect.objectContaining({ frame_id: 'a' })],
    })));
});

it('confirms personal instance creation and submits auto_provision without an instance id', async () => {
    const preview = vi.spyOn(api, 'previewXiangongyunBatch').mockResolvedValue({
        ...formalPreview,
        formal_mode: 'personal',
        auto_provision: true,
        billing: {
            ...formalPreview.billing,
            note: '确认后将按所选机房和 GPU 创建一台 H3 实例，并按仙宫云实际使用计费。',
        },
    });
    vi.spyOn(api, 'getXiangongyunServerStatus').mockResolvedValue({
        ...formalStatus,
        instances: [],
        capability: {
            ...formalStatus.capability,
            personal_formal_48g: true,
            admission_open: false,
            reservation_blocked: false,
            pilot_blocker: '未检测到可用的 H3 48G 实例；确认费用后可创建实例并提交',
            personal_provisioning: {
                available: true,
                gpu_model: 'NVIDIA GeForce RTX 4090 D 48G',
                image_id: '4750495f-12bf-4bd7-93f4-f05b20dcbb77',
                auto_shutdown: true,
                data_center_id: 1,
                data_center_name: '浙江一区',
                gpu_price_per_hour: 3.29,
                image_price_per_hour: 0.4,
                price_per_hour: 3.69,
                balance: 10,
            },
        },
    });
    const submit = vi.spyOn(api, 'batchGenerateXiangongyun').mockResolvedValue(formalResponse);
    renderWithIntl(<XiangongyunBatchBar {...formalProps} accountId="new-user" />);
    const group = await screen.findByRole('group', { name: 'H3 实例创建确认' });
    expect(group).toHaveTextContent('NVIDIA GeForce RTX 4090 D 48G');
    expect(group).toHaveTextContent('浙江一区');
    expect(group).toHaveTextContent('约 ¥3.69/小时');
    expect(group).toHaveTextContent('GPU ¥3.29 + 镜像 ¥0.40');
    expect(group).toHaveTextContent('当前余额 ¥10.00');
    expect(screen.getByText(/可创建实例/)).toBeVisible();
    expect(screen.queryByText('未检测到可用的 H3 48G 实例；确认费用后可创建实例并提交')).toBeNull();
    const confirm = screen.getByRole('checkbox', { name: /我确认创建 H3 实例并承担仙宫云实际费用/ });
    const button = screen.getByRole('button', { name: /创建实例并提交 H3 48G 批次/ });
    expect(button).toBeDisabled();
    fireEvent.click(confirm);
    await waitFor(() => expect(button).toBeEnabled());
    await waitFor(() => expect(preview).toHaveBeenLastCalledWith('formal-p', expect.objectContaining({
        formal_mode: 'personal',
        auto_provision: true,
    })));
    fireEvent.click(button);
    await waitFor(() => expect(submit).toHaveBeenCalledExactlyOnceWith('formal-p', expect.objectContaining({
        formal_mode: 'personal',
        auto_provision: true,
        auto_shutdown: true,
        client_request_id: expect.stringMatching(/^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i),
    })));
    expect(submit.mock.calls[0][1]).not.toHaveProperty('instance_id');
});
