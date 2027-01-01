import type { InternalAxiosRequestConfig } from 'axios';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { fetchVideoInfos } from './videoInfoService';
import type { ParsedVideoInfo, VideoMetadata } from './videoInfoService';
import { fetchVideoReviewPage, reviewVideo } from './videoReviewService';

import $axios from '@/http';
import { MS_State } from '@/utils/ms_const';

vi.mock(import('./videoInfoService'), async (importOriginal) => ({
    ...await importOriginal(),
    fetchVideoInfos: vi.fn(),
}));

const previousAdapter = $axios.defaults.adapter;
const requests: InternalAxiosRequestConfig[] = [];

beforeEach(() => {
    requests.length = 0;
    $axios.defaults.adapter = (config) => {
        requests.push(config);
        return Promise.resolve({ config, status: 200, statusText: 'OK', headers: {}, data: { id: 12, state: 'd', freeze_reason: '' } });
    };
});

afterEach(() => {
    $axios.defaults.adapter = previousAdapter;
    vi.clearAllMocks();
});

describe('administrator video review requests', () => {
    it('sends JSON for all actions despite the global form content type', async () => {
        for (const action of ['approve', 'freeze'] as const) {
            await reviewVideo(action, 12, 'first line\nsecond line');
        }
        expect(requests.map((request) => request.url)).toEqual([
            '/api/video/admin/approve', '/api/video/admin/freeze',
        ]);
        expect(requests.map((request) => request.headers.get('Content-Type'))).toEqual(Array<string>(2).fill('application/json'));
        expect(requests.map((request) => JSON.parse(String(request.data)) as unknown)).toEqual([
            { id: 12 }, { id: 12, freeze_reason: 'first line\nsecond line' },
        ]);
    });

    it('keeps the backend total and order and restores computed statistics for the page', async () => {
        const metadata = [
            { id: 12, player: 42, state: 'a', ongoing_tournament: false, upload_time: '2026-01-01T00:00:00Z', freeze_reason: 'Saved reason\n<script>plain text</script>' },
            { id: 13, player: 43, state: 'a', ongoing_tournament: false, upload_time: '2026-02-01T00:00:00Z', freeze_reason: '' },
        ];
        $axios.defaults.adapter = (config) => {
            requests.push(config);
            return Promise.resolve({ config, status: 200, statusText: 'OK', headers: {}, data: { items: metadata, total: 1026 } });
        };
        vi.mocked(fetchVideoInfos).mockResolvedValue(metadata.map((row): ParsedVideoInfo & VideoMetadata => ({
            ...row,
            software: 'e',
            version: '',
            board: null,
            cpath: null,
            epath: null,
            ebspw: null,
            etpw: null,
            level: 'b',
            mode: '00',
            end_time: null,
            file_size: 100,
            timems: 1000,
            bv: 4,
            left: 3,
            right: 0,
            double: 1,
            left_ce: 3,
            right_ce: 0,
            double_ce: 1,
            path: 16,
            pluck: null,
            flag: 0,
            op: null,
            isl: null,
            cell0: null,
            cell1: null,
            cell2: null,
            cell3: null,
            cell4: null,
            cell5: null,
            cell6: null,
            cell7: null,
            cell8: null,
            identifier: 'fixture',
            tournament_identifier: [],
        })));
        const page = await fetchVideoReviewPage(MS_State.Plain, 1001, 25);
        expect(requests[0].params).toEqual({ state: 'a', start: 1001, count: 25 });
        expect(page.total).toBe(1026);
        expect(page.freezeReasons).toEqual({ 12: 'Saved reason\n<script>plain text</script>', 13: '' });
        expect(requests.map((request) => request.url)).toEqual(['/api/video/admin/review']);
        expect(page.videos.map((video) => [video.id, video.player_id, video.state, video.cl, video.ce, video.bvs])).toEqual([
            [12, 42, 'a', 4, 4, 4], [13, 43, 'a', 4, 4, 4],
        ]);
    });
});
