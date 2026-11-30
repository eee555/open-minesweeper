import App from './App.vue';

import $axios from '@/http';
import i18n from '@/i18n';
import { store } from '@/store';
import { pinia } from '@/store/create';
import { LoginStatus } from '@/utils/common/structInterface';
import { MS_State, TournamentState, TournamentSubclass } from '@/utils/ms_const';
import { Tournament } from '@/utils/tournaments';
import { FakeDirectoryHandle, setDirectoryPicker, setPollInterval } from '@cy/support/autoUploader';
import { hashRouter, installHashHistoryCleanup } from '@cy/support/hashHistory';
import { binaryStringToUint8Array } from '@cy/support/stupidCypress';

function minigscTournament(state: TournamentState = TournamentState.Awarded, token = 'k0007') {
    return new Tournament({
        id: 7,
        subclass: TournamentSubclass.MiniGSC,
        data: { order: 7, token },
        start_time: '2000-01-01T00:00:00+08:00',
        end_time: '2099-01-01T00:00:00+08:00',
        state,
    });
}

function scoreArray(id: number, time: number, count: number, defaultTime: number): [number, number][] {
    return [[id, time], ...Array.from({ length: count - 1 }, (): [number, number] => [0, defaultTime])];
}

function mountApp(tournament: Tournament) {
    cy.mount(App, {
        props: { tournament },
        global: {
            plugins: [pinia, i18n, hashRouter()],
            config: { globalProperties: { $axios } },
        },
    });
}

function addReplay(directory: FakeDirectoryHandle) {
    cy.fixture('standard_gsc.evf', 'binary').then((content) => {
        const bytes = binaryStringToUint8Array(content);
        const buffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer;
        directory.addFile(new File([buffer], 'uploaded.evf'));
    });
}

describe('<MiniGSC App />', () => {
    installHashHistoryCleanup();

    beforeEach(() => {
        cy.mockPlayerNameFallback();
    });

    afterEach(() => {
        setDirectoryPicker();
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

        mountApp(tournament);
        cy.wait('@results');
        cy.get('.el-table__body tr').first().find('td').eq(1).click();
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

    it('updates the live personal summary after auto-upload without changing stored results', () => {
        const tournament = minigscTournament(TournamentState.Normal, 'G11479');
        const participant = {
            id: 701,
            token: 'G11479',
            arbiter_identifier__identifier: null,
            tournament_id: 7,
            user_id: 99,
            start_time: '2000-01-01T00:00:00+08:00',
            end_time: '2099-01-01T00:00:00+08:00',
            rank: null,
            rank_score: 0,
        };
        store.login_status = LoginStatus.IsLogin;
        store.login({ id: 99, username: 'player', realname: 'Player' });
        cy.intercept('GET', '**/api/tournament/participants*', { body: [participant] }).as('participantList');
        cy.intercept('GET', '**/api/tournament/get_videos/participant*', { body: [] }).as('participantVideos');
        cy.intercept('GET', '**/api/tournament/minigsc/publicize*', { body: [] }).as('publicize');
        cy.intercept('POST', '/api/common/uploadvideo', {
            body: { type: 'success', object: 'videomodel', category: 'upload', data: { id: 901, state: MS_State.Official } },
        }).as('upload');

        const directory = new FakeDirectoryHandle();
        setDirectoryPicker(directory);

        mountApp(tournament);
        cy.wait('@participantList');
        cy.wait('@participantVideos');
        cy.get('[data-cy=tournament-data-tabs] #tab-personal').click();
        cy.get('[data-cy=minigsc-video-personal-summary]').should('contain.text', '240.000');

        setPollInterval(1);
        cy.contains('button', 'Select folder').click();
        cy.contains('.el-dialog button', 'Upload new replays only').click();
        addReplay(directory);
        cy.wait('@upload');
        cy.get('[data-cy=minigsc-video-personal-summary]').should('contain.text', '41.021');
        cy.get('[data-cy=minigsc-manual-personal-summary]').should('not.exist');
    });
});
