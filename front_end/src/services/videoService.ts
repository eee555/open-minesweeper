import { fetchVideoInfos, videoDisplayFields } from './videoInfoService';
import type { ParsedVideoInfo, VideoInfoProgress, VideoMetadata } from './videoInfoService';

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

export interface VideoListCallbacks {
    onBatch?: (videos: VideoAbstract[]) => void;
    onProgress?: (progress: VideoInfoProgress) => void;
}

function toVideoAbstract(row: ParsedVideoInfo & VideoMetadata): VideoAbstract {
    return new VideoAbstract({ ...videoDisplayFields(row), ...row, bv: row.bv ?? NaN });
}

function videoListBatchSize(loaded: number): number {
    return Math.max(100, Math.ceil(loaded / 5));
}

export async function fetchVideoList(url: string, params: Record<string, unknown> = {}, callbacks: VideoListCallbacks = {}): Promise<VideoAbstract[]> {
    const { data } = await $axios.get<VideoMetadata[]>(url, { params });
    // The profile table defaults to newest upload first; prepare those visible rows before the rest.
    const newest = data.toSorted((a, b) => Date.parse(b.upload_time ?? '1970-01-01') - Date.parse(a.upload_time ?? '1970-01-01'));
    return (await fetchVideoInfos(newest, (batch) => {
        callbacks.onBatch?.(batch.map(toVideoAbstract));
    }, { getBatchSize: videoListBatchSize, onProgress: callbacks.onProgress })).map(toVideoAbstract);
}

export async function fetchVideoQuery(filters: VideoQueryFilter[], sorts: VideoQuerySort[], signal?: AbortSignal, onBatch?: (rows: VideoAbstract[]) => void): Promise<VideoAbstract[]> {
    const { data } = await $axios.get<{ videos: VideoMetadata[] }>('/api/video/query', {
        params: { filters: JSON.stringify(filters), sorts: JSON.stringify(sorts) },
        signal,
    });
    return (await fetchVideoInfos(data.videos, (batch) => {
        if (onBatch !== undefined) onBatch(batch.map(toVideoAbstract));
    }, { getBatchSize: videoListBatchSize })).map(toVideoAbstract);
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

    public async refresh(callbacks: VideoListCallbacks = {}): Promise<VideoAbstract[]> {
        const { data } = await $axios.get<VideoUpdatesResponse>('/api/video/updates/latest', {
            params: { since: this.nextSince ?? 0 },
        });
        const sinceIndex = Math.max(0, Math.min(data.since_index, data.items.length));
        const changed = data.items.slice(0, sinceIndex);
        const unchanged = data.items.slice(sinceIndex);
        const byId = new Map<number, VideoAbstract>();
        const getBatchSize = (): number => videoListBatchSize(byId.size);
        const snapshot = (): VideoAbstract[] => data.items.flatMap((video) => {
            const parsed = byId.get(video.id);
            if (video.ongoing_tournament !== false || parsed === undefined) return [];
            return [parsed];
        });
        const merge = (batch: (ParsedVideoInfo & VideoMetadata)[]): void => {
            for (const video of batch) byId.set(video.id, toVideoAbstract(video));
            callbacks.onBatch?.(snapshot());
        };
        callbacks.onProgress?.({ completed: 0, total: data.items.length });
        if (changed.length > 0) {
            const rebuilt = await fetchVideoInfos(changed.map((video) => ({ ...video, ongoing_tournament: false })), merge, {
                refresh: true,
                skipMissing: true,
                getBatchSize,
                onProgress: (progress) => callbacks.onProgress?.({ ...progress, total: data.items.length }),
            });
            for (const video of rebuilt) byId.set(video.id, toVideoAbstract(video));
        }
        if (unchanged.length > 0) {
            const cached = await fetchVideoInfos(unchanged.map((video) => ({ ...video, ongoing_tournament: false })), merge, {
                skipMissing: true,
                getBatchSize,
                onProgress: (progress) => callbacks.onProgress?.({ completed: changed.length + progress.completed, total: data.items.length }),
            });
            for (const video of cached) byId.set(video.id, toVideoAbstract(video));
        }
        const videos = snapshot();
        // Commit the cursor together with the list only after details load successfully.
        this.nextSince = data.next_since;
        saveLatestVideoSince(this.nextSince);
        return videos;
    }
}
