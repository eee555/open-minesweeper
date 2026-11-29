import App from './App.vue';

import $axios from '@/http';
import i18n from '@/i18n';
import { store } from '@/store';
import { pinia } from '@/store/create';
import { TournamentState, TournamentSubclass } from '@/utils/ms_const';
import { Tournament } from '@/utils/tournaments';
import { hashRouter, installHashHistoryCleanup } from '@cy/support/hashHistory';

function minigscTournament() {
    return new Tournament({
        id: 7,
        subclass: TournamentSubclass.MiniGSC,
        data: { order: 7, token: 'k0007' },
        start_time: '2000-01-01T00:00:00+08:00',
        end_time: '2099-01-01T00:00:00+08:00',
        state: TournamentState.Awarded,
    });
}

function scoreArray(id: number, time: number, count: number, defaultTime: number): [number, number][] {
    return [[id, time], ...Array.from({ length: count - 1 }, (): [number, number] => [0, defaultTime])];
}

describe('<MiniGSC App />', () => {
    installHashHistoryCleanup();

    beforeEach(() => {
        cy.mockPlayerNameFallback();
    });

    it('uses stored manual scores when opening a site participant summary', () => {
        const tournament = minigscTournament();
        const row = {
            id: 701,
            user_id: 987654,
            manual_scores: true,
            has_videos: false,
            arbiter_identifier: null,
            rank: 1,
            rank_score: 0,
            bt_videos: scoreArray(1, 1000, 10, 10000),
            it_videos: scoreArray(2, 2000, 5, 60000),
            et_videos: scoreArray(3, 3000, 3, 240000),
        };
        cy.intercept('GET', '**/api/tournament/minigsc/results*', { body: [row] }).as('results');
        cy.intercept('GET', '**/api/tournament/get_videos/participant*', { body: [] }).as('manualVideos');
        cy.intercept('GET', '**/api/tournament/minigsc/publicize*', { body: [] }).as('publicize');
        store.logout();

        cy.mount(App, {
            props: { tournament },
            global: {
                plugins: [pinia, i18n, hashRouter()],
                config: { globalProperties: { $axios } },
            },
        });
        cy.wait('@results');
        cy.get('.el-table__body tbody tr').first().find('td').eq(1).click();
        cy.wait('@manualVideos');
        cy.get('[data-cy=minigsc-manual-personal-summary] .el-table__body').extractTableData().should((rows) => {
            expect(rows[0].slice(1)).to.deep.equal([
                '1.000', '10.000', '91.000',
                '2.000', '60.000', '242.000',
                '3.000', '240.000', '483.000',
                '816.000',
            ]);
        });
        cy.get('[data-cy=minigsc-video-personal-summary]').should('not.exist');
    });
});
