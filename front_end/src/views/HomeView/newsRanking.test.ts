import { describe, expect, it } from 'vitest';

import { derivedNewsRankingLink, effNewsRankingLink, newsRankingLink, topNewsRankingLink } from './newsRanking';

import type { DerivedNewsChange, EffNewsPayload, NewsEvent } from '@/services/newsService';

const metadata = { id: 'news', occurred_at: 0, player_id: 48 };

function pbEvent(rank: number | null): Extract<NewsEvent, { category: 'pb' }> {
    return { ...metadata, category: 'pb', payload: { field: 'std:e:236', old: { timems: 1000, video_id: 1, rank: 81 }, new: { timems: 900, video_id: 2, rank } } };
}

function efficiency(field: string, rank = 45): EffNewsPayload {
    return { field, old: null, new: { value: 1, video_id: null, rank, count: null, timems: null } };
}

describe('news ranking links', () => {
    it('uses the recorded new rank and preserves the PB bucket, LSF sort and strict NG mode', () => {
        const pb = pbEvent(63);
        expect(newsRankingLink(pb)).toEqual({ path: '/ranking/speed/pb', query: { level: 'e', bv: '236', nf: '0', page: 4, page_size: 20 } });
        expect(newsRankingLink({ ...pb, payload: { ...pb.payload, field: 'nf:e:236' } })).toEqual({ path: '/ranking/speed/pb', query: { level: 'e', bv: '236', nf: '1', page: 4, page_size: 20 } });
        expect(newsRankingLink({ ...metadata, category: 'lsf', payload: { video_id: 1, video_ids: [1], old: null, new: { lsf: 4000, rank: 41 } } })).toEqual({ path: '/ranking/speed/lsf', query: { sort: 'lsf', page: 3, page_size: 20 } });
        for (const rankingName of ['strict_ng', 'strict_ng_nf'] as const) {
            expect(newsRankingLink({ ...metadata, category: 'strict_ng', payload: { ranking_name: rankingName, field: 'et', old: null, new: { value: 1000, video_id: 1, rank: 20 } } })).toEqual({ path: '/ranking/speed/strict_ng', query: { sort: 'et', nf: rankingName === 'strict_ng_nf' ? '1' : '0', page: 1, page_size: 20 } });
        }
    });

    it('maps every efficiency ranking and formula, using start only for Path', () => {
        for (const [field, path, position] of [
            ['thrp:e', 'thrp', 'page'], ['thrp:e_nf', 'thrp', 'page'], ['thrp_rkc:i', 'thrp-rkc', 'page'], ['nf_ioe:e', 'nf-ioe', 'page'],
            ['tpe:e3', 'tpe', 'page'], ['tpe:sum2', 'tpe', 'page'], ['path:e_cpath', 'path', 'start'], ['path:sum_epath', 'path', 'start'],
        ]) {
            const payload = efficiency(field);
            const expected = { path: `/ranking/efficiency/${path}`, query: { sort: field.split(':')[1], [position]: position === 'start' ? 41 : 3, page_size: 20 } };
            expect(effNewsRankingLink(payload)).toEqual(expected);
            expect(newsRankingLink({ ...metadata, category: 'eff', payload })).toEqual(expected);
        }
        expect(effNewsRankingLink(efficiency('unknown:e'))).toBeUndefined();
        expect(effNewsRankingLink(efficiency('thrp_rkc:e_nf'))).toBeUndefined();
    });

    it('opens the matching collection, segment or overview column for PB attachments', () => {
        const cases: { ranking: DerivedNewsChange['ranking']; field: string; path: string; sort: string; view?: string }[] = [
            { ranking: 'collection', field: 'nf:sum:count', path: 'collection', sort: 'collection:sum:count' },
            { ranking: 'skill', field: 'nf:e:s11', path: 'skill_tt', sort: 'skill:e:s11', view: 'skill_e' },
            { ranking: 'skill', field: 'nf:e:total', path: 'skill_tt', sort: 'skill:e:total', view: 'overview' },
            { ranking: 'typical_time', field: 'nf:i:s2', path: 'skill_tt', sort: 'typical_time:i:s2', view: 'tt_i' },
            { ranking: 'typical_time', field: 'nf:sum:total', path: 'skill_tt', sort: 'typical_time:sum:total', view: 'overview' },
        ];
        for (const { ranking, field, path, sort, view } of cases) {
            const change: DerivedNewsChange = { ranking, field, old: { value: 1, rank: 70 }, new: { value: 2, rank: 50 } };
            expect(derivedNewsRankingLink(change)).toEqual({ path: `/ranking/speed/${path}`, query: { sort, nf: '1', ...view !== undefined ? { view } : {}, page: 3, page_size: 20 } });
        }
    });

    it('distinguishes Top5 pages and Top1 start offsets without falling back to an old rank', () => {
        expect(topNewsRankingLink({ kind: 'top5', field: 'nf:et', old: null, new: { value: 90000, rank: 21 } })).toEqual({ path: '/ranking/speed/top', query: { sort: 'et', nf: '1', detail: 'et', page: 2, page_size: 20 } });
        expect(topNewsRankingLink({ kind: 'top1', field: 'std:bs', old: null, new: { value: 1, rank: 25 } })).toEqual({ path: '/ranking/speed/top1', query: { sort: 'bs', nf: '0', start: 21, page_size: 20 } });
        expect(topNewsRankingLink({ kind: 'top1', field: 'nf:eb', old: { value: 1, rank: 50 }, new: null })).toEqual({ path: '/ranking/speed/top1', query: { sort: 'eb', nf: '1', start: 1, page_size: 20 } });
    });

    it('keeps inclusive page boundaries and opens the first page when no new rank is available', () => {
        for (const [rank, page] of [[1, 1], [20, 1], [21, 2], [40, 2], [41, 3], [null, 1]]) {
            expect(newsRankingLink(pbEvent(rank))).toEqual({ path: '/ranking/speed/pb', query: { level: 'e', bv: '236', nf: '0', page, page_size: 20 } });
        }
    });
});
