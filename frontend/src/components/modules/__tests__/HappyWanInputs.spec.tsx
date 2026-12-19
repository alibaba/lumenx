import { describe, expect, it } from 'vitest';
import { happyWanMediaInput } from '../storyboard-r2v/HappyWanInputs';
import { buildProviderVideoTaskInput, ORDERED_MEDIA_CONTRACT_VERSION } from '@/lib/providerVideoTaskEntry';

describe('HappyWan Studio media selection', () => {
    const video = { role: 'video' as const, name: 'source.mov', url: 'uploads/source.mov' };
    for (const operation of ['extend', 'edit'] as const) {
        it(`binds the uploaded source and ${operation} intent`, () => {
            const input = happyWanMediaInput(false, { operation, media: [video] }, {}, [], 'continue');
            expect(input).toBeDefined();
            const payload = buildProviderVideoTaskInput({
                ...input!, contractVersion: ORDERED_MEDIA_CONTRACT_VERSION, model: 'happywan-prime',
                frameId: 's1', workbenchTab: 'direct_r2v', prompt: 'continue',
                ratio: 'adaptive', duration: operation === 'edit' ? -1 : 45, seed: 0, promptExtend: false,
            });
            expect(payload).toMatchObject({ generation_mode: 'v2v', reference_task_type: operation,
                reference_video_urls: ['uploads/source.mov'], seed: 0, prompt_extend: false });
        });
    }
    it('rejects invalid HDR, frame ratios and cross-provider settings before upload', () => {
        const input = {
            contractVersion: ORDERED_MEDIA_CONTRACT_VERSION, model: 'happywan-prime',
            frameId: 's1', workbenchTab: 't2i_i2v' as const, prompt: 'test', generationMode: 'i2v' as const,
            resolution: '4K', ratio: 'adaptive', dynamicRange: 'hdr' as const, imageUrl: 'uploads/first.jpg',
        };
        expect(buildProviderVideoTaskInput(input)).toMatchObject({ resolution: '4K', dynamic_range: 'hdr' });
        for (const patch of [
            { model: 'happywan' }, { resolution: '1080P' }, { ratio: '16:9' }, { ratio: 'UHD' }, { ratio: 'DCI' },
            { resolution: '720P', ratio: 'DCI', dynamicRange: 'sdr' as const },
            { model: 'wan3.0-video', resolution: '720P', dynamicRange: 'sdr' as const },
        ]) expect(() => buildProviderVideoTaskInput({ ...input, ...patch })).toThrow();
    });

    it('keeps only the selected closing frame and prevents mixed extension', () => {
        expect(happyWanMediaInput(true, { operation: 'frames' }, {}, [], 'windmill')).toBeUndefined();
        expect(happyWanMediaInput(true, { operation: 'text' }, {}, [], 'windmill')).toEqual({ generationMode: 't2v' });
        expect(happyWanMediaInput(true, { operation: 'last' }, { first: 'a', last: 'b' }, [], ''))
            .toEqual({ generationMode: 'i2v', imageUrl: undefined, lastFrameUrl: 'b' });
        expect(happyWanMediaInput(false, { operation: 'extend', media: [video] }, {}, ['unused.png'], 'continue')).toBeUndefined();
    });
});
