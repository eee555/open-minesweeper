import { fetchVideoInfos, videoDisplayFields } from './videoInfoService';
import type { ParsedVideoInfo, VideoMetadata } from './videoInfoService';

import $axios from '@/http';
import { VideoAbstract } from '@/utils/videoabstract';

export interface VideoQueryFilter {
    field: string;
    eq?: string | number;
    in?: (string | number)[];
    gte?: string | number;
    gt?: string | number;
    lte?: string | number;
    lt?: string | number;
}

export interface VideoQuerySort {
    field: string;
    direction: 'asc' | 'desc';
}

export interface VideoUpdate extends Partial<VideoMetadata> {
    id: number;
}

export interface VideoUpdatesResponse {
    next_since: number;
    items: VideoUpdate[];
}

function toVideoAbstract(row: ParsedVideoInfo & VideoMetadata): VideoAbstract {
    return new VideoAbstract({ ...videoDisplayFields(row), ...row, bv: row.bv ?? NaN });
}

export async function fetchVideoList(url: string, params: Record<string, unknown> = {}, onBatch?: (rows: VideoAbstract[]) => void): Promise<VideoAbstract[]> {
    const { data } = await $axios.get<VideoMetadata[]>(url, { params });
    return (await fetchVideoInfos(data, (batch) => {
        if (onBatch !== undefined) onBatch(batch.map(toVideoAbstract));
    })).map(toVideoAbstract);
}

export async function fetchVideoQuery(filters: VideoQueryFilter[], sorts: VideoQuerySort[], signal?: AbortSignal, onBatch?: (rows: VideoAbstract[]) => void): Promise<VideoAbstract[]> {
    const { data } = await $axios.get<{ videos: VideoMetadata[] }>('/api/video/query', {
        params: { filters: JSON.stringify(filters), sorts: JSON.stringify(sorts) },
        signal,
    });
    return (await fetchVideoInfos(data.videos, (batch) => {
        if (onBatch !== undefined) onBatch(batch.map(toVideoAbstract));
    })).map(toVideoAbstract);
}

const LATEST_VIDEO_LIST_KEY = 'latest-video-list-v1';
const LATEST_VIDEO_LIST_VERSION = 1;
const LATEST_VIDEO_LIST_LIMIT = 1000;

interface SavedLatestVideoList {
    version: number;
    nextSince: number;
    items: VideoUpdate[];
}

function normalizeVideoUpdate(value: unknown): VideoUpdate | undefined {
    if (typeof value !== 'object' || value === null) return undefined;
    const row = value as Record<string, unknown>;
    if (!Number.isSafeInteger(row.id) || (row.id as number) < 1) return undefined;
    const result: VideoUpdate = { id: row.id as number };
    if (Number.isSafeInteger(row.player)) result.player = row.player as number;
    if (Number.isSafeInteger(row.player_id)) result.player_id = row.player_id as number;
    if (typeof row.upload_time === 'string') result.upload_time = row.upload_time;
    if (typeof row.state === 'string') result.state = row.state;
    if (typeof row.ongoing_tournament === 'boolean') result.ongoing_tournament = row.ongoing_tournament;
    return result;
}

function loadLatestVideoList(): SavedLatestVideoList | undefined {
    if (typeof localStorage === 'undefined') return undefined;
    try {
        const raw = localStorage.getItem(LATEST_VIDEO_LIST_KEY);
        if (raw === null) return undefined;
        const saved: unknown = JSON.parse(raw);
        if (typeof saved !== 'object' || saved === null) return undefined;
        const { version, nextSince, items } = saved as Record<string, unknown>;
        if (version !== LATEST_VIDEO_LIST_VERSION || !Number.isSafeInteger(nextSince) || (nextSince as number) < 0 || !Array.isArray(items)) return undefined;
        const normalized: VideoUpdate[] = [];
        for (const item of items.slice(-LATEST_VIDEO_LIST_LIMIT)) {
            const row = normalizeVideoUpdate(item);
            if (row !== undefined) normalized.push(row);
        }
        return { version: LATEST_VIDEO_LIST_VERSION, nextSince: nextSince as number, items: normalized };
    } catch {
        return undefined;
    }
}

function saveLatestVideoList(nextSince: number, items: VideoUpdate[]): void {
    if (typeof localStorage === 'undefined') return;
    try {
        const saved: SavedLatestVideoList = { version: LATEST_VIDEO_LIST_VERSION, nextSince, items };
        localStorage.setItem(LATEST_VIDEO_LIST_KEY, JSON.stringify(saved));
    } catch {
        // A full or disabled storage must not discard the in-memory list.
    }
}

export class LatestVideoList {
    private nextSince: number | undefined;
    private items = new Map<number, VideoAbstract | undefined>();
    private dynamic = new Map<number, VideoUpdate>();

    public constructor() {
        const saved = loadLatestVideoList();
        if (saved === undefined) return;
        this.nextSince = saved.nextSince;
        this.items = new Map(saved.items.map((row) => [row.id, undefined]));
        this.dynamic = new Map(saved.items.map((row) => [row.id, row]));
    }

    public async refresh(): Promise<VideoAbstract[]> {
        const { data } = await $axios.get<VideoUpdatesResponse>('/api/video/updates/latest', {
            params: { since: this.nextSince ?? 0 },
        });
        const byId = new Map(this.items);
        const dynamic = new Map(this.dynamic);
        // The endpoint returns newest first; apply changes oldest first so changed IDs move to the end.
        const changes = data.items.toReversed();
        for (const video of changes) {
            byId.delete(video.id);
            byId.set(video.id, undefined);
            dynamic.delete(video.id);
            if (video.ongoing_tournament === false) dynamic.set(video.id, video);
        }
        // Deletions occupy places in the latest 1000, even though they have no visible row.
        const ids = [...byId.keys()].slice(-LATEST_VIDEO_LIST_LIMIT);
        const retained = new Set(ids);
        const changed = changes.toReversed().filter((video) => retained.has(video.id));
        const staticById = new Map<number, ParsedVideoInfo>();
        if (changed.length > 0) {
            const rebuilt = await fetchVideoInfos(changed.map((video) => ({ ...video, ongoing_tournament: false })), undefined, { refresh: true, skipMissing: true });
            for (const video of rebuilt) staticById.set(video.id, video);
        }
        const missing: VideoUpdate[] = [];
        for (const id of ids) {
            const meta = dynamic.get(id);
            if (meta !== undefined && !staticById.has(id)) missing.push({ ...meta, ongoing_tournament: false });
        }
        if (missing.length > 0) {
            const cached = await fetchVideoInfos(missing, undefined, { skipMissing: true });
            for (const video of cached) staticById.set(video.id, video);
        }
        const items = new Map<number, VideoAbstract | undefined>();
        const persisted: VideoUpdate[] = [];
        for (const id of ids) {
            const meta = dynamic.get(id);
            const parsed = staticById.get(id);
            if (meta === undefined || parsed === undefined) {
                items.set(id, undefined);
                continue;
            }
            items.set(id, toVideoAbstract({ ...parsed, ...meta, ongoing_tournament: false }));
            persisted.push(meta);
        }
        // Commit the cursor together with the list only after details load successfully.
        this.items = items;
        this.dynamic = new Map(persisted.map((row) => [row.id, row]));
        this.nextSince = data.next_since;
        saveLatestVideoList(this.nextSince, persisted);
        return [...items.values()].toReversed().filter((video) => video !== undefined);
    }
}
