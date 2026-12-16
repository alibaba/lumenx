import { render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import XiangongyunSettings from './XiangongyunSettings';
import { platformApi } from '@/lib/platformApi';

vi.mock('@/lib/platformApi', () => ({
  platformApi: {
    xiangongyunStatus: vi.fn(),
    verifyXiangongyun: vi.fn(),
    clearXiangongyunBinding: vi.fn(),
  },
}));

it('renders real instances from the binding status instead of placeholder slot values', async () => {
  vi.mocked(platformApi.xiangongyunStatus).mockResolvedValue({
    provider: 'xiangongyun',
    verified: true,
    credential_id: 'cred-1',
    account: { nickname: '测试账号', phone: '13800000000', uuid: 'user-uuid' },
    balance: 12.5,
    instances: [{
      id: 'inst-1',
      name: 'H3 4090D',
      gpu_model: 'RTX 4090 D 48G',
      gpu_used: 1,
      status: 'shutdown',
      data_center_name: '浙江一区',
      price_per_hour: 2.39,
    }],
    checked_at: '2026-12-16T08:00:00.000Z',
  });

  render(<XiangongyunSettings />);

  await waitFor(() => expect(screen.getByText('H3 4090D')).toBeVisible());
  expect(screen.getByText('RTX 4090 D 48G · 1 卡')).toBeVisible();
  expect(screen.getByText('已关机')).toBeVisible();
  expect(screen.getByText('浙江一区')).toBeVisible();
  expect(screen.getByText('¥2.39/小时')).toBeVisible();
  expect(screen.queryByText('0 桶')).not.toBeInTheDocument();
  expect(screen.queryByText('已验证，待同步')).not.toBeInTheDocument();
});
