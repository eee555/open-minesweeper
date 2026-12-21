import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { VideoInfoProgress } from './videoInfoService';
import { fetchVideoList, fetchVideoQuery, LatestVideoList } from './videoService';

import type { VideoAbstract } from '@/utils/videoabstract';

const { get, fetchVideoInfos } = vi.hoisted(() => ({
    get: vi.fn(),
    fetchVideoInfos: vi.fn(),
}));

vi.mock('@/http', () => ({ default: { get } }));
vi.mock('./videoInfoService', () => ({
    fetchVideoInfos,
    videoDisplayFields: (row: Record<string, unknown>) => ({ ...row, stnb: 8 }),
}));

type FetchVideoInfosCall = [{ id: number }[], unknown, { refresh?: boolean; skipMissing?: boolean; getBatchSize?: (loaded: number) => number }];

const storage = new Map<string, string>();
const localStorageStub = {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => {
        storage.set(key, value);
    },
    removeItem: (key: string) => {
        storage.delete(key);
    },
    clear: () => {
        storage.clear();
    },
};
vi.stubGlobal('localStorage', localStorageStub);

const queryRow = {
    id: 12,
    upload_time: '2026-11-11T00:00:00Z',
    state: 'c',
    ongoing_tournament: false,
    player_id: 101,
    player__realname: 'hidden',
};

const parsedFields = {
    software: 'e',
    level: 'b',
    mode: '00',
    end_time: null,
    file_size: 123,
    timems: 1000,
    bv: 4,
    cl: 1,
    ce: 1,
};

function callsFrom(start: number): FetchVideoInfosCall[] {
    return fetchVideoInfos.mock.calls.slice(start) as FetchVideoInfosCall[];
}

describe('fetchVideoQuery', () => {
    beforeEach(() => {
        storage.clear();
        vi.clearAllMocks();
        get.mockResolvedValue({ data: { videos: [queryRow] } });
        fetchVideoInfos.mockImplementation((rows: Record<string, unknown>[], onBatch?: (batch: Record<string, unknown>[]) => void) => {
            const batch = rows.map((row) => ({ ...parsedFields, ...row }));
            onBatch?.(batch);
            return Promise.resolve(batch);
        });
    });

    it('keeps player_id from the query response in VideoAbstract', async () => {
        const videos = await fetchVideoQuery([], []);
        expect(videos).toHaveLength(1);
        expect(videos[0].id).toBe(12);
        expect(videos[0].player_id).toBe(101);
    });

    it('sends filters and sorts as JSON params', async () => {
        const filters = [{ field: 'state', eq: 'c' }];
        const sorts = [{ field: 'timems', direction: 'desc' as const }];
        await fetchVideoQuery(filters, sorts);
        expect(get).toHaveBeenCalledWith('/api/video/query', {
            params: { filters: JSON.stringify(filters), sorts: JSON.stringify(sorts) },
            signal: undefined,
        });
    });

    it('prepares the newest profile uploads before older rows', async () => {
        get.mockResolvedValueOnce({ data: [queryRow, { ...queryRow, id: 15, upload_time: '2026-12-01T00:00:00Z' }] });
        const onBatch = vi.fn<(videos: VideoAbstract[]) => void>();
        const videos = await fetchVideoList('/api/userprofile/videolist', { user_id: 1 }, { onBatch });
        expect(videos.map((row) => row.id)).toEqual([15, 12]);
        expect(onBatch.mock.calls[0][0].map((row) => row.id)).toEqual([15, 12]);
        expect(fetchVideoInfos).toHaveBeenCalledWith(expect.any(Array), expect.any(Function), expect.objectContaining({ getBatchSize: expect.any(Function) }));
    });

    it('publishes partial latest rows but retains the previous cursor when the tail fails', async () => {
        const tail = Promise.withResolvers<Record<string, unknown>[]>();
        const onBatch = vi.fn<(videos: VideoAbstract[]) => void>();
        const onProgress = vi.fn<(progress: VideoInfoProgress) => void>();
        get.mockResolvedValueOnce({ data: { next_since: 100, since_index: 2, items: [{ ...queryRow, id: 15 }, queryRow] } });
        fetchVideoInfos.mockImplementationOnce((rows: Record<string, unknown>[], batch: (value: Record<string, unknown>[]) => void, options: { onProgress: (progress: VideoInfoProgress) => void }) => {
            batch([{ ...parsedFields, ...rows[0] }]);
            options.onProgress({ completed: 1, total: 2 });
            return tail.promise;
        });
        const list = new LatestVideoList();
        const loading = list.refresh({ onBatch, onProgress });
        const failed = expect(loading).rejects.toThrow('network');
        await vi.waitFor(() => {
            expect(onBatch).toHaveBeenCalledOnce();
        });
        expect(onBatch.mock.calls[0][0].map((row) => row.id)).toEqual([15]);
        expect(onProgress).toHaveBeenLastCalledWith({ completed: 1, total: 2 });
        expect(localStorage.getItem('latest-video-since-v1')).toBeNull();
        tail.reject(new Error('network'));
        await failed;
        get.mockResolvedValueOnce({ data: { next_since: 100, since_index: 1, items: [queryRow] } });
        await list.refresh();
        expect(get).toHaveBeenLastCalledWith('/api/video/updates/latest', { params: { since: 0 } });
    });

    it('refreshes the whole window on bootstrap and keeps deletion placeholders out of the result', async () => {
        const latest = [
            { id: 20 },
            { ...queryRow, id: 12 },
            { ...queryRow, id: 15, upload_time: '2026-12-01T00:00:00Z' },
        ];
        get.mockResolvedValue({ data: { next_since: 300, since_index: 3, items: latest } });
        const videos = await new LatestVideoList().refresh();
        expect(get).toHaveBeenCalledWith('/api/video/updates/latest', { params: { since: 0 } });
        expect(fetchVideoInfos).toHaveBeenCalledWith(latest.map((video) => ({ ...video, ongoing_tournament: false })), expect.any(Function), expect.objectContaining({ refresh: true, skipMissing: true, getBatchSize: expect.any(Function) }));
        expect(videos.map((video) => video.id)).toEqual([12, 15]);
    });

    it('splits changed and unchanged segments and replays the cursor boundary', async () => {
        const list = new LatestVideoList();
        const first = { ...queryRow, id: 12 };
        const second = { ...first, id: 15 };
        const newest = { ...first, id: 21 };
        get.mockResolvedValueOnce({ data: { next_since: 100, since_index: 1, items: [newest, second, first] } });
        expect((await list.refresh()).map((video) => video.id)).toEqual([21, 15, 12]);
        expect(callsFrom(0).map((call) => call[0].map((row) => row.id))).toEqual([[21], [15, 12]]);
        expect(callsFrom(0).map((call) => call[2])).toMatchObject([{ refresh: true, skipMissing: true, getBatchSize: expect.any(Function) }, { skipMissing: true, getBatchSize: expect.any(Function) }]);

        const changed = { ...first, state: 'a', player_id: 999 };
        get.mockResolvedValueOnce({ data: { next_since: 200, since_index: 2, items: [newest, changed, second] } });
        const updated = await list.refresh();
        expect(updated.map((video) => video.id)).toEqual([21, 12, 15]);
        expect(updated[1]).toMatchObject({ state: 'a', player_id: 999 });
        expect(callsFrom(2).map((call) => call[0].map((row) => row.id))).toEqual([[21, 12], [15]]);

        const changedAgain = { ...newest, state: 'd' };
        get.mockResolvedValueOnce({ data: { next_since: 200, since_index: 2, items: [changedAgain, changed, second] } });
        const replayed = await list.refresh();
        expect(replayed.map((video) => video.id)).toEqual([21, 12, 15]);
        expect(replayed[0].state).toBe('d');

        get.mockResolvedValueOnce({ data: { next_since: 300, since_index: 1, items: [{ id: changed.id }, newest, second] } });
        expect((await list.refresh()).map((video) => video.id)).toEqual([21, 15]);
        get.mockResolvedValueOnce({ data: { next_since: 300, since_index: 0, items: [newest, second] } });
        expect((await list.refresh()).map((video) => video.id)).toEqual([21, 15]);

        expect(get.mock.calls).toEqual([
            ['/api/video/updates/latest', { params: { since: 0 } }],
            ['/api/video/updates/latest', { params: { since: 100 } }],
            ['/api/video/updates/latest', { params: { since: 200 } }],
            ['/api/video/updates/latest', { params: { since: 200 } }],
            ['/api/video/updates/latest', { params: { since: 300 } }],
        ]);
    });

    it('keeps deletion placeholders in the window without local list state', async () => {
        const items = Array.from({ length: 1000 }, (_, index) => {
            if (index === 0) return { id: 2000 };
            return { ...queryRow, id: 2000 - index };
        });
        get.mockResolvedValueOnce({ data: { next_since: 100, since_index: 1000, items } });
        const videos = await new LatestVideoList().refresh();
        expect(videos).toHaveLength(999);
        expect(videos[0].id).toBe(1999);
    });

    it('counts rows from both latest segments when sizing the next table batch', async () => {
        const items = Array.from({ length: 601 }, (_, index) => ({ ...queryRow, id: index + 1 }));
        get.mockResolvedValueOnce({ data: { next_since: 100, since_index: 600, items } });
        const batchSizes: number[] = [];
        fetchVideoInfos.mockImplementation((rows: Record<string, unknown>[], onBatch: (batch: Record<string, unknown>[]) => void, options: FetchVideoInfosCall[2]) => {
            batchSizes.push(options.getBatchSize?.(0) ?? 0);
            const batch = rows.map((row) => ({ ...parsedFields, ...row }));
            onBatch(batch);
            return Promise.resolve(batch);
        });
        expect(await new LatestVideoList().refresh()).toHaveLength(601);
        expect(batchSizes).toEqual([100, 120]);
    });

    it('does not restore an old displayed row when an unchanged detail disappears', async () => {
        const list = new LatestVideoList();
        get.mockResolvedValueOnce({ data: { next_since: 100, since_index: 1, items: [queryRow] } });
        expect(await list.refresh()).toHaveLength(1);
        get.mockResolvedValueOnce({ data: { next_since: 100, since_index: 0, items: [queryRow] } });
        fetchVideoInfos.mockResolvedValueOnce([]);
        expect(await list.refresh()).toEqual([]);
    });

    it('retries the same cursor after details fail to load', async () => {
        const list = new LatestVideoList();
        get.mockResolvedValue({ data: { next_since: 100, since_index: 1, items: [queryRow] } });
        fetchVideoInfos.mockRejectedValueOnce(new Error('details unavailable'));
        await expect(list.refresh()).rejects.toThrow('details unavailable');
        expect((await list.refresh()).map((video) => video.id)).toEqual([12]);
        expect(get.mock.calls.slice(0, 2)).toEqual([
            ['/api/video/updates/latest', { params: { since: 0 } }],
            ['/api/video/updates/latest', { params: { since: 0 } }],
        ]);

        get.mockResolvedValue({ data: { next_since: 200, since_index: 1, items: [{ ...queryRow, state: 'a' }] } });
        fetchVideoInfos.mockRejectedValueOnce(new Error('details unavailable'));
        await expect(list.refresh()).rejects.toThrow('details unavailable');
        expect((await list.refresh())[0].state).toBe('a');
        expect(get.mock.calls.slice(2)).toEqual([
            ['/api/video/updates/latest', { params: { since: 100 } }],
            ['/api/video/updates/latest', { params: { since: 100 } }],
        ]);
    });

    it('uses the zero cursor from an empty bootstrap for the next refresh', async () => {
        const list = new LatestVideoList();
        get.mockResolvedValueOnce({ data: { next_since: 0, since_index: 0, items: [] } });
        expect(await list.refresh()).toEqual([]);
        get.mockResolvedValueOnce({ data: { next_since: 1, since_index: 1, items: [queryRow] } });
        expect((await list.refresh()).map((video) => video.id)).toEqual([12]);
        expect(get).toHaveBeenLastCalledWith('/api/video/updates/latest', { params: { since: 0 } });
    });

    it('restores only the cursor and refreshes just the changed segment', async () => {
        const first = new LatestVideoList();
        get.mockResolvedValueOnce({ data: { next_since: 100, since_index: 2, items: [{ ...queryRow, id: 15 }, queryRow] } });
        expect((await first.refresh()).map((video) => video.id)).toEqual([15, 12]);
        const callsBefore = fetchVideoInfos.mock.calls.length;

        const restored = new LatestVideoList();
        get.mockResolvedValueOnce({ data: { next_since: 200, since_index: 1, items: [{ ...queryRow, id: 15, state: 'a' }, queryRow] } });
        expect((await restored.refresh()).map((video) => video.id)).toEqual([15, 12]);
        expect(get).toHaveBeenLastCalledWith('/api/video/updates/latest', { params: { since: 100 } });

        const calls = callsFrom(callsBefore);
        expect(calls.map((call) => call[0].map((row) => row.id))).toEqual([[15], [12]]);
        expect(calls[0][2]).toMatchObject({ refresh: true, skipMissing: true });
        expect(calls[1][2]).toMatchObject({ skipMissing: true });
    });

    it('ignores malformed saved cursor', async () => {
        localStorage.setItem('latest-video-since-v1', '{"nextSince":100}');
        get.mockResolvedValueOnce({ data: { next_since: 1, since_index: 1, items: [queryRow] } });
        await new LatestVideoList().refresh();
        expect(get).toHaveBeenCalledWith('/api/video/updates/latest', { params: { since: 0 } });
    });

    it('falls back when localStorage access throws', async () => {
        Object.defineProperty(globalThis, 'localStorage', {
            configurable: true,
            get: () => {
                throw new Error('SecurityError');
            },
        });
        try {
            get.mockResolvedValueOnce({ data: { next_since: 1, since_index: 1, items: [queryRow] } });
            const list = new LatestVideoList();
            expect((await list.refresh()).map((video) => video.id)).toEqual([12]);
            expect(get).toHaveBeenCalledWith('/api/video/updates/latest', { params: { since: 0 } });
        } finally {
            vi.stubGlobal('localStorage', localStorageStub);
        }
    });
});
