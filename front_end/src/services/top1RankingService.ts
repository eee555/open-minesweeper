import { missingTopValue, topDisplayValue, topField, topLevels, topStats } from './topRankingService';
import type { TopRankingPlayer, TopRecords, TopStat } from './topRankingService';

import $axios from '@/http';

export const top1Groups = [...topLevels, 'sum'] as const;
export type Top1Level = typeof top1Groups[number];
export type Top1Field = `${Top1Level}${TopStat}`;
export const top1Columns = top1Groups.flatMap((level) => topStats.map((stat) => ({ level, stat, field: `${level}${stat}` as const })));
export const top1Fields = top1Columns.map((column) => column.field);

export function top1Value(records: TopRecords, nf: boolean, level: Top1Level, stat: TopStat): number {
    if (level === 'sum') return topLevels.reduce((total, part) => total + top1Value(records, nf, part, stat), 0);
    const value = records[topField(nf, level, stat)]?.videos[0]?.value ?? missingTopValue(stat);
    return topDisplayValue(value, level, stat);
}

export function formatTop1Value(records: TopRecords, nf: boolean, level: Top1Level, stat: TopStat): string {
    return top1Value(records, nf, level, stat).toFixed(3);
}

export function top1VideoId(records: TopRecords, nf: boolean, level: Top1Level, stat: TopStat): number | undefined {
    return level === 'sum' ? undefined : records[topField(nf, level, stat)]?.videos[0]?.video_id;
}

export async function fetchTop1Ranking(level: Top1Level, stat: TopStat, nf: boolean, start: number, end: number, signal?: AbortSignal): Promise<{ count: number; players: TopRankingPlayer[] }> {
    const { data } = await $axios.get<{ count: number; players: TopRankingPlayer[] }>('/api/speedranking/top/top1/rank', { params: { level, stat, nf, start, end }, signal });
    return data;
}

export async function rebuildTop1Record(playerId: number, level: Top1Level, stat: TopStat, nf: boolean): Promise<TopRankingPlayer> {
    const { data } = await $axios.post<TopRankingPlayer>('/api/speedranking/top/top1/admin/rebuild_record', { player_id: playerId, level, stat, nf });
    return data;
}
