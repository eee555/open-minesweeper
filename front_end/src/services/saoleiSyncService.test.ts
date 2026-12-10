import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { importPendingSaoleiVideos, refreshSaoleiCatalogue } from './saoleiSyncService';
import type { SaoleiSyncProgress } from './saoleiSyncService';

import type { SaoleiVideo } from '@/utils/accountlinks';

const { get, post } = vi.hoisted(() => ({
    get: vi.fn<(url: string, config?: unknown) => Promise<{ data: unknown }>>(),
    post: vi.fn<(url: string, data?: unknown, config?: unknown) => Promise<{ data: unknown }>>(),
}));
vi.mock('@/http', () => ({ default: { get, post } }));
const video = (id: number, overrides: Partial<SaoleiVideo> = {}): SaoleiVideo => ({
    id,
    remote_id: id + 1000,
    level: 'b',
    timems: 1000,
    bv: 4,
    nf: false,
    software: 'Arbiter',
    status: 0,
    upload_time: '2026-11-01T00:00:00Z',
    import_video: null,
    import_rejected: false,
    ...overrides,
});
const root = '/api/accountlink/saolei';

describe('Saolei background catalogue refresh and sequential imports', () => {
    beforeEach(() => {
        vi.resetAllMocks();
    });
    afterEach(() => vi.useRealTimers());

    it.each([false, true])('submits one catalogue task and polls it without downloading (full=%s)', async (full) => {
        vi.useFakeTimers();
        post.mockResolvedValueOnce({ data: { id: 'catalogue-task', status: 'READY', return_value: null } });
        get.mockResolvedValueOnce({ data: { id: 'catalogue-task', status: 'RUNNING', return_value: null } }).
            mockResolvedValueOnce({ data: { id: 'catalogue-task', status: 'SUCCESSFUL', return_value: { status: 'SYNCED', video_update_time: '2026-12-10T00:00:00Z' } } });
        const result = refreshSaoleiCatalogue(101, full);
        await vi.advanceTimersByTimeAsync(2000);
        expect(post).toHaveBeenCalledExactlyOnceWith(`${root}/101/sync/start`, { full }, expect.objectContaining({ signal: undefined }));
        expect(get).toHaveBeenCalledExactlyOnceWith(`${root}/tasks/catalogue-task`, { signal: undefined });
        await vi.advanceTimersByTimeAsync(2000);
        await result;
        expect(post).toHaveBeenCalledTimes(1);
        expect(get).toHaveBeenCalledTimes(2);
    });

    it('preserves task business error fields for localized notifications', async () => {
        post.mockResolvedValueOnce({ data: { id: 'catalogue-task', status: 'SUCCESSFUL', return_value: { type: 'error', object: 'saolei', category: 'upstream' } } });
        await expect(refreshSaoleiCatalogue(101, false)).rejects.toMatchObject({ object: 'saolei', category: 'upstream' });
    });

    it('stops polling when cancelled without sending a server cancellation', async () => {
        vi.useFakeTimers();
        post.mockResolvedValueOnce({ data: { id: 'catalogue-task', status: 'READY', return_value: null } });
        const controller = new AbortController();
        const result = expect(refreshSaoleiCatalogue(101, true, controller.signal)).rejects.toThrow();
        controller.abort();
        await vi.advanceTimersByTimeAsync(2000);
        await result;
        expect(get).not.toHaveBeenCalled();
        expect(post).toHaveBeenCalledTimes(1);
    });

    it('imports only eligible pending files sequentially without refreshing the catalogue', async () => {
        const firstImport = Promise.withResolvers<{ data: { status: string; import_video: number } }>();
        const progress = vi.fn<(value: SaoleiSyncProgress) => void>();
        const failure = vi.fn<(id: number, error: unknown) => void>();
        post.mockReturnValueOnce(firstImport.promise).
            mockRejectedValueOnce(Object.assign(new Error('file rejected'), { isAxiosError: true, response: { status: 400 } })).
            mockResolvedValueOnce({ data: { status: 'imported', import_video: 43 } });
        get.mockResolvedValue({ data: { items: [video(1), video(2), video(3), video(4, { import_rejected: true }), video(5, { software: 'Saolei.wang' }), video(6, { import_video: 46 })], next_after: null } });
        const result = importPendingSaoleiVideos(101, () => false, progress, failure);
        await vi.waitFor(() => {
            expect(post).toHaveBeenCalledTimes(1);
        });
        expect(post).toHaveBeenLastCalledWith(`${root}/videos/1/import`);
        firstImport.resolve({ data: { status: 'imported', import_video: 41 } });
        await result;
        expect(post.mock.calls.map(([url]) => url)).toEqual([`${root}/videos/1/import`, `${root}/videos/2/import`, `${root}/videos/3/import`]);
        expect(get).toHaveBeenCalledWith(`${root}/101/videos`, { params: { after: 0, pending: true } });
        expect(failure).toHaveBeenCalledOnce();
        expect(progress).toHaveBeenLastCalledWith({ stage: 'videos', completed: 3, failed: 1 });
    });

    it('stops importing after the current request completes when cancelled', async () => {
        let cancelled = false;
        const imported = Promise.withResolvers<{ data: { status: string; import_video: number } }>();
        get.mockResolvedValue({ data: { items: [video(1), video(2)], next_after: 2 } });
        post.mockReturnValueOnce(imported.promise);
        const result = importPendingSaoleiVideos(101, () => cancelled, vi.fn<() => void>(), vi.fn<() => void>());
        await vi.waitFor(() => {
            expect(post).toHaveBeenCalledTimes(1);
        });
        cancelled = true;
        imported.resolve({ data: { status: 'imported', import_video: 41 } });
        await result;
        expect(post).toHaveBeenCalledTimes(1);
        expect(get).toHaveBeenCalledTimes(1);
    });

    it('paginates pending files by local ID and stops on rate limits or upstream failures', async () => {
        for (const status of [429, 502]) {
            vi.resetAllMocks();
            post.mockResolvedValueOnce({ data: { status: 'imported', import_video: 1 } }).
                mockRejectedValueOnce(Object.assign(new Error('upstream failed'), { isAxiosError: true, response: { status } }));
            get.mockResolvedValueOnce({ data: { items: [video(1)], next_after: 1 } }).
                mockResolvedValueOnce({ data: { items: [video(2), video(3)], next_after: null } });
            await expect(importPendingSaoleiVideos(101, () => false, vi.fn<() => void>(), vi.fn<() => void>())).rejects.toMatchObject({ response: { status } });
            expect(get).toHaveBeenLastCalledWith(`${root}/101/videos`, { params: { after: 1, pending: true } });
            expect(post.mock.calls.map(([url]) => url)).toEqual([`${root}/videos/1/import`, `${root}/videos/2/import`]);
        }
    });
});
