import 'fake-indexeddb/auto';

import { afterAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { nextTick } from 'vue';

import { getDatabase, VIDEO_INFO_STORE_NAME } from './database';
import { serviceConfig } from './store';
import { clearUnpublishedVideoCache, fetchVideoInfo, fetchVideoInfos, setVideoInfoViewer, videoDisplayFields, videoInfoDownloads } from './videoInfoService';
import type { ParsedVideoInfo, VideoInfoProgress } from './videoInfoService';
import { fetchVideoList } from './videoService';

import type { VideoAbstract } from '@/utils/videoabstract';

const { get } = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock('@/http', () => ({ default: { get } }));
vi.mock('./store', async () => {
    const { ref } = await import('vue');
    return { serviceConfig: ref({ videoInfoBatchSize: 100, videoInfoBatchDelay: 250, videoInfoCacheUnpublished: false }) };
});

const publicRow = (id: number) => ({ id, ongoing_tournament: false });
const privateRow = (id: number) => ({ id, ongoing_tournament: true });
let sessionRevision = 0;

function parsed(id: number): ParsedVideoInfo {
    return {
        id,
        software: 'e',
        version: 'test 1.0',
        board: null,
        cpath: 10,
        epath: 5,
        ebspw: 4,
        etpw: 1,
        level: 'b',
        mode: '00',
        end_time: null,
        file_size: 123,
        timems: 1000,
        bv: 4,
        left: 5,
        right: 0,
        double: 1,
        left_ce: 3,
        right_ce: 0,
        flag: 0,
        double_ce: 1,
        path: 20,
        pluck: null,
        op: 1,
        isl: 0,
        cell0: 1,
        cell1: 2,
        cell2: 0,
        cell3: 0,
        cell4: 0,
        cell5: 0,
        cell6: 0,
        cell7: 0,
        cell8: 0,
        identifier: 'fixture',
        tournament_identifier: [],
    };
}

async function seedCached(ids: number[], cacheScope = 'public'): Promise<void> {
    const tx = (await getDatabase()).transaction(VIDEO_INFO_STORE_NAME, 'readwrite');
    await Promise.all(ids.map((id) => tx.store.put({ id, scope: cacheScope, data: parsed(id) })));
    await tx.done;
}

beforeEach(async () => {
    vi.stubGlobal('window', { location: { pathname: '/', search: '', hash: '#/player/7/videos' } });
    get.mockReset();
    setVideoInfoViewer(7, ++sessionRevision);
    serviceConfig.value.videoInfoCacheUnpublished = false;
    serviceConfig.value.videoInfoBatchSize = 100;
    const db = await getDatabase();
    await db.clear(VIDEO_INFO_STORE_NAME);
    get.mockImplementation((_url: string, options: { params: { ids: string } }) => Promise.resolve({ data: options.params.ids.split(',').map((id) => ({ ...parsed(Number(id)), ongoing_tournament: false })) }));
});

afterAll(async () => {
    (await getDatabase()).close();
    vi.unstubAllGlobals();
});

describe('parsed video cache', () => {
    it('preserves boards and new parser fields through download, storage and VideoAbstract construction', async () => {
        const row = { ...parsed(7), level: 'c2_3_2', board: Uint8Array.of(0x21), cpath: 0, epath: 0, ebspw: 0, etpw: 0 };
        get.mockImplementation((url: string) => Promise.resolve({ data: url === '/api/userprofile/videolist' ? [publicRow(7)] : [{ ...row, board: 'IQ==', ongoing_tournament: false }] }));
        const expected = { version: row.version, board: row.board, cpath: 0, epath: 0, ebspw: 0, etpw: 0 };
        const decode = vi.spyOn(globalThis, 'atob');
        try {
            expect(await fetchVideoList('/api/userprofile/videolist')).toMatchObject([expected]);
            expect(await (await getDatabase()).get(VIDEO_INFO_STORE_NAME, ['public', 7])).toEqual({ id: 7, scope: 'public', data: row });
            expect(await fetchVideoList('/api/userprofile/videolist')).toMatchObject([expected]);
            expect(get.mock.calls.filter(([url]) => url === '/api/video/staticdetailbatch')).toHaveLength(1);
            expect(decode).toHaveBeenCalledOnce();
        } finally {
            decode.mockRestore();
        }
    });

    it('batches ID-only lookups and shares their complete in-flight requests', async () => {
        const first = fetchVideoInfo(2);
        const duplicate = fetchVideoInfo(2);
        const second = fetchVideoInfo(1);
        expect(duplicate).toBe(first);
        const videos = await Promise.all([first, second]);
        expect(videos.map((video) => video.id)).toEqual([2, 1]);
        expect(get.mock.calls).toEqual([['/api/video/staticdetailbatch', { params: { ids: '2,1' } }]]);
        expect(await fetchVideoInfo(2)).toEqual(parsed(2));
        expect(get).toHaveBeenCalledOnce();
    });

    it('bounds ID-only batches and lets available IDs load alongside a missing ID', async () => {
        serviceConfig.value.videoInfoBatchSize = 2;
        get.mockImplementation((_url: string, options: { params: { ids: string } }) => Promise.resolve({ data: options.params.ids.split(',').map(Number).filter((id) => id !== 404).map((id) => ({ ...parsed(id), ongoing_tournament: false })) }));
        const results = await Promise.allSettled([fetchVideoInfo(1), fetchVideoInfo(404), fetchVideoInfo(2)]);
        expect(results[0].status).toBe('fulfilled');
        expect(results[1]).toMatchObject({ status: 'rejected', reason: new Error('Video 404 is missing or unavailable.') });
        expect(results[2].status).toBe('fulfilled');
        expect(get.mock.calls).toEqual([
            ['/api/video/staticdetailbatch', { params: { ids: '1,404' } }],
            ['/api/video/staticdetailbatch', { params: { ids: '2' } }],
        ]);
    });

    it('rejects an ID-only private result from a previous session while allowing public lookups to finish', async () => {
        serviceConfig.value.videoInfoCacheUnpublished = true;
        const response = Promise.withResolvers<{ data: (ParsedVideoInfo & { ongoing_tournament: boolean })[] }>();
        get.mockImplementationOnce(() => response.promise);
        const completed = Promise.allSettled([fetchVideoInfo(3), fetchVideoInfo(4)]);
        await vi.waitFor(() => {
            expect(get).toHaveBeenCalledOnce();
        });
        setVideoInfoViewer(8, ++sessionRevision);
        response.resolve({ data: [{ ...parsed(3), ...privateRow(3) }, { ...parsed(4), ...publicRow(4) }] });
        const [privateResult, publicResult] = await completed;
        expect(privateResult).toMatchObject({ status: 'rejected', reason: new Error('Login session changed.') });
        expect(publicResult.status).toBe('fulfilled');
        expect(await (await getDatabase()).get(VIDEO_INFO_STORE_NAME, ['public', 3])).toBeUndefined();
        expect(await (await getDatabase()).get(VIDEO_INFO_STORE_NAME, ['user:7', 3])).toBeUndefined();
        expect(await (await getDatabase()).get(VIDEO_INFO_STORE_NAME, ['user:8', 3])).toBeUndefined();
    });

    it('allows retry after an ID-only download failure', async () => {
        get.mockRejectedValueOnce(new Error('network'));
        await expect(fetchVideoInfo(5)).rejects.toThrow('network');
        await expect(fetchVideoInfo(5)).resolves.toMatchObject({ id: 5 });
        expect(get.mock.calls).toHaveLength(2);
    });

    it('invalidates cached changed IDs and rebuilds only the rows still available', async () => {
        await fetchVideoInfos([publicRow(1), publicRow(2)]);
        const db = await getDatabase();
        await db.put(VIDEO_INFO_STORE_NAME, { id: 2, scope: 'user:7', data: parsed(2) });
        get.mockResolvedValueOnce({ data: [{ ...parsed(1), timems: 2000, ongoing_tournament: false }] });
        const refreshed = await fetchVideoInfos([publicRow(1), publicRow(2)], undefined, { refresh: true, skipMissing: true });
        expect(refreshed).toMatchObject([{ id: 1, timems: 2000 }]);
        expect(await db.get(VIDEO_INFO_STORE_NAME, ['public', 1])).toMatchObject({ data: { timems: 2000 } });
        expect(await db.get(VIDEO_INFO_STORE_NAME, ['public', 2])).toBeUndefined();
        expect(await db.get(VIDEO_INFO_STORE_NAME, ['user:7', 2])).toBeUndefined();
        expect(get).toHaveBeenCalledTimes(2);
    });

    it('does not treat a failed refresh request as missing rows', async () => {
        await fetchVideoInfos([publicRow(1)]);
        get.mockRejectedValueOnce(new Error('network'));
        await expect(fetchVideoInfos([publicRow(1)], undefined, { refresh: true, skipMissing: true })).rejects.toThrow('network');
        expect(await fetchVideoInfos([publicRow(1)], undefined, { refresh: true, skipMissing: true })).toMatchObject([{ id: 1 }]);
    });

    it('does not reuse a lookup that was already in flight before invalidation', async () => {
        const response = Promise.withResolvers<{ data: (ParsedVideoInfo & { ongoing_tournament: boolean })[] }>();
        get.mockImplementationOnce(() => response.promise);
        const original = fetchVideoInfo(1);
        await vi.waitFor(() => {
            expect(get).toHaveBeenCalledOnce();
        });
        const refreshed = fetchVideoInfos([publicRow(1)], undefined, { refresh: true, skipMissing: true });
        get.mockResolvedValueOnce({ data: [] });
        response.resolve({ data: [{ ...parsed(1), ongoing_tournament: false }] });
        expect(await original).toMatchObject({ id: 1 });
        expect(await refreshed).toEqual([]);
        expect(get).toHaveBeenCalledTimes(2);
        expect(await (await getDatabase()).get(VIDEO_INFO_STORE_NAME, ['public', 1])).toBeUndefined();
    });

    it('classifies ID-only private results before caching and only reads the current user scope', async () => {
        get.mockResolvedValue({ data: [{ ...parsed(3), ongoing_tournament: true }] });
        await fetchVideoInfo(3);
        await fetchVideoInfo(3);
        expect(get).toHaveBeenCalledTimes(2);
        expect(await (await getDatabase()).count(VIDEO_INFO_STORE_NAME)).toBe(0);
        serviceConfig.value.videoInfoCacheUnpublished = true;
        await fetchVideoInfo(3);
        expect(await fetchVideoInfo(3)).toEqual(parsed(3));
        expect(get).toHaveBeenCalledTimes(3);
        expect(await (await getDatabase()).get(VIDEO_INFO_STORE_NAME, ['public', 3])).toBeUndefined();
        expect(await (await getDatabase()).get(VIDEO_INFO_STORE_NAME, ['user:7', 3])).toMatchObject({ data: parsed(3) });
        setVideoInfoViewer(8, ++sessionRevision);
        get.mockResolvedValue({ data: [] });
        await expect(fetchVideoInfo(3)).rejects.toThrow('missing or unavailable');
        expect(get).toHaveBeenCalledTimes(4);
    });

    it('preserves zero-time and nullable generated-statistic semantics', () => {
        expect(videoDisplayFields({ ...parsed(1), timems: 0 })).toMatchObject({ bvs: 0, iqg: 0, stnb: 0 });
        expect(videoDisplayFields({ ...parsed(1), bv: null, left: null })).toMatchObject({ cl: null, bvs: null, ioe: null, stnb: null });
    });

    it('merges duplicate requests, preserves query order and restores generated fields', async () => {
        const first = fetchVideoInfos([publicRow(2), publicRow(1), publicRow(2)]);
        const second = fetchVideoInfos([publicRow(1)]);
        const [rows] = await Promise.all([first, second]);
        expect(rows.map((row) => row.id)).toEqual([2, 1, 2]);
        expect(get).toHaveBeenCalledOnce();
        expect(videoDisplayFields(rows[0])).toMatchObject({ cl: 6, ce: 4, bvs: 4, thrp: 1, file_size: 123 });
        expect(await fetchVideoInfos([publicRow(2)])).toHaveLength(1);
        expect(get).toHaveBeenCalledOnce();
        const db = await getDatabase();
        expect(await db.get(VIDEO_INFO_STORE_NAME, ['public', 2])).toEqual({ id: 2, scope: 'public', data: parsed(2) });
    });

    it.each(['before batch', 'during request'] as const)('keeps public video loading alive when automatic login finishes %s', async (stage) => {
        setVideoInfoViewer(0, ++sessionRevision);
        const response = Promise.withResolvers<{ data: (ParsedVideoInfo & { ongoing_tournament: boolean })[] }>();
        get.mockReturnValue(response.promise);
        const loading = fetchVideoInfos([publicRow(9)]);
        const completed = expect(loading).resolves.toMatchObject([{ id: 9, timems: 1000 }]);
        if (stage === 'during request') {
            await vi.waitFor(() => {
                expect(get).toHaveBeenCalledOnce();
            });
        }
        setVideoInfoViewer(7, ++sessionRevision);
        const afterLogin = expect(fetchVideoInfos([publicRow(9)])).resolves.toMatchObject([{ id: 9, timems: 1000 }]);
        response.resolve({ data: [{ ...parsed(9), ongoing_tournament: false }] });
        await Promise.all([completed, afterLogin]);
        expect(get).toHaveBeenCalledOnce();
        expect(await (await getDatabase()).get(VIDEO_INFO_STORE_NAME, ['public', 9])).toEqual({ id: 9, scope: 'public', data: parsed(9) });
    });

    it('fetches unpublished entries live by default and isolates opted-in entries by user', async () => {
        get.mockResolvedValue({ data: [{ ...parsed(3), ongoing_tournament: true }] });
        await fetchVideoInfos([privateRow(3)]);
        await fetchVideoInfos([privateRow(3)]);
        expect(get).toHaveBeenCalledTimes(2);
        serviceConfig.value.videoInfoCacheUnpublished = true;
        await fetchVideoInfos([privateRow(3)]);
        await fetchVideoInfos([privateRow(3)]);
        expect(get).toHaveBeenCalledTimes(3);
        setVideoInfoViewer(8, ++sessionRevision);
        await fetchVideoInfos([privateRow(3)]);
        expect(get).toHaveBeenCalledTimes(4);
        serviceConfig.value.videoInfoCacheUnpublished = false;
        await clearUnpublishedVideoCache();
        expect(await (await getDatabase()).get(VIDEO_INFO_STORE_NAME, ['user:8', 3])).toBeUndefined();
    });

    it('shows unique download progress across batches and releases it after failure', async () => {
        serviceConfig.value.videoInfoBatchSize = 1;
        get.mockImplementationOnce(() => Promise.resolve({ data: [{ ...parsed(1), ongoing_tournament: false }] }));
        get.mockRejectedValueOnce(new Error('network'));
        const loading = fetchVideoInfos([publicRow(1), publicRow(1), publicRow(2)]);
        const rejected = expect(loading).rejects.toThrow('network');
        await vi.waitFor(() => {
            expect(get).toHaveBeenCalledOnce();
        });
        await vi.waitFor(() => {
            expect([...videoInfoDownloads.value[0].items.values()]).toEqual([true, false]);
        });
        expect(videoInfoDownloads.value[0].page).toBe('/player/7/videos');
        await rejected;
        expect(videoInfoDownloads.value).toEqual([]);
        await fetchVideoInfos([publicRow(1), publicRow(2)]);
        expect(get.mock.calls.at(-1)?.[1]).toEqual({ params: { ids: '2' } });
    });

    it('publishes the first visible batch before the remaining download completes', async () => {
        const rows = Array.from({ length: 160 }, (_, index) => publicRow(index + 1));
        const remaining = Promise.withResolvers<{ data: (ParsedVideoInfo & { ongoing_tournament: boolean })[] }>();
        get.mockResolvedValueOnce({ data: rows });
        get.mockImplementationOnce((_url: string, options: { params: { ids: string } }) => Promise.resolve({ data: options.params.ids.split(',').map((id) => ({ ...parsed(Number(id)), ongoing_tournament: false })) }));
        get.mockReturnValueOnce(remaining.promise);
        const onBatch = vi.fn<(rows: VideoAbstract[]) => void>();
        const onProgress = vi.fn<(progress: VideoInfoProgress) => void>();
        const loading = fetchVideoList('/api/userprofile/videolist', { user_id: 7 }, { onBatch, onProgress });
        await vi.waitFor(() => {
            expect(get).toHaveBeenCalledTimes(3);
        });
        expect(onBatch).toHaveBeenCalledOnce();
        expect(onBatch.mock.calls[0][0].map((row) => row.id)).toEqual(rows.slice(0, 100).map((row) => row.id));
        expect(onProgress).toHaveBeenCalledWith({ completed: 100, total: 160 });
        remaining.resolve({ data: rows.slice(100).map((row) => ({ ...parsed(row.id), ...row })) });
        expect(await loading).toHaveLength(160);
        expect(onProgress).toHaveBeenLastCalledWith({ completed: 160, total: 160 });
    });

    it('grows table batches from cached rows while preserving the configured HTTP queue size', async () => {
        const ids = Array.from({ length: 1501 }, (_, index) => index + 1);
        await seedCached(ids.slice(0, 1001));
        serviceConfig.value.videoInfoBatchSize = 80;
        get.mockResolvedValueOnce({ data: ids.map(publicRow) });
        const onBatch = vi.fn<(rows: VideoAbstract[]) => void>();
        const requestSizes: number[] = [];
        const requestedIds: number[] = [];
        get.mockImplementation((_url: string, options: { params: { ids: string } }) => {
            const batchIds = options.params.ids.split(',').map(Number);
            requestSizes.push(batchIds.length);
            requestedIds.push(...batchIds);
            return Promise.resolve({ data: batchIds.map((id) => ({ ...parsed(id), ...publicRow(id) })) });
        });
        const rows = await fetchVideoList('/api/userprofile/videolist', { user_id: 7 }, { onBatch });
        expect(rows.map((row) => row.id)).toEqual(ids);
        expect(onBatch.mock.calls.map(([batch]) => batch.length)).toEqual([1001, 201, 241, 58]);
        expect(onBatch.mock.calls.flatMap(([batch]) => batch.map((row) => row.id))).toEqual(ids);
        expect(requestedIds).toEqual(ids.slice(1001));
        expect(requestSizes).toEqual([80, 80, 41, 80, 80, 80, 1, 58]);
    });

    it('publishes all cache hits once even across storage chunks and small download batches', async () => {
        const ids = Array.from({ length: 650 }, (_, index) => 650 - index);
        await seedCached(ids);
        serviceConfig.value.videoInfoBatchSize = 1;
        const onBatch = vi.fn<(rows: ParsedVideoInfo[]) => void>();
        const onProgress = vi.fn<(progress: VideoInfoProgress) => void>();
        const rows = await fetchVideoInfos(ids.map(publicRow), onBatch, { onProgress });
        expect(onBatch).toHaveBeenCalledOnce();
        expect(onBatch.mock.calls[0][0].map((row) => row.id)).toEqual(ids);
        expect(rows.map((row) => row.id)).toEqual(ids);
        expect(onProgress.mock.calls.map(([progress]) => progress)).toEqual([{ completed: 0, total: 650 }, { completed: 650, total: 650 }]);
        expect(get).not.toHaveBeenCalled();
        expect(videoInfoDownloads.value).toEqual([]);
    });

    it('publishes every cached row before downloading only the missing IDs in batches', async () => {
        const ids = Array.from({ length: 60 }, (_, index) => index + 1);
        const cachedIds = ids.filter((id) => id % 2 === 0);
        const missingIds = ids.filter((id) => id % 2 !== 0);
        await seedCached(cachedIds);
        serviceConfig.value.videoInfoBatchSize = 25;
        const remaining = Promise.withResolvers<{ data: (ParsedVideoInfo & { ongoing_tournament: boolean })[] }>();
        get.mockReturnValueOnce(remaining.promise);
        const onBatch = vi.fn<(rows: ParsedVideoInfo[]) => void>();
        const onProgress = vi.fn<(progress: VideoInfoProgress) => void>();
        const loading = fetchVideoInfos(ids.map(publicRow), onBatch, { onProgress });
        await vi.waitFor(() => {
            expect(get).toHaveBeenCalledOnce();
        });
        expect(onBatch).toHaveBeenCalledOnce();
        expect(onBatch.mock.calls[0][0].map((row) => row.id)).toEqual(cachedIds);
        expect(onProgress).toHaveBeenLastCalledWith({ completed: 30, total: 60 });
        expect(get).toHaveBeenLastCalledWith('/api/video/staticdetailbatch', { params: { ids: missingIds.slice(0, 25).join(',') } });
        remaining.resolve({ data: missingIds.slice(0, 25).map((id) => ({ ...parsed(id), ...publicRow(id) })) });
        expect((await loading).map((row) => row.id)).toEqual(ids);
        expect(get).toHaveBeenCalledTimes(2);
        expect(get).toHaveBeenLastCalledWith('/api/video/staticdetailbatch', { params: { ids: missingIds.slice(25).join(',') } });
        expect(onBatch).toHaveBeenCalledTimes(3);
        expect(onProgress).toHaveBeenLastCalledWith({ completed: 60, total: 60 });
    });

    it('does not publish cached private rows after the viewer changes during the cache read', async () => {
        serviceConfig.value.videoInfoCacheUnpublished = true;
        const ids = Array.from({ length: 250 }, (_, index) => index + 1);
        await seedCached(ids, 'user:7');
        const onBatch = vi.fn<(rows: ParsedVideoInfo[]) => void>();
        const loading = fetchVideoInfos(ids.map(privateRow), onBatch);
        const rejected = expect(loading).rejects.toThrow('Login session changed.');
        setVideoInfoViewer(8, ++sessionRevision);
        await rejected;
        expect(onBatch).not.toHaveBeenCalled();
        expect(get).not.toHaveBeenCalled();
    });

    it('returns downloaded data when writing to IndexedDB fails', async () => {
        const db = await getDatabase();
        vi.spyOn(db, 'transaction').mockImplementation(() => {
            throw new Error('quota');
        });
        try {
            expect(await fetchVideoInfos([publicRow(5)])).toHaveLength(1);
        } finally {
            vi.restoreAllMocks();
        }
    });

    it('does not persist an unpublished response after the user disables caching in flight', async () => {
        serviceConfig.value.videoInfoCacheUnpublished = true;
        const response = Promise.withResolvers<{ data: (ParsedVideoInfo & { ongoing_tournament: boolean })[] }>();
        get.mockReturnValue(response.promise);
        const loading = fetchVideoInfos([privateRow(6)]);
        await vi.waitFor(() => {
            expect(get).toHaveBeenCalledOnce();
        });
        serviceConfig.value.videoInfoCacheUnpublished = false;
        await nextTick();
        response.resolve({ data: [{ ...parsed(6), ongoing_tournament: true }] });
        await loading;
        expect(await (await getDatabase()).get(VIDEO_INFO_STORE_NAME, ['user:7', 6])).toBeUndefined();
    });

    it('rejects an old-session response without writing private data for the next user', async () => {
        serviceConfig.value.videoInfoCacheUnpublished = true;
        const response = Promise.withResolvers<{ data: (ParsedVideoInfo & { ongoing_tournament: boolean })[] }>();
        get.mockReturnValue(response.promise);
        const loading = fetchVideoInfos([privateRow(7)]);
        const rejected = expect(loading).rejects.toThrow('Login session changed');
        await vi.waitFor(() => {
            expect(get).toHaveBeenCalledOnce();
        });
        setVideoInfoViewer(8, ++sessionRevision);
        response.resolve({ data: [{ ...parsed(7), ongoing_tournament: true }] });
        await rejected;
        expect(await (await getDatabase()).count(VIDEO_INFO_STORE_NAME)).toBe(0);
        expect(videoInfoDownloads.value).toEqual([]);
    });
});
