import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import ComputeHub from './ComputeHub';
import { platformApi } from '@/lib/platformApi';
import { getBillingMode, getCredentialRef } from '@/lib/computePreference';

vi.mock('./XiangongyunSettings', () => ({ default: () => <div>仙宫云独立绑定</div> }));
vi.mock('@/lib/platformApi', () => ({ platformApi: {
  credentials: vi.fn(), creditBalance: vi.fn(), createCredential: vi.fn(),
} }));

it('keeps global settings out of the personal hub and saves the selected key only on explicit confirmation', async () => {
  localStorage.clear();
  const item = { id: 'personal-ref', label: '我的生图', provider: 'mulerouter', masked_key: '••••1234', status: 'active' };
  vi.mocked(platformApi.credentials).mockResolvedValueOnce([]).mockResolvedValue([item]);
  vi.mocked(platformApi.creditBalance).mockResolvedValue({ available_credits: 0 } as Awaited<ReturnType<typeof platformApi.creditBalance>>);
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
  fireEvent.click(screen.getByRole('tab', { name: /仙宫云/ }));
  expect(screen.getByText('仙宫云独立绑定')).toBeInTheDocument();
  localStorage.clear();
});
