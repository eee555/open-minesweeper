import { computed, reactive, watch } from 'vue';

import { getDatabase, VIDEO_INFO_STORE_NAME } from './database';
import { serviceConfig } from './store';

import $axios from '@/http';
import type { MS_Mode, MS_Software } from '@/utils/ms_const';
import { VideoAbstract } from '@/utils/videoabstract';
import { decodeBoardBitmap } from '@/utils/videoBoard';

export interface ParsedVideoInfo {
    id: number;
    software: MS_Software;
    version: string;
    board: Uint8Array | null;
    level: string;
    mode: MS_Mode;
    end_time: string | null;
    file_size: number;
    timems: number;
    bv: number | null;
    left: number | null;
    right: number | null;
    double: number | null;
    left_ce: number | null;
    right_ce: number | null;
    double_ce: number | null;
    path: number | null;
    cpath: number | null;
    epath: number | null;
    ebspw: number | null;
    etpw: number | null;
    pluck: number | null;
    flag: number | null;
    op: number | null;
    isl: number | null;
    cell0: number | null;
    cell1: number | null;
    cell2: number | null;
    cell3: number | null;
    cell4: number | null;
    cell5: number | null;
    cell6: number | null;
    cell7: number | null;
    cell8: number | null;
    identifier: string;
    tournament_identifier: string[];
}

type ParsedVideoInfoResponse = Omit<ParsedVideoInfo, 'board'> & { board: string | null; ongoing_tournament: boolean };

export interface VideoMetadata {
    id: number;
    ongoing_tournament: boolean;
    player?: number;
    player_id?: number;
    upload_time?: string;
    state?: string;
}

interface VideoInfoReference {
    id: number;
    ongoing_tournament?: boolean;
}

export interface VideoInfoProgress {
    completed: number;
    total: number;
}

interface VideoInfoOptions {
    refresh?: boolean;
    skipMissing?: boolean;
    getBatchSize?: (loaded: number) => number;
    onProgress?: (progress: VideoInfoProgress) => void;
}

class UnavailableVideoError extends Error {
    public constructor(id: number) {
        super(`Video ${id} is missing or unavailable.`);
    }
}

interface CacheRow {
    id: number;
    scope: string;
    data: ParsedVideoInfo;
}

function parsedFields(row: ParsedVideoInfo & { ongoing_tournament: boolean }): ParsedVideoInfo {
    const data = { ...row };
    Reflect.deleteProperty(data, 'ongoing_tournament');
    return data;
}

interface Viewer {
    id: number;
    revision: number;
}

interface PendingRequest {
    row: VideoInfoReference;
    viewer: Viewer;
    promise: Promise<ParsedVideoInfo>;
    resolve: (data: ParsedVideoInfo) => void;
    reject: (error: unknown) => void;
    inFlight: boolean;
    refresh: boolean;
}

interface DownloadTask {
    page: string;
    items: Map<string, boolean>;
}

const pending = new Map<string, PendingRequest>();
const downloads = reactive(new Map<symbol, DownloadTask>());
// Public parsed fields and requests are shared across login sessions.
const PUBLIC_VIEWER: Viewer = { id: 0, revision: -1 };
let currentViewer: Viewer = { id: 0, revision: 0 };
let running = false;
let timer: ReturnType<typeof setTimeout> | undefined;
const infoRequests = new Map<string, Promise<ParsedVideoInfo>>();

export const videoInfoDownloads = computed(() => [...downloads.values()]);

function viewer(): Viewer {
    return { ...currentViewer };
}

function sameViewer(value: Viewer): boolean {
    return value === PUBLIC_VIEWER || (value.id === currentViewer.id && value.revision === currentViewer.revision);
}

export function setVideoInfoViewer(id: number, revision: number): void {
    currentViewer = { id, revision };
}

function scope(row: VideoInfoReference, value: Viewer): string {
    return row.ongoing_tournament === false ? 'public' : `user:${value.id}`;
}

function canCache(row: VideoInfoReference, value: Viewer): boolean {
    return row.ongoing_tournament !== true || (value.id > 0 && serviceConfig.value.videoInfoCacheUnpublished);
}

export function videoInfoBatchSize(): number {
    const value = Math.trunc(serviceConfig.value.videoInfoBatchSize);
    return Number.isFinite(value) ? Math.max(1, Math.min(100, value)) : 100;
}

function batchDelay(): number {
    const value = serviceConfig.value.videoInfoBatchDelay;
    return Number.isFinite(value) ? Math.max(250, Math.min(60000, value)) : 250;
}

async function readCached(rows: VideoInfoReference[], value: Viewer): Promise<Map<number, ParsedVideoInfo>> {
    const result = new Map<number, ParsedVideoInfo>();
    const unpublished = new Set<number>();
    try {
        const db = await getDatabase();
        for (let offset = 0; offset < rows.length; offset += 200) {
            const tx = db.transaction(VIDEO_INFO_STORE_NAME);
            const found = await Promise.all(rows.slice(offset, offset + 200).map(async (row) => {
                const candidates = row.ongoing_tournament === undefined ? [{ ...row, ongoing_tournament: false }, { ...row, ongoing_tournament: true }] : [row];
                for (const candidate of candidates) {
                    if (!canCache(candidate, value)) continue;
                    const cached = await tx.store.get([scope(candidate, value), row.id]) as CacheRow | undefined;
                    if (cached !== undefined) return { data: cached.data, unpublished: candidate.ongoing_tournament === true };
                }
                return undefined;
            }));
            await tx.done;
            for (const cached of found) {
                if (cached !== undefined && (!cached.unpublished || sameViewer(value))) {
                    result.set(cached.data.id, cached.data);
                    if (cached.unpublished) unpublished.add(cached.data.id);
                }
            }
        }
    } catch {
        // Read failures fall back to the batch API.
    }
    if (!sameViewer(value) || !serviceConfig.value.videoInfoCacheUnpublished) {
        for (const id of unpublished) result.delete(id);
    }
    return result;
}

async function writeCached(rows: (ParsedVideoInfo & { ongoing_tournament: boolean })[], value: Viewer): Promise<void> {
    if (rows.length === 0 || !sameViewer(value)) return;
    try {
        const db = await getDatabase();
        const tx = db.transaction(VIDEO_INFO_STORE_NAME, 'readwrite');
        for (const row of rows) {
            if (!sameViewer(value) || !canCache(row, value)) continue;
            await tx.store.put({ id: row.id, scope: scope(row, value), data: parsedFields(row) } satisfies CacheRow);
        }
        await tx.done;
    } catch {
        // A full or disabled database must not discard successful downloads.
    }
}

async function invalidateCached(rows: VideoInfoReference[], value: Viewer): Promise<void> {
    if (rows.length === 0) return;
    try {
        const db = await getDatabase();
        const tx = db.transaction(VIDEO_INFO_STORE_NAME, 'readwrite');
        const userId = value === PUBLIC_VIEWER ? currentViewer.id : value.id;
        for (const row of rows) {
            await tx.store.delete(['public', row.id]);
            await tx.store.delete([`user:${userId}`, row.id]);
        }
        await tx.done;
    } catch {
        // Refresh requests bypass cached reads even when local invalidation fails.
    }
}

export async function clearUnpublishedVideoCache(userId = currentViewer.id): Promise<void> {
    if (userId < 1) return;
    try {
        const db = await getDatabase();
        const tx = db.transaction(VIDEO_INFO_STORE_NAME, 'readwrite');
        let cursor = await tx.store.index('scope').openCursor(`user:${userId}`);
        while (cursor) {
            await cursor.delete();
            cursor = await cursor.continue();
        }
        await tx.done;
    } catch {
        // Disabling the policy also prevents reads/writes, even if storage itself is unavailable.
    }
}

watch(() => serviceConfig.value.videoInfoCacheUnpublished, (enabled) => {
    if (!enabled) void clearUnpublishedVideoCache();
}, { flush: 'sync' });

function schedule(): void {
    if (running || timer !== undefined || pending.size === 0) return;
    timer = setTimeout(() => {
        timer = undefined;
        void processBatch();
    }, batchDelay());
}

async function processBatch(): Promise<void> {
    const first = [...pending.values()].find((request) => !request.inFlight);
    if (first === undefined) return;
    const entries = [...pending.entries()].filter(([, request]) => !request.inFlight && request.viewer.id === first.viewer.id && request.viewer.revision === first.viewer.revision).slice(0, videoInfoBatchSize());
    running = true;
    entries.forEach(([, request]) => {
        request.inFlight = true;
    });
    try {
        // Invalidate after earlier batches finish so an older in-flight response cannot restore stale data.
        await invalidateCached(entries.filter(([, request]) => request.refresh).map(([, request]) => request.row), first.viewer);
        const response = await $axios.get<ParsedVideoInfoResponse[]>('/api/video/staticdetailbatch', { params: { ids: entries.map(([, request]) => request.row.id).join(',') } });
        const data = response.data.map((row) => ({ ...row, board: row.board === null ? null : decodeBoardBitmap(row.board) }));
        await writeCached(data.filter((row) => !row.ongoing_tournament), PUBLIC_VIEWER);
        await writeCached(data.filter((row) => row.ongoing_tournament), first.viewer);
        const found = new Map(data.map((row) => [row.id, row]));
        for (const [, request] of entries) {
            const row = found.get(request.row.id);
            if (row === undefined) request.reject(new UnavailableVideoError(request.row.id));
            else if (row.ongoing_tournament && (request.viewer === PUBLIC_VIEWER || !sameViewer(request.viewer))) request.reject(new Error('Login session changed.'));
            else request.resolve(parsedFields(row));
        }
    } catch (error) {
        entries.forEach(([, request]) => {
            request.reject(error);
        });
    } finally {
        entries.forEach(([key]) => {
            pending.delete(key);
        });
        running = false;
        schedule();
    }
}

function enqueue(row: VideoInfoReference, value: Viewer, refresh = false): Promise<ParsedVideoInfo> {
    const requestViewer = row.ongoing_tournament === false ? PUBLIC_VIEWER : value;
    const key = `${requestViewer.id}:${requestViewer.revision}:${row.id}${refresh ? ':refresh' : ''}`;
    const existing = pending.get(key);
    if (existing !== undefined) return existing.promise;
    const deferred = Promise.withResolvers<ParsedVideoInfo>();
    pending.set(key, { ...deferred, row, viewer: requestViewer, inFlight: false, refresh });
    schedule();
    return deferred.promise;
}

export async function fetchVideoInfos<Row extends VideoInfoReference>(rows: Row[], onBatch?: (batch: (Row & ParsedVideoInfo)[]) => void, options: VideoInfoOptions = {}): Promise<(Row & ParsedVideoInfo)[]> {
    const { refresh = false, skipMissing = false } = options;
    const value = viewer();
    const unique = [...new Map(rows.map((row) => [row.id, row])).values()];
    if (unique.some((row) => !Number.isSafeInteger(row.id) || row.id < 1)) throw new Error('Invalid server video ID.');
    const found = new Map<number, ParsedVideoInfo>();
    const completed = new Set<number>();
    let taskId: symbol | undefined;
    const report = (updated: VideoInfoReference[] = []): void => {
        options.onProgress?.({ completed: completed.size, total: unique.length });
        if (taskId !== undefined) {
            for (const row of updated) downloads.get(taskId)?.items.set(`${scope(row, value)}:${row.id}`, completed.has(row.id));
        }
    };
    try {
        const emit = (ids: Set<number>): void => {
            if (onBatch === undefined || ids.size === 0) return;
            const batch: (Row & ParsedVideoInfo)[] = [];
            for (const row of rows) {
                const data = found.get(row.id);
                if (data !== undefined && ids.has(row.id)) batch.push({ ...data, ...row });
            }
            if (batch.length > 0) onBatch(batch);
        };
        report();
        const cached = refresh ? new Map<number, ParsedVideoInfo>() : await readCached(unique, value);
        for (const [id, data] of cached) {
            found.set(id, data);
            completed.add(id);
        }
        if (unique.some((row) => row.ongoing_tournament === true) && !sameViewer(value)) throw new Error('Login session changed.');
        if (cached.size > 0) {
            // Publish all cache hits together; only network misses use progressive batches.
            emit(new Set(cached.keys()));
            report();
        }
        const missing = unique.filter((row) => !found.has(row.id));
        if (missing.length > 0) {
            taskId = Symbol('video-download');
            const { hash, pathname, search } = window.location;
            const page = hash?.startsWith('#/') ? hash.slice(1).split('#')[0] : pathname + search;
            downloads.set(taskId, { page, items: new Map(unique.map((row) => [`${scope(row, value)}:${row.id}`, completed.has(row.id)])) });
        }
        for (let offset = 0; offset < missing.length;) {
            // Caller batches control publication; the queue still bounds each HTTP request.
            const requestedSize = options.getBatchSize?.(found.size) ?? videoInfoBatchSize();
            const batchSize = Number.isFinite(requestedSize) ? Math.max(1, Math.ceil(requestedSize)) : videoInfoBatchSize();
            const slice = missing.slice(offset, offset + batchSize);
            offset += slice.length;
            const settled = await Promise.allSettled(slice.map(async (row) => {
                const data = await enqueue(row, value, refresh);
                found.set(row.id, data);
                completed.add(row.id);
            }));
            settled.forEach((result, index) => {
                if (skipMissing && result.status === 'rejected' && result.reason instanceof UnavailableVideoError) completed.add(slice[index].id);
            });
            if (slice.some((row) => row.ongoing_tournament === true) && !sameViewer(value)) throw new Error('Login session changed.');
            emit(new Set(slice.filter((row) => found.has(row.id)).map((row) => row.id)));
            report(slice);
            const failure = settled.find((result) => result.status === 'rejected' && !(skipMissing && result.reason instanceof UnavailableVideoError));
            if (failure?.status === 'rejected') throw failure.reason instanceof Error ? failure.reason : new Error(String(failure.reason));
        }
        if (unique.some((row) => row.ongoing_tournament === true) && !sameViewer(value)) throw new Error('Login session changed.');
        return rows.flatMap((row) => {
            const data = found.get(row.id);
            if (data !== undefined) return [{ ...data, ...row }];
            if (skipMissing) return [];
            throw new Error(`Video ${row.id} is unavailable.`);
        });
    } finally {
        if (taskId !== undefined) downloads.delete(taskId);
    }
}

/** Read stable fields by ID; the batch response determines their public or user cache scope. */
export function fetchVideoInfo(id: number): Promise<ParsedVideoInfo> {
    if (!Number.isSafeInteger(id) || id < 1) return Promise.reject(new Error('Invalid server video ID.'));
    const value = viewer();
    const key = `${value.id}:${value.revision}:${id}`;
    const existing = infoRequests.get(key);
    if (existing !== undefined) return existing;
    const request = fetchVideoInfos([{ id }]).then(([row]) => row).finally(() => {
        infoRequests.delete(key);
    });
    infoRequests.set(key, request);
    return request;
}

function sum(values: (number | null)[]): number | null {
    return values.some((value) => value === null) ? null : values.reduce<number>((total, value) => total + (value ?? 0), 0);
}

export type VideoDisplayFields = ParsedVideoInfo & Record<'cl' | 'ce' | 'bvs' | 'iqg' | 'left_s' | 'right_s' | 'double_s' | 'cl_s' | 'left_ces' | 'right_ces' | 'double_ces' | 'ce_s' | 'flag_s' | 'ioe' | 'thrp' | 'corr' | 'stnb', number | null>;

/** Restore generated statistics for existing tables/exports without storing duplicate values. */
export function videoDisplayFields(data: ParsedVideoInfo): VideoDisplayFields {
    const cl = sum([data.left, data.right, data.double]);
    const ce = sum([data.left_ce, data.right_ce, data.double_ce]);
    const time = data.timems / 1000;
    const rate = (value: number | null) => (value === null ? null : time === 0 ? 0 : value / time);
    const ratio = (a: number | null, b: number | null) => (a === null || b === null || b === 0 ? null : a / b);
    const video = new VideoAbstract({ ...data, bv: data.bv ?? NaN, cl, ce });
    return {
        ...data,
        cl,
        ce,
        bvs: rate(data.bv),
        iqg: time === 0 ? 0 : data.bv === null ? null : data.bv / time ** 1.7,
        left_s: rate(data.left),
        right_s: rate(data.right),
        double_s: rate(data.double),
        cl_s: rate(cl),
        left_ces: rate(data.left_ce),
        right_ces: rate(data.right_ce),
        double_ces: rate(data.double_ce),
        ce_s: rate(ce),
        flag_s: rate(data.flag),
        ioe: ratio(data.bv, cl),
        thrp: ratio(data.bv, ce),
        corr: ratio(ce, cl),
        stnb: time === 0 ? 0 : Number.isFinite(video.stnb) ? video.stnb : null,
    };
}
