import { AxiosHeaders } from 'axios';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { createGeneralTournament, createWeeklyParticipant, fetchParticipantList, fetchTournamentList, fetchTournamentVideos, saveGeneralResult, setGeneralTournament, setGeneralTournamentColumns } from './tournamentService';
import type { TournamentParticipantResponse } from './tournamentService';

import $axios from '@/http';
import type { GeneralColumn, GeneralConfig } from '@/utils/generalTournament';
import { MS_Mode, MS_State, TournamentState, TournamentSubclass } from '@/utils/ms_const';
import { TournamentParticipant } from '@/utils/tournaments';
import { VideoAbstract } from '@/utils/videoabstract';
import { WeeklyParticipant, WeeklyTournamentFormat } from '@/utils/weekly';

const originalAdapter = $axios.defaults.adapter;
afterEach(() => {
    $axios.defaults.adapter = originalAdapter;
    vi.useRealTimers();
});

describe('tournament list filters', () => {
    it('sends repeated subclass and state query parameters', async () => {
        $axios.defaults.adapter = (config) => {
            const url = new URL($axios.getUri(config), 'https://example.test');
            expect(url.pathname).toBe('/api/tournament/get_list');
            expect(url.searchParams.get('category')).toBe('all');
            expect(url.searchParams.getAll('subclass')).toEqual(['g', 'm']);
            expect(url.searchParams.getAll('state')).toEqual(['n', 'a']);
            return Promise.resolve({ data: [], status: 200, statusText: 'OK', headers: new AxiosHeaders(), config });
        };

        expect(await fetchTournamentList('all', { subclass: [TournamentSubclass.GSC, TournamentSubclass.MiniGSC], state: [TournamentState.Normal, TournamentState.Awarded] })).toEqual([]);
    });

    it('preserves the unfiltered normal list request', async () => {
        $axios.defaults.adapter = (config) => {
            expect($axios.getUri(config)).toBe('/api/tournament/get_list?category=normal');
            return Promise.resolve({ data: [], status: 200, statusText: 'OK', headers: new AxiosHeaders(), config });
        };

        expect(await fetchTournamentList('normal')).toEqual([]);
    });
});

describe('tournament management drain timeout', () => {
    it('extends only drain-capable writes and preserves longer explicit timeouts', async () => {
        const timeouts: (number | undefined)[] = [];
        $axios.defaults.adapter = (config) => {
            timeouts.push(config.timeout);
            return Promise.resolve({ data: null, status: 204, statusText: 'No Content', headers: new AxiosHeaders(), config });
        };
        await $axios.post('/api/tournament/cancel', { id: 1 });
        await $axios.post('/api/tournament/participant/81/reset');
        await $axios.delete('/api/tournament/general/participant/81');
        await $axios.post('/api/tournament/weekly/set', { id: 1, state: 'c' });
        await $axios.post('/api/tournament/validate', { id: 1, valid: false }, { timeout: 30000 });
        await $axios.get('/api/tournament/participants');
        await $axios.post('/api/common/uploadvideo');
        expect(timeouts).toEqual([25000, 25000, 25000, 25000, 30000, 20000, 20000]);
    });
});

describe('whole tournament export', () => {
    it('fetches full pages serially at one-second intervals and starts fresh each time', async () => {
        vi.useFakeTimers();
        vi.setSystemTime(new Date('2026-12-27T00:00:00Z'));
        const starts: number[] = [];
        const cursors: number[] = [];
        const progress: number[] = [];
        $axios.defaults.adapter = (config) => {
            const params = new URL($axios.getUri(config), 'https://example.test').searchParams;
            const cursor = Number(params.get('after_id'));
            starts.push(Date.now()); cursors.push(cursor);
            const data = cursor === 0 ? { videos: [{ id: 4, board: 'AQ==', video__identifier: 'Original' }], next_cursor: 4, total: 2 } : { videos: [{ id: 99, board: null, video__identifier: 'Other' }], next_cursor: null, total: 2 };
            return Promise.resolve({ data, status: 200, statusText: 'OK', headers: new AxiosHeaders(), config });
        };
        const pending = fetchTournamentVideos(42, { onProgress: (value) => {
            progress.push(value);
        } });
        await vi.advanceTimersByTimeAsync(1000);
        expect(await pending).toEqual([{ id: 4, board: 'AQ==', video__identifier: 'Original' }, { id: 99, board: null, video__identifier: 'Other' }]);
        expect(starts[1] - starts[0]).toBeGreaterThanOrEqual(1000);
        expect(progress).toEqual([50, 100]);
        const next = fetchTournamentVideos(42);
        await vi.advanceTimersByTimeAsync(1000);
        await next;
        expect(cursors).toEqual([0, 4, 0, 4]);
    });
    it('rejects partial exports and never retries a failed page', async () => {
        vi.useFakeTimers();
        let calls = 0;
        $axios.defaults.adapter = (config) => {
            calls += 1;
            if (calls === 2) return Promise.reject(new Error('offline'));
            return Promise.resolve({ data: { videos: [{ id: 1 }], next_cursor: 1, total: 2 }, status: 200, statusText: 'OK', headers: new AxiosHeaders(), config });
        };
        const pending = expect(fetchTournamentVideos(42)).rejects.toThrow('offline');
        await vi.advanceTimersByTimeAsync(1000);
        await pending;
        expect(calls).toBe(2);
    });
});

describe('general configuration writes', () => {
    const metadata: GeneralConfig = { name: { en: 'Custom' }, description: { en: 'Rules' }, start_time: '2030-01-01T00:00:00Z', end_time: '2030-01-02T00:00:00Z', registration_mode: 'fixed', participant_duration: null, live_update: false, allow_arbiter: false };

    it('creates and updates metadata without column definitions', async () => {
        const requests: { url: string | undefined; data: unknown }[] = [];
        $axios.defaults.adapter = (config) => {
            expect(config.headers.getContentType()).toContain('application/json');
            requests.push({ url: config.url, data: JSON.parse(String(config.data)) });
            return Promise.resolve({ data: { id: 42 }, status: 200, statusText: 'OK', headers: new AxiosHeaders(), config });
        };
        expect(await createGeneralTournament(metadata)).toEqual({ id: 42 });
        expect(await setGeneralTournament(42, metadata)).toEqual({ id: 42 });
        expect(requests).toEqual([
            { url: '/api/tournament/general/new', data: metadata },
            { url: '/api/tournament/general/set', data: { ...metadata, tournament_id: 42 } },
        ]);
    });

    it('saves columns through their own JSON endpoint without metadata', async () => {
        const columns: GeneralColumn[] = [{ key: 'score', label: 'Score', type: 'number' }];
        $axios.defaults.adapter = (config) => {
            expect(config.url).toBe('/api/tournament/general/columns');
            expect(config.headers.getContentType()).toContain('application/json');
            expect(JSON.parse(String(config.data))).toEqual({ tournament_id: 42, row_type: columns });
            return Promise.resolve({ data: { id: 42 }, status: 200, statusText: 'OK', headers: new AxiosHeaders(), config });
        };
        expect(await setGeneralTournamentColumns(42, columns)).toEqual({ id: 42 });
    });
});

describe('general result writes', () => {
    it('sends JSON despite the global form default', async () => {
        $axios.defaults.adapter = (config) => {
            expect(config.headers.getContentType()).toContain('application/json');
            expect(JSON.parse(String(config.data))).toEqual({ tournament_id: 42, user_id: null, display_name: 'External', rank: 1, rank_score: 0, row_data: {} });
            return Promise.resolve({ data: {}, status: 200, statusText: 'OK', headers: new AxiosHeaders(), config });
        };
        await saveGeneralResult(42, { user_id: null, display_name: 'External', rank: 1, rank_score: 0, row_data: {} });
    });
});

describe('tournament participants', () => {
    it('loads registration details without rank or rank_score', async () => {
        const data: TournamentParticipantResponse = { id: 81, token: 'WEEKLY', start_time: '2026-11-25T10:00:00Z', end_time: '2026-11-25T12:00:00Z', user_id: 99, tournament_id: 8, has_videos: true, arbiter_identifier__identifier: 'Player' };
        $axios.defaults.adapter = (config) => {
            expect($axios.getUri(config)).toBe('/api/tournament/participants?tournament_id=8');
            return Promise.resolve({ data: [data], status: 200, statusText: 'OK', headers: new AxiosHeaders(), config });
        };

        const participants = await fetchParticipantList(8);
        expect(participants).toHaveLength(1);
        const [participant] = participants;
        expect(participant).toBeInstanceOf(TournamentParticipant);
        expect(participant).toMatchObject({ id: 81, token: 'WEEKLY', user_id: 99, tournament_id: 8, has_videos: true, arbiter_identifier__identifier: 'Player', rank_score: 0 });
        expect(participant.rank).toBeUndefined();
        expect(participant.start_time).toEqual(new Date(data.start_time));
        expect(participant.end_time).toEqual(new Date('2026-11-25T12:00:00Z'));
    });

    it.each(Object.values(WeeklyTournamentFormat))('returns a participant ready to score format %s', async (format) => {
        const data: TournamentParticipantResponse = { id: 81, token: 'WEEKLY', start_time: '2026-11-25T10:00:00Z', end_time: '2026-11-25T12:00:00Z', user_id: 99, tournament_id: 8, has_videos: false };
        $axios.defaults.adapter = (config) => {
            expect(config.url).toBe('/api/tournament/weekly/participant');
            expect(config.data).toBe('id=8');
            return Promise.resolve({ data, status: 200, statusText: 'OK', headers: new AxiosHeaders(), config });
        };

        const participant = await createWeeklyParticipant(8, format);
        expect(participant).toBeInstanceOf(WeeklyParticipant);
        expect(participant).toMatchObject({ id: 81, token: 'WEEKLY', user_id: 99, tournament_id: 8, tournament_format: format });
        expect(participant.start_time).toEqual(new Date(data.start_time));
        expect(participant.end_time).toEqual(new Date('2026-11-25T12:00:00Z'));

        const mode = format === WeeklyTournamentFormat.Classic || format === WeeklyTournamentFormat.NF ? MS_Mode.Standard : MS_Mode.HardcoreNG;
        const replay = new VideoAbstract({ id: 901, level: 'i', mode, flag: 0, timems: 20000, bv: 80, software: 'e', state: MS_State.Official });
        participant.addVideo(replay);
        expect(participant.classic_score).toBe(740000);
    });
});
