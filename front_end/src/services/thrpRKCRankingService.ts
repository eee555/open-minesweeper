import $axios from '@/http';
import type { ThrpNormalRecord, ThrpNormalStat } from '@/services/thrpRankingService';

export type ThrpRKCPlayerRecord = ThrpNormalRecord & { ranks: Record<ThrpNormalStat, number | null> };

export async function fetchThrpRKCRanking(stat: ThrpNormalStat, start: number, end: number, signal?: AbortSignal): Promise<{ count: number; players: ThrpNormalRecord[] }> {
    const { data } = await $axios.get<{ count: number; players: ThrpNormalRecord[] }>('/api/effranking/thrp_rkc/rank', { params: { stat, start, end }, signal });
    return data;
}

export async function fetchThrpRKCRecord(playerId: number): Promise<ThrpRKCPlayerRecord> {
    const { data } = await $axios.get<ThrpRKCPlayerRecord>(`/api/effranking/thrp_rkc/player/${playerId}`);
    return data;
}

export async function rebuildThrpRKCRecord(playerId: number, stat: ThrpNormalStat): Promise<ThrpNormalRecord> {
    const { data } = await $axios.post<ThrpNormalRecord>('/api/effranking/thrp_rkc/admin/rebuild_record', { player_id: playerId, stat });
    return data;
}
