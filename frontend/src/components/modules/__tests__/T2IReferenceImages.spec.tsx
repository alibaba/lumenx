import { fireEvent, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { LightboxProvider } from '@/components/shared/preview/LightboxProvider';
import { renderWithIntl } from '../../series/__tests__/test-utils';
import T2ISubsection from '../storyboard-r2v/shot-panel/T2ISubsection';

function renderPanel(overrides: Partial<React.ComponentProps<typeof T2ISubsection>> = {}) {
    return renderWithIntl(
        <LightboxProvider>
            <T2ISubsection
                imageUrls={['uploads/first.png']}
                selectedIndex={0}
                promptIsEmpty={false}
                generating={false}
                onSelect={vi.fn()}
                onRemove={vi.fn()}
                onGenerate={vi.fn()}
                onUpload={vi.fn().mockResolvedValue(undefined)}
                referenceUrls={[]}
                onAddReference={vi.fn().mockResolvedValue(undefined)}
                onRemoveReference={vi.fn()}
                {...overrides}
            />
        </LightboxProvider>,
    );
}

it('shows author reference images, uploads a new one and removes an existing one', async () => {
    const onAddReference = vi.fn().mockResolvedValue(undefined);
    const onRemoveReference = vi.fn();
    const { container } = renderPanel({
        referenceUrls: ['uploads/product.png'],
        onAddReference,
        onRemoveReference,
    });
    const add = screen.getByRole('button', { name: '添加参考图' });
    expect(add).toBeEnabled();
    expect(screen.getByRole('button', { name: '移除参考图 1' })).toBeInTheDocument();

    const input = Array.from(container.querySelectorAll('input[type="file"]')).at(-1)!;
    const file = new File([new Uint8Array([1, 2, 3])], 'product.png', { type: 'image/png' });
    fireEvent.change(input, { target: { files: [file] } });
    await waitFor(() => expect(onAddReference).toHaveBeenCalledWith(file));

    fireEvent.click(screen.getByRole('button', { name: '移除参考图 1' }));
    expect(onRemoveReference).toHaveBeenCalledWith('uploads/product.png');
});

it('limits reference images to three and rejects unsupported files before upload', async () => {
    const onAddReference = vi.fn().mockResolvedValue(undefined);
    const { container } = renderPanel({
        referenceUrls: ['uploads/1.png', 'uploads/2.png', 'uploads/3.png'],
        onAddReference,
    });
    expect(screen.getByRole('button', { name: '添加参考图' })).toBeDisabled();

    const view = renderPanel({ onAddReference });
    const input = Array.from(view.container.querySelectorAll('input[type="file"]')).at(-1)!;
    const text = new File(['not an image'], 'notes.txt', { type: 'text/plain' });
    fireEvent.change(input, { target: { files: [text] } });
    expect(await screen.findByRole('alert')).toHaveTextContent('仅支持 JPG / PNG / WebP');
    expect(onAddReference).not.toHaveBeenCalled();
    expect(container).toBeTruthy();
});
