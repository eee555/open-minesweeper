import { describe, expect, it } from 'vitest';

import { videoPreviewLayout } from './videoPreviewLayout';

describe('replay preview panel layout', () => {
    it('stacks both panels above or below when one side has enough room', () => {
        const above = videoPreviewLayout(600, 50, 180, 256);
        expect(above.mode).toBe('above');
        expect(above.dataPlacement).toBe('top');
        expect(above.boardPlacement).toBe('top');
        expect(above.dataOffset).toBeGreaterThan(above.boardOffset + 256);
        const below = videoPreviewLayout(50, 600, 180, 256);
        expect(below.mode).toBe('below');
        expect(below.dataPlacement).toBe('bottom');
        expect(below.boardPlacement).toBe('bottom');
        expect(below.boardOffset).toBeGreaterThan(below.dataOffset + 180);
    });

    it('splits the data above and the board below when neither side fits the combined preview', () => {
        const layout = videoPreviewLayout(300, 300, 180, 256);
        expect(layout.mode).toBe('split');
        expect(layout.dataPlacement).toBe('top');
        expect(layout.boardPlacement).toBe('bottom');
        expect(layout.dataMaxHeight).toBeGreaterThanOrEqual(180);
        expect(layout.boardMaxHeight).toBeGreaterThanOrEqual(256);
    });

    it.each([undefined, 'above', 'below'] as const)('prefers splitting when all layouts fit, including after %s', (previous) => {
        expect(videoPreviewLayout(600, 600, 180, 256, previous).mode).toBe('split');
    });

    it('keeps a fitting layout when splitting does not fit and changes it when splitting becomes available', () => {
        expect(videoPreviewLayout(100, 600, 180, 256, 'below').mode).toBe('below');
        expect(videoPreviewLayout(300, 300, 180, 256, 'above').mode).toBe('split');
    });

    it('limits each panel to its side on short screens and keeps a single panel usable without a board', () => {
        const split = videoPreviewLayout(180, 200, 300, 300);
        expect(split.mode).toBe('split');
        expect(split.dataMaxHeight + split.dataOffset).toBeLessThanOrEqual(180);
        expect(split.boardMaxHeight + split.boardOffset).toBeLessThanOrEqual(200);
        const below = videoPreviewLayout(10, 200, 300, 300);
        expect(below.mode).toBe('below');
        expect(below.boardOffset + below.boardMaxHeight).toBeLessThanOrEqual(200);
        const single = videoPreviewLayout(10, 200, 300, 0);
        expect(single.mode).toBe('below');
        expect(single.dataOffset + single.dataMaxHeight).toBeLessThanOrEqual(200);
    });
});
