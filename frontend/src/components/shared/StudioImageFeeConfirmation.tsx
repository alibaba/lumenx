'use client';

import { createPortal } from 'react-dom';
import type { useStudioAssetImageRequests } from '@/lib/useStudioAssetImageRequests';

/** Shared platform-credit fee confirmation and preview failure notice for Studio image requests. */
export default function StudioImageFeeConfirmation({ requests }: { requests: ReturnType<typeof useStudioAssetImageRequests> }) {
    const confirmation = requests.confirmation;
    if (!confirmation && !requests.previewNotice) return null;
    return <>
        {requests.previewNotice && <p role="alert" className="px-3 py-2 text-xs text-status-failed-fg">{requests.previewNotice}</p>}
        {confirmation && typeof document !== 'undefined' && createPortal(
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
                <div role="dialog" aria-label="确认生图费用" className="w-full max-w-md rounded-xl border border-glass-border bg-slate-900 p-5 text-slate-100 shadow-2xl">
                    <h2 className="text-base font-semibold">确认生成图片</h2>
                    <p className="mt-2 text-sm text-slate-300">
                        {confirmation.preview.provider} · {confirmation.preview.model} · {confirmation.preview.asset_type === 'storyboard_frame' ? '镜头' : '资产'} {confirmation.input.asset_id}
                    </p>
                    {confirmation.preview.platform_credits && (
                        <dl className="mt-3 space-y-1 text-sm text-slate-200">
                            <div className="flex justify-between gap-3">
                                <dt>积分单价</dt>
                                <dd>{confirmation.preview.platform_credits.credits_per_unit} 积分 / 张 × {confirmation.preview.platform_credits.units} 张</dd>
                            </div>
                            <div className="flex justify-between gap-3">
                                <dt>本次预计扣除</dt>
                                <dd className="font-semibold text-emerald-300">{confirmation.preview.platform_credits.estimated_credits} 积分</dd>
                            </div>
                            <div className="flex justify-between gap-3">
                                <dt>当前可用积分</dt>
                                <dd>{confirmation.preview.platform_credits.available_credits ?? '未知'}</dd>
                            </div>
                            <div className="flex justify-between gap-3">
                                <dt>报价版本</dt>
                                <dd className="font-mono text-xs">{confirmation.preview.platform_credits.pricing_version}</dd>
                            </div>
                        </dl>
                    )}
                    <p className="mt-3 text-xs text-slate-400">
                        确认后按此报价预扣并在结果返回后结算；改价或换图需重新确认，旧候选会保留。
                    </p>
                    <div className="mt-4 flex justify-end gap-2">
                        <button type="button" className="glass-button px-3 py-1.5 text-sm" onClick={requests.cancelFee}>取消</button>
                        <button type="button" className="glass-button px-3 py-1.5 text-sm" onClick={requests.confirmFee}>
                            确认生成（扣 {confirmation.preview.platform_credits?.estimated_credits ?? '未知'} 积分）
                        </button>
                    </div>
                </div>
            </div>, document.body)}
    </>;
}
