import { AxiosHeaders } from 'axios';
import { afterEach, describe, expect, it } from 'vitest';

import { createWeeklyParticipant, fetchParticipantList, fetchTournamentList } from './tournamentService';
import type { TournamentParticipantResponse } from './tournamentService';

import $axios from '@/http';
import { MS_Mode, MS_State, TournamentState, TournamentSubclass } from '@/utils/ms_const';
import { TournamentParticipant } from '@/utils/tournaments';
import { VideoAbstract } from '@/utils/videoabstract';
import { WeeklyParticipant, WeeklyTournamentFormat } from '@/utils/weekly';

describe('tournament list filters', () => {
    const originalAdapter = $axios.defaults.adapter;
    afterEach(() => {
        $axios.defaults.adapter = originalAdapter;
    });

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

describe('tournament participants', () => {
    const originalAdapter = $axios.defaults.adapter;
    afterEach(() => {
        $axios.defaults.adapter = originalAdapter;
    });

    it('loads registration details without rank or rank_score', async () => {
        const data: TournamentParticipantResponse = { id: 81, token: 'WEEKLY', start_time: '2026-11-25T10:00:00Z', end_time: '2026-11-25T12:00:00Z', user_id: 99, tournament_id: 8, has_videos: true, arbiter_identifier__identifier: 'Player' };
        $axios.defaults.adapter = (config) => {
            expect($axios.getUri(config)).toBe('/api/tournament/participants?tournament_id=8');
            return Promise.resolve({ data: [data], status: 200, statusText: 'OK', headers: new AxiosHeaders(), config });
        };

        const participants = await fetchParticipantList(8);
        expect(participants).toHaveLength(1);
        const participant = participants[0]!;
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
