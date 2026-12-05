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
    since_index: number;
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

const LATEST_VIDEO_SINCE_KEY = 'latest-video-since-v1';

function browserStorage(): Storage | undefined {
    try {
        return globalThis.localStorage;
    } catch {
        return undefined;
    }
}

function loadLatestVideoSince(): number | undefined {
    const storage = browserStorage();
    if (storage === undefined) return undefined;
    try {
        const raw = storage.getItem(LATEST_VIDEO_SINCE_KEY);
        if (raw === null) return undefined;
        const value: unknown = JSON.parse(raw);
        if (!Number.isSafeInteger(value) || (value as number) < 0) return undefined;
        return value as number;
    } catch {
        return undefined;
    }
}

function saveLatestVideoSince(since: number): void {
    const storage = browserStorage();
    if (storage === undefined) return;
    try {
        storage.setItem(LATEST_VIDEO_SINCE_KEY, JSON.stringify(since));
    } catch {
        // A full or disabled storage must not discard the in-memory cursor.
    }
}

export class LatestVideoList {
    private nextSince: number | undefined;

    public constructor() {
        this.nextSince = loadLatestVideoSince();
    }

    public async refresh(): Promise<VideoAbstract[]> {
        const { data } = await $axios.get<VideoUpdatesResponse>('/api/video/updates/latest', {
            params: { since: this.nextSince ?? 0 },
        });
        const sinceIndex = Math.max(0, Math.min(data.since_index, data.items.length));
        const changed = data.items.slice(0, sinceIndex);
        const unchanged = data.items.slice(sinceIndex);
        const staticById = new Map<number, ParsedVideoInfo>();
        if (changed.length > 0) {
            const rebuilt = await fetchVideoInfos(changed.map((video) => ({ ...video, ongoing_tournament: false })), undefined, { refresh: true, skipMissing: true });
            for (const video of rebuilt) staticById.set(video.id, video);
        }
        if (unchanged.length > 0) {
            const cached = await fetchVideoInfos(unchanged.map((video) => ({ ...video, ongoing_tournament: false })), undefined, { skipMissing: true });
            for (const video of cached) staticById.set(video.id, video);
        }
        const videos: VideoAbstract[] = [];
        for (const video of data.items) {
            if (video.ongoing_tournament !== false) continue;
            const parsed = staticById.get(video.id);
            if (parsed === undefined) continue;
            videos.push(toVideoAbstract({ ...parsed, ...video, ongoing_tournament: false }));
        }
        // Commit the cursor together with the list only after details load successfully.
        this.nextSince = data.next_since;
        saveLatestVideoSince(this.nextSince);
        return videos;
    }
}
