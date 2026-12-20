import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import ComputeHub from './ComputeHub';
import { platformApi } from '@/lib/platformApi';
import { getBillingMode, getCredentialProvider, getCredentialRef } from '@/lib/computePreference';

vi.mock('./XiangongyunSettings', () => ({ default: () => <div>仙宫云独立绑定</div> }));
vi.mock('@/lib/platformApi', () => ({ platformApi: {
  credentials: vi.fn(), creditBalance: vi.fn(), createCredential: vi.fn(),
  creditLedger: vi.fn(), mediaPricing: vi.fn(), creditExchangeRate: vi.fn(),
  createRechargeOrder: vi.fn(), rechargeOrder: vi.fn(), rechargeOrders: vi.fn(),
} }));

beforeEach(() => {
  vi.mocked(platformApi.creditExchangeRate).mockResolvedValue({ credits_per_yuan: 120 });
});

it('keeps global settings out of the personal hub and saves the selected key only on explicit confirmation', async () => {
  localStorage.clear();
  const item = { id: 'personal-ref', label: '我的生图', provider: 'mulerouter', masked_key: '••••1234', status: 'active' };
  vi.mocked(platformApi.credentials).mockResolvedValueOnce([]).mockResolvedValue([item]);
  vi.mocked(platformApi.creditBalance).mockResolvedValue({ available_credits: 0 } as Awaited<ReturnType<typeof platformApi.creditBalance>>);
  vi.mocked(platformApi.creditLedger).mockResolvedValue([]);
  vi.mocked(platformApi.mediaPricing).mockResolvedValue([]);
  vi.mocked(platformApi.createCredential).mockResolvedValue(item);
  const { container } = render(<ComputeHub />);
  expect(screen.queryByRole('tab', { name: /全局密钥/ })).not.toBeInTheDocument();
  fireEvent.change(screen.getByPlaceholderText('例如: 我的专属账号'), { target: { value: item.label } });
  fireEvent.change(container.querySelector('input[type=password]')!, { target: { value: 'synthetic-mule-key-1234' } });
  fireEvent.change(screen.getByRole('combobox'), { target: { value: 'mulerouter' } });
  fireEvent.click(screen.getByRole('button', { name: '加密保存此凭证' }));
  await waitFor(() => expect(screen.getByText(/已加密保存/)).toBeInTheDocument());
  expect(getBillingMode()).toBe('platform_credits');
  fireEvent.click(screen.getByRole('button', { name: '保存算力来源偏好' }));
  expect(getBillingMode()).toBe('byok');
  expect(getCredentialRef()).toBe(item.id);
  expect(getCredentialProvider()).toBe('mulerouter');
  fireEvent.click(screen.getByRole('tab', { name: /仙宫云/ }));
  expect(screen.getByText('仙宫云独立绑定')).toBeInTheDocument();
  localStorage.clear();
});

it('shows platform media prices and recent credit ledger entries', async () => {
  localStorage.clear();
  vi.mocked(platformApi.credentials).mockResolvedValue([]);
  vi.mocked(platformApi.creditBalance).mockResolvedValue({ available_credits: 40 } as Awaited<ReturnType<typeof platformApi.creditBalance>>);
  vi.mocked(platformApi.creditLedger).mockResolvedValue([
    { id: 'tx-1', amount_credits: 60, direction: 'debit', reference_type: 'reservation', created_at: '2026-12-17T10:00:00+00:00' },
    { id: 'tx-2', amount_credits: 100, direction: 'credit', reference_type: 'grant', created_at: '2026-12-16T09:00:00+00:00' },
  ]);
  vi.mocked(platformApi.mediaPricing).mockResolvedValue([
    { provider: 'mulerouter', model: 'gpt-image-2', media_kind: 'image', pricing_version: '2026-12.1', credits_per_unit: 30 },
  ]);
  render(<ComputeHub />);
  expect(await screen.findByText('平台媒体积分单价')).toBeInTheDocument();
  expect(await screen.findByText('gpt-image-2')).toBeInTheDocument();
  expect(screen.getByText('30')).toBeInTheDocument();
  expect(screen.getByText('生成预扣')).toBeInTheDocument();
  expect(screen.getByText('-60')).toBeInTheDocument();
  expect(screen.getByText('+100')).toBeInTheDocument();
  localStorage.clear();
});

it('creates an Alipay recharge order and refreshes paid credits', async () => {
  localStorage.clear();
  vi.mocked(platformApi.credentials).mockResolvedValue([]);
  vi.mocked(platformApi.creditBalance)
    .mockResolvedValueOnce({ available_credits: 40 } as Awaited<ReturnType<typeof platformApi.creditBalance>>)
    .mockResolvedValue({ available_credits: 1240 } as Awaited<ReturnType<typeof platformApi.creditBalance>>);
  vi.mocked(platformApi.creditLedger).mockResolvedValue([]);
  vi.mocked(platformApi.mediaPricing).mockResolvedValue([]);
  const pending = {
    id: 'order-1', out_trade_no: 'LX202612170001', amount_cents: 1000, credits: 1200,
    credits_per_yuan: 120, status: 'pending' as const, provider: 'alipay' as const,
    payment_url: 'https://openapi.alipay.com/gateway.do?method=alipay.trade.page.pay',
    provider_trade_no: null, created_at: '2026-12-17T10:00:00+00:00', updated_at: '2026-12-17T10:00:00+00:00', paid_at: null,
  };
  vi.mocked(platformApi.createRechargeOrder).mockResolvedValue(pending);
  vi.mocked(platformApi.rechargeOrder).mockResolvedValue({ ...pending, status: 'paid', payment_url: null, paid_at: '2026-12-17T10:01:00+00:00' });
  render(<ComputeHub />);
  expect(await screen.findByText(/1 元 = 120 积分/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('充值金额（元）'), { target: { value: '10' } });
  fireEvent.click(screen.getByRole('button', { name: '创建充值订单' }));
  expect(await screen.findByRole('link', { name: '打开支付宝收银台扫码支付' })).toHaveAttribute(
    'href', pending.payment_url);
  expect(platformApi.createRechargeOrder).toHaveBeenCalledWith(1000);
  fireEvent.click(screen.getByRole('button', { name: '我已完成支付，刷新状态' }));
  expect(await screen.findByText(/充值成功，1,200 积分已到账/)).toBeInTheDocument();
  expect(await screen.findByText(/1,240/)).toBeInTheDocument();
  localStorage.clear();
});

it('saves a long MiniMax JWT personal credential from the personal hub', async () => {
  localStorage.clear();
  const item = { id: 'minimax-ref', label: '我的 MiniMax', provider: 'minimax', masked_key: '••••JWT', status: 'active' };
  const longKey = `eyJhbGciOi${'a'.repeat(1400)}`;
  vi.mocked(platformApi.credentials).mockResolvedValue([]);
  vi.mocked(platformApi.creditBalance).mockResolvedValue({ available_credits: 0 } as Awaited<ReturnType<typeof platformApi.creditBalance>>);
  vi.mocked(platformApi.creditLedger).mockResolvedValue([]);
  vi.mocked(platformApi.mediaPricing).mockResolvedValue([]);
  vi.mocked(platformApi.createCredential).mockResolvedValue(item);
  const { container } = render(<ComputeHub />);
  fireEvent.change(screen.getByRole('combobox'), { target: { value: 'minimax' } });
  fireEvent.change(screen.getByPlaceholderText('例如: 我的个人 MiniMax 密钥'), { target: { value: item.label } });
  fireEvent.change(container.querySelector('input[type=password]')!, { target: { value: longKey } });
  expect(container.querySelector('input[type=password]')).toHaveAttribute('maxlength', '8192');
  fireEvent.click(screen.getByRole('button', { name: '加密保存此凭证' }));
  await waitFor(() => expect(platformApi.createCredential).toHaveBeenCalledWith({
    provider: 'minimax', label: item.label, api_key: longKey,
  }));
  expect(await screen.findByText(/已加密保存/)).toBeInTheDocument();
  localStorage.clear();
});

it('activates a saved MiniMax credential as the current BYOK credential', async () => {
  localStorage.clear();
  const xiangongyun = { id: 'xg-ref', label: '仙宫云 H3', provider: 'xiangongyun', masked_key: '••••43b4', status: 'active' };
  const minimax = { id: 'minimax-ref', label: 'minimax', provider: 'minimax', masked_key: '••••a6ff', status: 'active' };
  vi.mocked(platformApi.credentials).mockResolvedValue([minimax, xiangongyun]);
  vi.mocked(platformApi.creditBalance).mockResolvedValue({ available_credits: 0 } as Awaited<ReturnType<typeof platformApi.creditBalance>>);
  vi.mocked(platformApi.creditLedger).mockResolvedValue([]);
  vi.mocked(platformApi.mediaPricing).mockResolvedValue([]);
  render(<ComputeHub />);
  const activateButtons = await screen.findAllByRole('button', { name: '设为当前' });
  expect(activateButtons).toHaveLength(1);
  expect(screen.getByText(/不占用当前 BYOK 凭证/)).toBeInTheDocument();
  fireEvent.click(activateButtons[0]);
  expect(getBillingMode()).toBe('byok');
  expect(getCredentialRef()).toBe(minimax.id);
  expect(getCredentialProvider()).toBe('minimax');
  expect(await screen.findByText(/可同时启用其他供应商/)).toBeInTheDocument();
  localStorage.clear();
});

it('keeps multiple provider credentials enabled at once for automatic BYOK matching', async () => {
  localStorage.clear();
  const minimax = { id: 'minimax-ref', label: 'minimax', provider: 'minimax', masked_key: '••••a6ff', status: 'active' };
  const mulerouter = { id: 'mule-ref', label: '我的生图', provider: 'mulerouter', masked_key: '••••1234', status: 'active' };
  vi.mocked(platformApi.credentials).mockResolvedValue([minimax, mulerouter]);
  vi.mocked(platformApi.creditBalance).mockResolvedValue({ available_credits: 0 } as Awaited<ReturnType<typeof platformApi.creditBalance>>);
  vi.mocked(platformApi.creditLedger).mockResolvedValue([]);
  vi.mocked(platformApi.mediaPricing).mockResolvedValue([]);
  render(<ComputeHub />);
  const buttons = await screen.findAllByRole('button', { name: '设为当前' });
  fireEvent.click(buttons[0]);
  const remaining = await screen.findAllByRole('button', { name: '设为当前' });
  fireEvent.click(remaining[0]);
  expect(getBillingMode()).toBe('byok');
  expect(getCredentialRef('minimax')).toBe(minimax.id);
  expect(getCredentialRef('mulerouter')).toBe(mulerouter.id);
  expect(screen.getByText(/minimax（minimax）/)).toBeInTheDocument();
  expect(screen.getByText(/我的生图（mulerouter）/)).toBeInTheDocument();
  localStorage.clear();
});
