
import type AutoUploader from '../common/AutoUploader.vue';
import type { AutoUploadVideo } from '../common/utils';

import App from './App.vue';

import $axios from '@/http';
import i18n from '@/i18n';
import { store } from '@/store';
import { pinia } from '@/store/create';
import { MS_Mode, TournamentState, TournamentSubclass } from '@/utils/ms_const';
import { Tournament } from '@/utils/tournaments';
import type { TournamentInfo } from '@/utils/tournaments';
import { VideoAbstract } from '@/utils/videoabstract';
import { hashRouter, installHashHistoryCleanup } from '@cy/support/hashHistory';

const tournament = () => new Tournament({
    id: 42,
    host_id: 1,
    subclass: TournamentSubclass.General,
    state: TournamentState.Normal,
    allow_arbiter: true,
    start_time: '2098-01-01T00:00:00Z',
    end_time: '2099-01-01T00:00:00Z',
    data: { name: { en: 'Custom tournament' }, description: { en: 'Plain rules\nSecond line' }, row_type: [], registration_mode: 'fixed', participant_duration: null },
});

describe('<GeneralTournament />', () => {
    installHashHistoryCleanup();
    beforeEach(() => {
        cy.mockPlayerNameFallback();
        store.login({ id: 99, username: 'player', realname: 'Player' });
    });
    afterEach(() => {
        store.logout();
    });

    it('allows early fixed-window registration without exposing the token or Arbiter registration', () => {
        cy.intercept('GET', '**/api/tournament/participants*', { body: [] }).as('participants');
        cy.intercept('POST', '**/api/tournament/general/participant', {
            body: { id: 8, user_id: 99, display_name: '', tournament_id: 42, token: '', start_time: '2098-01-01T00:00:00Z', end_time: '2099-01-01T00:00:00Z', has_videos: false },
        }).as('register');
        const router = hashRouter();
        cy.mount(App, { props: { tournament: tournament() }, global: { plugins: [pinia, i18n, router], config: { globalProperties: { $axios } } } });
        cy.wait('@participants');
        cy.contains('Custom tournament').should('be.visible');
        cy.contains('button', /^Register$/).click();
        cy.contains('.el-dialog button', 'Confirm').click();
        cy.wait('@register').its('request.headers.content-type').should('contain', 'application/json');
        cy.wait('@playerNameFallbackUserInfoBulk');
        cy.get('[data-cy=general-registered] tbody').extractTableData().should((rows) => {
            expect(rows).to.have.length(1);
            expect(rows[0][0]).to.equal('User#99');
            expect(rows[0][2]).to.equal('');
        });
        cy.get('input[aria-label="Register Arbiter identifier"]').should('not.exist');
        cy.get('.auto-uploader').should('not.be.visible');
    });

    it('does not open registration early for a personal-window tournament', () => {
        cy.intercept('GET', '**/api/tournament/participants*', { body: [] });
        const info = tournament();
        info.data = { name: { en: 'Custom tournament' }, description: { en: 'Rules' }, row_type: [], registration_mode: 'window', participant_duration: 7200 };
        const router = hashRouter();
        cy.mount(App, { props: { tournament: info }, global: { plugins: [pinia, i18n, router], config: { globalProperties: { $axios } } } });
        cy.contains('button', /^Register$/).should('be.disabled');
    });

    for (const waitingForAward of [false, true]) {
        it(`limits deletion to empty sessions past the buffer${waitingForAward ? ' and freezes it while awaiting awards' : ''}`, () => {
            const info: TournamentInfo = {
                id: 42,
                host_id: 99,
                subclass: TournamentSubclass.General,
                state: TournamentState.Normal,
                live_update: true,
                start_time: '2000-01-01T00:00:00Z',
                end_time: '2099-01-01T00:00:00Z',
                data: { name: { en: 'Custom' }, description: { en: 'Rules' }, row_type: [], registration_mode: 'window', participant_duration: 7200 },
            };
            const participants = [
                { end_time: '2099-01-01T00:00:00Z', has_videos: false },
                { end_time: new Date(Date.now() - 4 * 60 * 1000).toISOString(), has_videos: false },
                { end_time: '2000-01-01T02:00:00Z', has_videos: true },
                { end_time: '2000-01-01T02:00:00Z', has_videos: false },
            ].map((row, index) => ({ id: index + 1, user_id: 101 + index, tournament_id: 42, token: 'TEST', start_time: info.start_time, ...row }));
            cy.intercept('GET', '**/api/tournament/participants*', { body: participants }).as('participants');
            cy.intercept('GET', '**/api/tournament/get?*', { body: info }).as('info');
            cy.intercept('GET', '**/api/tournament/general/task?*', { body: waitingForAward ? { id: 'award-task', status: 'READY' } : null }).as('task');
            cy.intercept('GET', '**/api/tournament/general/results?*', { body: [] });
            cy.mount(App, { props: { tournament: new Tournament(info) }, global: { plugins: [pinia, i18n, hashRouter()], config: { globalProperties: { $axios } } } });
            cy.wait(['@participants', '@info', '@task']);
            for (const index of [0, 1, 2]) cy.get('[data-cy=general-registered] tbody tr').eq(index).find('button[aria-label=Delete]').should('be.disabled');
            cy.get('[data-cy=general-registered] tbody tr').eq(3).find('button[aria-label=Delete]').should(waitingForAward ? 'be.disabled' : 'be.enabled');
        });
    }

    for (const { allowArbiter, identifier } of [{ allowArbiter: true }, { allowArbiter: false }, { allowArbiter: false, identifier: 'Player TEST' }]) {
        it(`${allowArbiter ? 'allows' : 'blocks'} Arbiter registration and AVF auto-upload${identifier !== undefined ? ' even with a stored identifier' : ''}`, () => {
            const info = tournament();
            info.startDate = new Date('2000-01-01T00:00:00Z');
            info.allow_arbiter = allowArbiter;
            const participant = { id: 8, user_id: 99, tournament_id: 42, token: 'TEST', start_time: '2000-01-01T00:00:00Z', end_time: '2099-01-01T00:00:00Z', has_videos: false, arbiter_identifier__identifier: identifier };
            cy.intercept('GET', '**/api/tournament/participants*', { body: [participant] }).as('participants');
            cy.intercept('GET', '**/api/tournament/get_videos/participant*', { body: [] });
            cy.intercept('POST', '**/api/tournament/general/participant/identifier', { body: { ...participant, arbiter_identifier__identifier: 'Player TEST' } }).as('identifier');
            cy.mount(App, { props: { tournament: info }, global: { plugins: [pinia, i18n, hashRouter()], config: { globalProperties: { $axios } } } });
            cy.wait('@participants');
            cy.get('[data-cy=general-registered] thead').extractTableData().should('deep.equal', [
                ['Real Name', 'Participation window', 'Tournament token', ...allowArbiter ? ['Register Arbiter identifier'] : []],
            ]);
            if (allowArbiter) {
                cy.get('input[aria-label="Register Arbiter identifier"]').type('Player TEST');
                cy.contains('form button', 'Register Arbiter identifier').click();
                cy.wait('@identifier').its('request.body.identifier').should('eq', 'Player TEST');
                cy.get('[data-cy=general-registered] tbody').extractTableData().should((rows) => {
                    expect(rows[0]?.[3]).to.equal('Player TEST');
                });
            } else {
                cy.get('input[aria-label="Register Arbiter identifier"]').should('not.exist');
                cy.get('@identifier.all').should('have.length', 0);
            }
            cy.get<ComponentWrapper<typeof App>>('@vue').should((wrapper) => {
                const uploader = wrapper.findComponent<typeof AutoUploader>('.auto-uploader');
                expect(uploader.exists(), 'auto uploader for the loaded participant').to.equal(true);
                const filter: (video: AutoUploadVideo) => boolean = uploader.props('filter');
                expect(filter({ filename: 'test.avf', stat: new VideoAbstract({ software: 'a', level: 'e', mode: MS_Mode.Standard, timems: 1000, bv: 100 }), identifier: 'Player TEST', tokens: [] })).to.equal(allowArbiter);
                expect(filter({ filename: 'test.evf', stat: new VideoAbstract({ software: 'e', level: 'e', mode: MS_Mode.Standard, timems: 1000, bv: 100 }), identifier: '', tokens: ['TEST'] })).to.equal(true);
            });
        });
    }
});
