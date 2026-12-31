import type { GeneralIdentity } from '@/utils/generalTournament';

export interface GeneralResultDraft {
    data: GeneralIdentity & { rank: number; rank_score: number; row_data: Record<string, unknown> };
    saved: boolean;
}
