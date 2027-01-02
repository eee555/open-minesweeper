import type { LocationQueryRaw, RouteLocationRaw } from 'vue-router';

import type { DerivedNewsChange, EffNewsPayload, NewsEvent, TopNewsChange } from '@/services/newsService';
import { nfIOEStats } from '@/services/nfIOERankingService';
import { pathStats } from '@/services/pathRankingService';
import { derivedSort } from '@/services/pbDerivedService';
import { thrpNormalStats, thrpStats } from '@/services/thrpRankingService';
import { tpeStats } from '@/services/tpeRankingService';

const pageSize = 20;
const efficiencyRankings: Record<string, { path: string; stats: readonly string[] }> = {
    thrp: { path: 'thrp', stats: thrpStats },
    thrp_rkc: { path: 'thrp-rkc', stats: thrpNormalStats },
    nf_ioe: { path: 'nf-ioe', stats: nfIOEStats },
    tpe: { path: 'tpe', stats: tpeStats },
    path: { path: 'path', stats: pathStats },
};

function rankedLink(path: string, query: LocationQueryRaw, rank: number | null, position: 'page' | 'start' = 'page'): RouteLocationRaw {
    const page = rank !== null && Number.isSafeInteger(rank) && rank > 0 ? Math.ceil(rank / pageSize) : 1;
    return { path, query: { ...query, [position]: position === 'start' ? (page - 1) * pageSize + 1 : page, page_size: pageSize } };
}

export function effNewsRankingLink(payload: EffNewsPayload): RouteLocationRaw | undefined {
    const [name, stat] = payload.field.split(':');
    const ranking = efficiencyRankings[name];
    if (!ranking?.stats.includes(stat)) return undefined;
    return rankedLink(`/ranking/efficiency/${ranking.path}`, { sort: stat }, payload.new.rank, name === 'path' ? 'start' : 'page');
}

export function newsRankingLink(event: NewsEvent): RouteLocationRaw | undefined {
    switch (event.category) {
        case 'pb': {
            const [mode, level, bv] = event.payload.field.split(':');
            return rankedLink('/ranking/speed/pb', { level, bv, nf: mode === 'nf' ? '1' : '0' }, event.payload.new.rank);
        }
        case 'lsf':
            return rankedLink('/ranking/speed/lsf', { sort: 'lsf' }, event.payload.new.rank);
        case 'strict_ng':
            return rankedLink('/ranking/speed/strict_ng', { sort: event.payload.field, nf: event.payload.ranking_name === 'strict_ng_nf' ? '1' : '0' }, event.payload.new.rank);
        case 'eff':
            return effNewsRankingLink(event.payload);
    }
}

export function derivedNewsRankingLink(change: DerivedNewsChange): RouteLocationRaw {
    const [mode, level, part] = change.field.split(':');
    const query: LocationQueryRaw = { sort: derivedSort(change.ranking, `${level}:${part}`), nf: mode === 'nf' ? '1' : '0' };
    if (change.ranking === 'collection') return rankedLink('/ranking/speed/collection', query, change.new.rank);
    query.view = part === 'total' ? 'overview' : `${change.ranking === 'skill' ? 'skill' : 'tt'}_${level}`;
    return rankedLink('/ranking/speed/skill_tt', query, change.new.rank);
}

export function topNewsRankingLink(change: TopNewsChange): RouteLocationRaw {
    const [mode, sort] = change.field.split(':');
    const query: LocationQueryRaw = { sort, nf: mode === 'nf' ? '1' : '0' };
    if (change.kind === 'top5') {
        return rankedLink('/ranking/speed/top', { ...query, detail: sort }, change.new?.rank ?? null);
    }
    return rankedLink('/ranking/speed/top1', query, change.new?.rank ?? null, 'start');
}
