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

export class LatestVideoList {
    private nextSince: number | undefined;
    private items = new Map<number, VideoAbstract | undefined>();

    public async refresh(): Promise<VideoAbstract[]> {
        const { data } = this.nextSince === undefined
            ? await $axios.get<VideoUpdatesResponse>('/api/video/updates/latest')
            : await $axios.get<VideoUpdatesResponse>('/api/video/updates', { params: { since: this.nextSince } });
        const byId = new Map(this.items);
        // Keep oldest first internally; incremental responses include the cursor boundary again.
        const changes = this.nextSince === undefined ? data.items.toReversed() : data.items;
        for (const video of changes) {
            byId.delete(video.id);
            byId.set(video.id, undefined);
        }
        // Deletions occupy places in the latest 1000, even though they have no visible row.
        const ids = [...byId.keys()].slice(-1000);
        const retained = new Set(ids);
        const changed = changes.toReversed().filter((video) => retained.has(video.id));
        const metadataIds = new Set(changed.filter((video) => video.ongoing_tournament === false).map((video) => video.id));
        const rebuilt = await fetchVideoInfos(changed.map((video) => ({ ...video, ongoing_tournament: false })), undefined, { refresh: true, skipMissing: true });
        for (const video of rebuilt) {
            if (metadataIds.has(video.id)) byId.set(video.id, toVideoAbstract(video));
        }
        const items = new Map(ids.map((id) => [id, byId.get(id)]));
        // Commit the cursor together with the list only after details load successfully.
        this.items = items;
        this.nextSince = data.next_since;
        return [...items.values()].toReversed().filter((video) => video !== undefined);
    }
}
