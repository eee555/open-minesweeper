import { beforeEach, describe, expect, it, vi } from 'vitest';

import { fetchVideoQuery, LatestVideoList } from './videoService';

const { get, fetchVideoInfos } = vi.hoisted(() => ({
    get: vi.fn(),
    fetchVideoInfos: vi.fn(),
}));

vi.mock('@/http', () => ({ default: { get } }));
vi.mock('./videoInfoService', () => ({
    fetchVideoInfos,
    videoDisplayFields: (row: Record<string, unknown>) => ({ ...row, stnb: 8 }),
}));

type FetchVideoInfosCall = [{ id: number }[], undefined, { refresh?: boolean; skipMissing?: boolean }];

const storage = new Map<string, string>();
vi.stubGlobal('localStorage', {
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
});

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

describe('fetchVideoQuery', () => {
    beforeEach(() => {
        storage.clear();
        vi.clearAllMocks();
        get.mockResolvedValue({ data: { videos: [queryRow] } });
        fetchVideoInfos.mockImplementation((rows: Record<string, unknown>[]) => Promise.resolve(rows.map((row) => ({ ...parsedFields, ...row }))));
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

    it('preserves update order and rebuilds available videos without a deletion flag', async () => {
        const latest = [
            { id: 20 },
            { ...queryRow, id: 12 },
            { ...queryRow, id: 15, upload_time: '2026-12-01T00:00:00Z' },
        ];
        get.mockResolvedValue({ data: { next_since: 300, items: latest } });
        const videos = await new LatestVideoList().refresh();
        expect(get).toHaveBeenCalledWith('/api/video/updates/latest', { params: { since: 0 } });
        expect(fetchVideoInfos).toHaveBeenCalledWith(latest.map((video) => ({ ...video, ongoing_tournament: false })), undefined, { refresh: true, skipMissing: true });
        expect(videos.map((video) => video.id)).toEqual([12, 15]);
    });

    it('merges repeated ID changes and inclusive boundary replays without duplicate rows', async () => {
        const list = new LatestVideoList();
        const first = { ...queryRow, id: 12 };
        const second = { ...first, id: 15 };
        const newest = { ...first, id: 21 };
        get.mockResolvedValueOnce({ data: { next_since: 100, items: [first, second] } });
        expect((await list.refresh()).map((video) => video.id)).toEqual([12, 15]);

        const changed = { ...first, state: 'a', player_id: 999 };
        get.mockResolvedValueOnce({ data: { next_since: 200, items: [newest, changed] } });
        const updated = await list.refresh();
        expect(updated.map((video) => video.id)).toEqual([21, 12, 15]);
        expect(updated[1]).toMatchObject({ state: 'a', player_id: 999 });
        expect(fetchVideoInfos).toHaveBeenCalledWith([newest, changed], undefined, { refresh: true, skipMissing: true });

        const changedAgain = { ...newest, state: 'd' };
        get.mockResolvedValueOnce({ data: { next_since: 200, items: [changedAgain, changed] } });
        const replayed = await list.refresh();
        expect(replayed.map((video) => video.id)).toEqual([21, 12, 15]);
        expect(replayed[0].state).toBe('d');

        get.mockResolvedValueOnce({ data: { next_since: 300, items: [{ id: changed.id }] } });
        expect((await list.refresh()).map((video) => video.id)).toEqual([21, 15]);
        expect(fetchVideoInfos).toHaveBeenCalledWith([{ id: changed.id, ongoing_tournament: false }], undefined, { refresh: true, skipMissing: true });
        get.mockResolvedValueOnce({ data: { next_since: 300, items: [] } });
        expect((await list.refresh()).map((video) => video.id)).toEqual([21, 15]);

        expect(get.mock.calls).toEqual([
            ['/api/video/updates/latest', { params: { since: 0 } }],
            ['/api/video/updates/latest', { params: { since: 100 } }],
            ['/api/video/updates/latest', { params: { since: 200 } }],
            ['/api/video/updates/latest', { params: { since: 200 } }],
            ['/api/video/updates/latest', { params: { since: 300 } }],
        ]);
    });

    it('counts deletions toward the 1000 slots and only loads retained incremental details', async () => {
        const list = new LatestVideoList();
        const initial = Array.from({ length: 1000 }, (_, index) => ({ ...queryRow, id: 1000 - index }));
        get.mockResolvedValueOnce({ data: { next_since: 100, items: initial } });
        expect(await list.refresh()).toHaveLength(1000);

        get.mockResolvedValueOnce({ data: { next_since: 200, items: [{ id: initial[0].id }] } });
        const deleted = await list.refresh();
        expect(deleted).toHaveLength(999);
        expect(deleted[0].id).toBe(999);

        const changes = Array.from({ length: 1001 }, (_, index) => (index === 1000 ? { id: 1001 + index } : { ...queryRow, id: 1001 + index }));
        get.mockResolvedValueOnce({ data: { next_since: 300, items: changes.toReversed() } });
        const videos = await list.refresh();
        expect(videos).toHaveLength(999);
        expect(videos[0].id).toBe(2000);
        expect(videos.at(-1)?.id).toBe(1002);
        expect(fetchVideoInfos).toHaveBeenCalledWith(changes.slice(1).toReversed().map((video) => ({ ...video, ongoing_tournament: false })), undefined, { refresh: true, skipMissing: true });
    });

    it('retries the same cursor after details fail to load', async () => {
        const list = new LatestVideoList();
        get.mockResolvedValue({ data: { next_since: 100, items: [queryRow] } });
        fetchVideoInfos.mockRejectedValueOnce(new Error('details unavailable'));
        await expect(list.refresh()).rejects.toThrow('details unavailable');
        expect((await list.refresh()).map((video) => video.id)).toEqual([12]);
        expect(get.mock.calls.slice(0, 2)).toEqual([
            ['/api/video/updates/latest', { params: { since: 0 } }],
            ['/api/video/updates/latest', { params: { since: 0 } }],
        ]);

        get.mockResolvedValue({ data: { next_since: 200, items: [{ ...queryRow, state: 'a' }] } });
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
        get.mockResolvedValueOnce({ data: { next_since: 0, items: [] } });
        expect(await list.refresh()).toEqual([]);
        get.mockResolvedValueOnce({ data: { next_since: 1, items: [queryRow] } });
        expect((await list.refresh()).map((video) => video.id)).toEqual([12]);
        expect(get).toHaveBeenLastCalledWith('/api/video/updates/latest', { params: { since: 0 } });
    });

    it('restores saved dynamic fields and only refreshes changed IDs', async () => {
        const first = new LatestVideoList();
        get.mockResolvedValueOnce({ data: { next_since: 100, items: [queryRow, { ...queryRow, id: 15 }] } });
        expect((await first.refresh()).map((video) => video.id)).toEqual([12, 15]);
        const callsBefore = fetchVideoInfos.mock.calls.length;

        const restored = new LatestVideoList();
        get.mockResolvedValueOnce({ data: { next_since: 200, items: [{ ...queryRow, id: 15, state: 'a' }] } });
        expect((await restored.refresh()).map((video) => video.id)).toEqual([15, 12]);
        expect(get).toHaveBeenLastCalledWith('/api/video/updates/latest', { params: { since: 100 } });

        const refreshCall = fetchVideoInfos.mock.calls[callsBefore] as FetchVideoInfosCall;
        expect(refreshCall[0].map((row) => row.id)).toEqual([15]);
        expect(refreshCall[2]).toEqual({ refresh: true, skipMissing: true });
        const cachedCall = fetchVideoInfos.mock.calls[callsBefore + 1] as FetchVideoInfosCall;
        expect(cachedCall[0].map((row) => row.id)).toEqual([12]);
        expect(cachedCall[2]).toEqual({ skipMissing: true });
    });

    it('ignores malformed saved state', async () => {
        localStorage.setItem('latest-video-list-v1', '{"version":1,"nextSince":-1,"items":[]}');
        get.mockResolvedValueOnce({ data: { next_since: 1, items: [queryRow] } });
        await new LatestVideoList().refresh();
        expect(get).toHaveBeenCalledWith('/api/video/updates/latest', { params: { since: 0 } });
    });
});
