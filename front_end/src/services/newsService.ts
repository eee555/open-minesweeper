import $axios from '@/http';
import type { DerivedRankingName } from '@/services/pbDerivedService';
import type { TopField } from '@/services/topRankingService';
import { ms_to_s } from '@/utils';

export interface NewsRankRecord {
    timems: number;
    video_id: number;
    rank: number | null;
}

export interface NewsValue {
    lsf: number;
    rank: number | null;
}

export interface PBNewsPayload {
    field: string;
    old: NewsRankRecord | null;
    new: NewsRankRecord;
}

export interface NewsMetricValue {
    value: number;
    rank: number | null;
}

export interface DerivedNewsChange {
    ranking: DerivedRankingName;
    field: string;
    old: NewsMetricValue | null;
    new: NewsMetricValue;
}

export interface PBSectionPayload extends PBNewsPayload {
    derived: DerivedNewsChange[];
}

export interface LSFNewsPayload {
    video_id: number | null;
    video_ids: number[];
    old: NewsValue | null;
    new: NewsValue;
}

export interface TopNewsValue extends NewsMetricValue {
    video_id?: number;
}

export interface TopNewsChange {
    kind: 'top5' | 'top1';
    field: TopField;
    old: TopNewsValue | null;
    new: TopNewsValue | null;
}

export interface LSFSectionPayload extends LSFNewsPayload {
    changes: TopNewsChange[];
}

export interface EffNewsRecord {
    value: number;
    video_id: number | null;
    rank: number | null;
    count: number | null;
    timems: number | null;
}

export interface EffNewsPayload {
    field: string;
    old: EffNewsRecord | null;
    new: EffNewsRecord;
}

export interface EffSectionPayload extends EffNewsPayload {
    sum: EffNewsPayload;
}

export interface StrictNgNewsPayload {
    ranking_name: 'strict_ng' | 'strict_ng_nf';
    field: 'bt' | 'bb' | 'it' | 'ib' | 'et' | 'eb';
    old: NewsMetricValue & { video_id: number } | null;
    new: NewsMetricValue & { video_id: number };
}

interface NewsEventBase {
    id: string;
    occurred_at: number;
    player_id: number;
}

type PBNewsEvent = NewsEventBase & { category: 'pb'; payload: PBNewsPayload | PBSectionPayload };
type LSFNewsEvent = NewsEventBase & { category: 'lsf'; payload: LSFNewsPayload | LSFSectionPayload };
type EffNewsEvent = NewsEventBase & { category: 'eff'; payload: EffNewsPayload | EffSectionPayload };
type StrictNgNewsEvent = NewsEventBase & { category: 'strict_ng'; payload: StrictNgNewsPayload };
export type NewsEvent = PBNewsEvent | LSFNewsEvent | EffNewsEvent | StrictNgNewsEvent;

export type NewsCategory = 'all' | 'pb' | 'lsf' | 'eff';

export function formatEffValue(record: EffNewsRecord, field: string): string {
    const [ranking, stat] = field.split(':');
    const formatted = (ranking === 'path' ? record.value / 16 : record.value).toFixed(3);
    if (ranking === 'thrp' && stat === 'e_nf' && (record.count ?? 0) > 1) return `1 x ${record.count}`;
    if (ranking === 'nf_ioe' && record.timems !== null && record.value === 1) {
        return `${formatted} (${ms_to_s(record.timems)})`;
    }
    return formatted;
}

export async function fetchNews(category: NewsCategory = 'all', limit = 50): Promise<NewsEvent[]> {
    const { data } = await $axios.get<NewsEvent[]>('/api/news/events', { params: { category, limit } });
    return data;
}
