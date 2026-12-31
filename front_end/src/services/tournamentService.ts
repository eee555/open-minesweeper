import $axios from '@/http';
import { sleep } from '@/utils';
import type { DjangoTaskResultStatus } from '@/utils/common/structInterface';
import { toDate } from '@/utils/datetime';
import { GeneralParticipant } from '@/utils/generalParticipant';
import type { GeneralColumn, GeneralConfig, GeneralResult, GeneralResultInput } from '@/utils/generalTournament';
import { GSCParticipant } from '@/utils/gsc';
import { MiniGSCParticipant } from '@/utils/minigsc';
import type { TournamentState, TournamentSubclass } from '@/utils/ms_const';
import { TournamentParticipant } from '@/utils/tournaments';
import type { TournamentInfo } from '@/utils/tournaments';
import type { VideoAbstractData } from '@/utils/videoabstract';
import { WeeklyParticipant } from '@/utils/weekly';
import type { WeeklyTournamentFormat } from '@/utils/weekly';
import { WeeklyEffParticipant } from '@/utils/weeklyEff';

export interface GSCParticipantResponse {
    id: number;
    user_id: number;
    rank: number | null;
    rank_score: number;
    manual_scores: boolean;
    arbiter_identifier: string | null;
    has_videos: boolean;
    bt1st: number;
    bt20th: number;
    bt20sum: number;
    it1st: number;
    it12th: number;
    it12sum: number;
    et1st: number;
    et5th: number;
    et5sum: number;
}

export interface MiniGSCResultResponse {
    id: number;
    user_id: number;
    rank: number | null;
    rank_score: number;
    manual_scores: boolean;
    arbiter_identifier: string | null;
    has_videos: boolean;
    bt_videos: [number, number][];
    it_videos: [number, number][];
    et_videos: [number, number][];
}

export interface MiniGSCPublicizeResponse {
    user_id: number;
    publicize_result: boolean;
}

export interface WeeklyScoreResponse {
    id: number;
    user_id: number;
    start_time: string;
    end_time: string | null;
    rank: number | null;
    rank_score: number;
    classic_et: [number, number][];
    classic_it: [number, number][];
    classic_score: number;
}

interface WeeklyEffScoreResponse extends Pick<WeeklyScoreResponse, 'id' | 'user_id' | 'start_time' | 'end_time' | 'rank' | 'rank_score'> {
    et: [number, number][];
    it: [number, number][];
    score: number;
}

export interface TournamentParticipantResponse {
    id: number;
    token: string;
    start_time: string;
    end_time: string | null;
    user_id: number;
    tournament_id: number;
    has_videos: boolean;
    arbiter_identifier__identifier?: string | null;
    display_name?: string;
}

interface ParticipantVideosParams {
    userId: number;
    tournamentId: number;
}

export type TournamentListCategory = 'normal' | 'awarded' | 'other' | 'all';
export interface TournamentListFilters {
    subclass?: TournamentSubclass[];
    state?: TournamentState[];
}
export const TournamentUserRankFields = [
    'score_current', 'score_total', 'general_total',
    'gsc_total', 'gsc_best',
    'minigsc_total', 'minigsc_best',
    'weekly_total', 'weekly_classic_total', 'weekly_classic_best',
    'weekly_nf_total', 'weekly_nf_best', 'weekly_qwc_total', 'weekly_qwc_best', 'weekly_qwc_nf_total', 'weekly_qwc_nf_best',
    'weekly_eff_total', 'weekly_eff_best',
] as const;
export type TournamentUserRankField = typeof TournamentUserRankFields[number];

export interface TournamentUserRankingRow {
    user_id: number;
    score_current: number;
    last_updated: string;
    score_total: number;
    general_total: number;
    gsc_total: number;
    gsc_best: number;
    minigsc_total: number;
    minigsc_best: number;
    weekly_total: number;
    weekly_classic_total: number;
    weekly_classic_best: number;
    weekly_nf_total: number;
    weekly_nf_best: number;
    weekly_qwc_total: number;
    weekly_qwc_best: number;
    weekly_qwc_nf_total: number;
    weekly_qwc_nf_best: number;
    weekly_eff_total: number;
    weekly_eff_best: number | null;
    weekly_eff_best_year: number | null;
    weekly_eff_best_week: number | null;
}

export interface TournamentUserRankingResponse {
    total: number;
    data: TournamentUserRankingRow[];
}

interface TournamentUserRankingParams {
    sortBy: TournamentUserRankField;
    start: number;
    end: number;
}

export async function fetchTournamentList(category: TournamentListCategory = 'all', filters: TournamentListFilters = {}): Promise<TournamentInfo[]> {
    const { data } = await $axios.get<TournamentInfo[]>('/api/tournament/get_list', {
        params: { category, ...filters },
        paramsSerializer: { indexes: null },
    });
    return data;
}

export async function fetchTournament(tournamentId: number | string): Promise<TournamentInfo> {
    const { data } = await $axios.get<TournamentInfo>('/api/tournament/get', {
        params: { tournament_id: tournamentId },
    });
    return data;
}

export async function fetchParticipantList(tournamentId: number): Promise<TournamentParticipant[]> {
    const { data } = await $axios.get<TournamentParticipantResponse[]>('/api/tournament/participants', {
        params: { tournament_id: tournamentId },
    });
    return data.map(tournamentParticipantFromResponse);
}

export async function resetParticipant(participantId: number): Promise<void> {
    await $axios.post(`/api/tournament/participant/${participantId}/reset`);
}

export interface TournamentTask {
    id: string;
    status: DjangoTaskResultStatus;
    traceback: string;
}

export async function disqualifyParticipant(participantId: number): Promise<TournamentTask> {
    const { data } = await $axios.post<TournamentTask>(`/api/tournament/participant/${participantId}/disqualify`);
    return data;
}

export async function fetchDisqualificationTask(taskId: string): Promise<TournamentTask> {
    const { data } = await $axios.get<TournamentTask>(`/api/tournament/disqualification-task/${taskId}`);
    return data;
}

export async function createWeeklyParticipant(tournamentId: number, tournamentFormat: WeeklyTournamentFormat): Promise<WeeklyParticipant> {
    const { data } = await $axios.post<TournamentParticipantResponse>('/api/tournament/weekly/participant', {
        id: tournamentId,
    });
    return new WeeklyParticipant(Object.assign({}, tournamentParticipantFromResponse(data), { tournament_format: tournamentFormat }));
}

export async function createWeeklyEffParticipant(tournamentId: number): Promise<WeeklyEffParticipant> {
    const { data } = await $axios.post<TournamentParticipantResponse>('/api/tournament/weekly-eff/participant', { id: tournamentId });
    return new WeeklyEffParticipant(tournamentParticipantFromResponse(data));
}

export async function fetchWeeklyEffResults(tournamentId: number): Promise<WeeklyEffParticipant[]> {
    const { data } = await $axios.get<WeeklyEffScoreResponse[]>('/api/tournament/weekly-eff/results', { params: { tournament_id: tournamentId } });
    return data.map((row) => new WeeklyEffParticipant({
        id: row.id,
        user_id: row.user_id,
        tournament_id: tournamentId,
        start_time: toDate(row.start_time),
        end_time: toDate(row.end_time),
        rank: row.rank ?? undefined,
        rank_score: row.rank_score,
        et: row.et,
        it: row.it,
        score: row.score,
    }));
}

export async function fetchTournamentUserRanking(params: TournamentUserRankingParams): Promise<TournamentUserRankingResponse> {
    const { data } = await $axios.get<TournamentUserRankingResponse>('/api/tournament/user-ranking', {
        params: {
            sort_by: params.sortBy,
            start: params.start,
            end: params.end,
        },
    });
    return data;
}

export async function fetchGSCResults(tournamentId: number): Promise<GSCParticipant[]> {
    const { data } = await $axios.get<GSCParticipantResponse[]>('/api/tournament/gsc/results', {
        params: { tournament_id: tournamentId },
    });
    return data.map((participant) => gscParticipantFromResponse(participant, tournamentId));
}

export async function fetchMiniGSCResults(tournamentId: number): Promise<MiniGSCParticipant[]> {
    const { data } = await $axios.get<MiniGSCResultResponse[]>('/api/tournament/minigsc/results', {
        params: { tournament_id: tournamentId },
    });
    return data.map((row) => miniGSCParticipantFromResponse(row, tournamentId));
}

export async function fetchMiniGSCPublicize(tournamentId: number): Promise<MiniGSCPublicizeResponse[]> {
    const { data } = await $axios.get<MiniGSCPublicizeResponse[]>('/api/tournament/minigsc/publicize', {
        params: { tournament_id: tournamentId },
    });
    return data;
}

export async function setMiniGSCPublicize(tournamentId: number, publicizeResult: boolean): Promise<void> {
    await $axios.post('/api/tournament/minigsc/participant/publicize', {
        tournament_id: tournamentId,
        publicize_result: publicizeResult,
    });
}

export async function fetchWeeklyResults(tournamentId: number, tournamentFormat: WeeklyTournamentFormat): Promise<WeeklyParticipant[]> {
    const { data } = await $axios.get<WeeklyScoreResponse[]>('/api/tournament/weekly/results', {
        params: { tournament_id: tournamentId },
    });
    return data.map((participant) => weeklyParticipantFromResponse(participant, tournamentId, tournamentFormat));
}

export async function fetchParticipantVideos(params: ParticipantVideosParams): Promise<VideoAbstractData[]> {
    const { data } = await $axios.get<VideoAbstractData[]>('/api/tournament/get_videos/participant', {
        params: {
            user_id: params.userId,
            tournament_id: params.tournamentId,
        },
    });
    return data;
}

export type TournamentVideoData = Omit<VideoAbstractData, 'board'> & { id: number; board: string | null; video__identifier: string };

interface TournamentVideoPage { videos: TournamentVideoData[]; next_cursor: number | null; total: number }
export async function fetchTournamentVideos(tournamentId: number, options: { signal?: AbortSignal; onProgress?: (percent: number) => void } = {}): Promise<TournamentVideoData[]> {
    const videos: TournamentVideoData[] = [];
    let cursor: number | null = 0;
    let started = 0;
    while (cursor !== null) {
        if (started) await sleep(Math.max(0, 1000 - (Date.now() - started)));
        options.signal?.throwIfAborted();
        started = Date.now();
        const { data }: { data: TournamentVideoPage } = await $axios.get<TournamentVideoPage>('/api/tournament/get_videos/tournament', {
            params: { tournament_id: tournamentId, after_id: cursor, limit: 100 }, signal: options.signal,
        });
        options.signal?.throwIfAborted();
        videos.push(...data.videos);
        options.onProgress?.(data.total === 0 ? 100 : Math.min(100, Math.floor(videos.length / data.total * 100)));
        if (data.next_cursor !== null && data.next_cursor <= cursor) throw new Error('tournament.invalid_cursor');
        cursor = data.next_cursor;
    }
    return videos;
}

function tournamentParticipantFromResponse(data: TournamentParticipantResponse): TournamentParticipant {
    return new TournamentParticipant({
        id: data.id,
        token: data.token,
        arbiter_identifier__identifier: data.arbiter_identifier__identifier ?? undefined,
        tournament_id: data.tournament_id,
        user_id: data.user_id,
        display_name: data.display_name ?? '',
        start_time: toDate(data.start_time),
        end_time: toDate(data.end_time),
        has_videos: data.has_videos,
    });
}

export async function createGeneralTournament(config: GeneralConfig): Promise<TournamentInfo> {
    return (await $axios.post<TournamentInfo>('/api/tournament/general/new', config, generalJson)).data;
}
export async function setGeneralTournament(id: number, config: GeneralConfig): Promise<TournamentInfo> {
    return (await $axios.post<TournamentInfo>('/api/tournament/general/set', { ...config, tournament_id: id }, generalJson)).data;
}
export async function setGeneralTournamentColumns(id: number, columns: GeneralColumn[]): Promise<TournamentInfo> {
    return (await $axios.post<TournamentInfo>('/api/tournament/general/columns', { tournament_id: id, row_type: columns }, generalJson)).data;
}
export async function createGeneralParticipant(id: number): Promise<TournamentParticipant> {
    return tournamentParticipantFromResponse((await $axios.post<TournamentParticipantResponse>('/api/tournament/general/participant', { tournament_id: id }, generalJson)).data);
}
export async function registerGeneralIdentifier(id: number, identifier: string): Promise<TournamentParticipant> {
    return tournamentParticipantFromResponse((await $axios.post<TournamentParticipantResponse>('/api/tournament/general/participant/identifier', { tournament_id: id, identifier }, generalJson)).data);
}
export async function createGeneralManualParticipant(id: number, values: { user_id: number | null; display_name?: string; start_time: string; end_time: string; token: string }): Promise<TournamentParticipant> {
    return tournamentParticipantFromResponse((await $axios.post<TournamentParticipantResponse>('/api/tournament/general/participant/supplement', { ...values, tournament_id: id }, generalJson)).data);
}
export async function deleteGeneralParticipant(participantId: number): Promise<void> {
    await $axios.delete(`/api/tournament/general/participant/${participantId}`);
}
export async function fetchGeneralResults(tournamentId: number): Promise<GeneralParticipant[]> {
    const { data } = await $axios.get<GeneralResult[]>('/api/tournament/general/results', { params: { tournament_id: tournamentId } });
    return data.map((row) => new GeneralParticipant({ ...row, rank: row.rank ?? undefined, tournament_id: tournamentId }));
}
export async function saveGeneralResult(tournamentId: number, result: GeneralResultInput): Promise<GeneralResult> {
    return (await $axios.post<GeneralResult>('/api/tournament/general/results', { ...result, tournament_id: tournamentId }, generalJson)).data;
}
export async function awardGeneralTournament(tournamentId: number): Promise<TournamentTask> {
    return (await $axios.post<TournamentTask>('/api/tournament/general/award', { tournament_id: tournamentId }, generalJson)).data;
}
export async function fetchGeneralTask(tournamentId: number): Promise<TournamentTask | null> {
    return (await $axios.get<TournamentTask | null>('/api/tournament/general/task', { params: { tournament_id: tournamentId } })).data;
}

const generalJson = { headers: { 'Content-Type': 'application/json' } };

export function gscParticipantFromResponse(data: GSCParticipantResponse, tournamentId: number): GSCParticipant {
    return new GSCParticipant({
        id: data.id,
        user_id: data.user_id,
        tournament_id: tournamentId,
        rank: data.rank ?? undefined,
        rank_score: data.rank_score,
        has_videos: data.has_videos,
        manual_scores: data.manual_scores,
        arbiter_identifier__identifier: data.arbiter_identifier ?? undefined,
        bt1st: data.bt1st,
        bt20th: data.bt20th,
        bt20sum: data.bt20sum,
        it1st: data.it1st,
        it12th: data.it12th,
        it12sum: data.it12sum,
        et1st: data.et1st,
        et5th: data.et5th,
        et5sum: data.et5sum,
    });
}

export function miniGSCParticipantFromResponse(data: MiniGSCResultResponse, tournamentId: number): MiniGSCParticipant {
    return new MiniGSCParticipant({
        id: data.id,
        user_id: data.user_id,
        tournament_id: tournamentId,
        rank: data.rank ?? undefined,
        rank_score: data.rank_score,
        has_videos: data.has_videos,
        manual_scores: data.manual_scores,
        arbiter_identifier__identifier: data.arbiter_identifier ?? undefined,
        bt_videos: data.bt_videos,
        it_videos: data.it_videos,
        et_videos: data.et_videos,
    });
}

function weeklyParticipantFromResponse(data: WeeklyScoreResponse, tournamentId: number, tournamentFormat: WeeklyTournamentFormat): WeeklyParticipant {
    return new WeeklyParticipant({
        tournament_format: tournamentFormat,
        id: data.id,
        user_id: data.user_id,
        tournament_id: tournamentId,
        start_time: toDate(data.start_time),
        end_time: toDate(data.end_time),
        rank: data.rank ?? undefined,
        rank_score: data.rank_score,
        classic_et: data.classic_et,
        classic_it: data.classic_it,
        classic_score: data.classic_score,
    });
}
