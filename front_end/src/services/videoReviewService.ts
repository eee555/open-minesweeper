import { fetchVideoInfos, videoDisplayFields } from './videoInfoService';
import type { VideoMetadata } from './videoInfoService';

import $axios from '@/http';
import type { MS_State } from '@/utils/ms_const';
import { VideoAbstract } from '@/utils/videoabstract';

export type VideoReviewState = typeof MS_State.Plain | typeof MS_State.Frozen;

interface VideoReviewPage {
    items: (VideoMetadata & { freeze_reason: string })[];
    total: number;
}

export interface VideoReviewResult {
    id: number;
    state: string;
    freeze_reason: string;
}

export async function fetchVideoReviewPage(state: VideoReviewState, start: number, count: number): Promise<{ videos: VideoAbstract[]; total: number; freezeReasons: Record<number, string> }> {
    const { data } = await $axios.get<VideoReviewPage>('/api/video/admin/review', { params: { state, start, count } });
    const rows = await fetchVideoInfos(data.items, undefined, { skipMissing: true });
    return {
        total: data.total,
        videos: rows.map((row) => new VideoAbstract({ ...videoDisplayFields(row), ...row, bv: row.bv ?? NaN })),
        freezeReasons: Object.fromEntries(data.items.map((row) => [row.id, row.freeze_reason])),
    };
}

export async function reviewVideo(action: 'approve' | 'freeze', id: number, freezeReason?: string): Promise<VideoReviewResult> {
    const { data } = await $axios.post<VideoReviewResult>(`/api/video/admin/${action}`, {
        id,
        ...action === 'freeze' ? { freeze_reason: freezeReason } : {},
    }, { headers: { 'Content-Type': 'application/json' } });
    return data;
}
