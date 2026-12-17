import { act, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import UserSettings from './UserSettings';

vi.mock('@/store/platformStore', () => ({ usePlatformStore: () => ({
  user: { username: 'member', role: 'user' }, walletCents: 0,
}) }));
vi.mock('@/lib/platformApi', () => ({ platformApi: {
  tokenUsage: vi.fn().mockResolvedValue(null), agentProfile: vi.fn().mockResolvedValue({}),
} }));

it('shows the personal credential shortcut on an ordinary account', async () => {
  await act(async () => { render(<UserSettings />); });
  expect(screen.getByText('普通用户')).toBeVisible();
  expect(screen.getByRole('link', { name: '我的供应商凭证' })).toHaveAttribute('href', '#/platform?section=compute');
  expect(screen.queryByRole('button', { name: '进入管理后台' })).not.toBeInTheDocument();
});
