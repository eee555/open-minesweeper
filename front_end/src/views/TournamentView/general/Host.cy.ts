import Host from './Host.vue';

import $axios from '@/http';
import i18n from '@/i18n';
import { store } from '@/store';
import { pinia } from '@/store/create';
import type { GeneralResultInput } from '@/utils/generalTournament';
import { TournamentState, TournamentSubclass } from '@/utils/ms_const';
import { Tournament, TournamentParticipant } from '@/utils/tournaments';
import type { TournamentInfo } from '@/utils/tournaments';
import { hashRouter, installHashHistoryCleanup } from '@cy/support/hashHistory';

const info: TournamentInfo = {
    id: 42,
    host_id: 99,
    subclass: TournamentSubclass.General,
    state: TournamentState.Normal,
    weight: 100,
    allow_arbiter: true,
    start_time: '2000-01-01T00:00:00Z',
    end_time: '2000-01-02T00:00:00Z',
    data: { name: { en: 'Custom' }, description: { en: 'Rules' }, row_type: [], registration_mode: 'fixed', participant_duration: null },
};

function mountHost(tournamentInfo: TournamentInfo = info) {
    cy.intercept('GET', '**/api/tournament/get?*', { body: tournamentInfo }).as('info');
    cy.intercept('GET', '**/api/tournament/general/task?*', { body: null }).as('task');
    cy.intercept('GET', '**/api/tournament/general/results?*', { body: [] }).as('results');
    cy.mount(Host, {
        props: {
            tournament: new Tournament(tournamentInfo),
            participants: ['A', 'B', 'C'].map((displayName, index) => new TournamentParticipant({ id: index + 1, display_name: displayName })),
            onUpdated: cy.stub().as('updated'),
            onParticipant: cy.stub().as('participant'),
            onBlocked: cy.stub().as('blocked'),
        },
        global: { plugins: [pinia, i18n, hashRouter()], config: { globalProperties: { $axios } } },
    });
    cy.wait(['@info', '@task']);
    if (tournamentInfo.state !== TournamentState.Pending) cy.wait('@results');
}

describe('<GeneralHost />', () => {
    installHashHistoryCleanup();
    beforeEach(() => {
        cy.mockPlayerNameFallback();
        store.login({ id: 99, username: 'host', realname: 'Host' });
    });
    afterEach(() => {
        store.logout();
    });

    it('groups host actions into three tabs and preserves unsaved imports and participant fields when switching', () => {
        cy.intercept('POST', '**/api/tournament/general/results', { body: {} }).as('save');
        mountHost();
        cy.get('[data-cy=general-host-tabs] [role=tab]').should(($tabs) => {
            expect([...$tabs].map((tab) => tab.textContent?.trim())).to.deep.equal(['Metadata', 'Result display', 'Manual participants']);
        });
        cy.contains('[data-cy=general-host-tabs] [role=tab]', 'Result display').should('have.attr', 'aria-selected', 'true');
        const results: GeneralResultInput[] = [{ user_id: null, display_name: 'A', rank: 1, rank_score: 7, row_data: {} }];
        cy.get('[data-cy=general-results-file]').selectFile({ contents: Cypress.Buffer.from(JSON.stringify({ tournament_id: 42, row_type: [], results })), fileName: 'results.json', mimeType: 'application/json' }, { force: true });
        cy.get('[data-cy=general-results-draft] table').should('be.visible');
        cy.contains('[data-cy=general-host-tabs] [role=tab]', 'Metadata').click();
        cy.get('.general-config').should('be.visible');
        cy.get('.general-config [data-cy=general-columns]').should('not.exist');
        cy.get('[data-cy=general-results-draft]').should('not.be.visible');
        cy.contains('[data-cy=general-host-tabs] [role=tab]', 'Manual participants').click();
        cy.get('[data-cy=general-manual-participant] [data-cy=user-id]').type('123');
        cy.contains('[data-cy=general-host-tabs] [role=tab]', 'Result display').click();
        cy.get('[data-cy=general-results-draft] tbody').extractTableData().should('deep.equal', [['1', '1', 'A', '7', '100']]);
        cy.contains('[data-cy=general-host-tabs] [role=tab]', 'Manual participants').click();
        cy.get('[data-cy=general-manual-participant] [data-cy=user-id]').should('have.value', '123');
        cy.get('@save.all').should('have.length', 0);
    });

    for (const phase of ['pending', 'ongoing', 'awarded'] as const) {
        it(`applies the ${phase} tournament editing permissions to the host tabs`, () => {
            mountHost({ ...info, live_update: true, state: phase === 'awarded' ? TournamentState.Awarded : phase === 'pending' ? TournamentState.Pending : TournamentState.Normal, end_time: phase === 'awarded' ? info.end_time : '2099-01-01T00:00:00Z' });
            cy.contains('[data-cy=general-host-tabs] [role=tab]', 'Manual participants').should('have.class', 'is-disabled');
            cy.contains('[data-cy=general-host-tabs] [role=tab]', 'Metadata').should(phase === 'awarded' ? 'have.class' : 'not.have.class', 'is-disabled');
            cy.contains('[data-cy=general-host-tabs] [role=tab]', 'Result display').should('have.attr', 'aria-selected', 'true');
            cy.get('[data-cy=general-manual-participant]').should('not.exist');
            if (phase !== 'awarded') {
                cy.get('[data-cy=general-results-editor]').should('be.visible');
                cy.contains('[data-cy=general-host-tabs] [role=tab]', 'Metadata').click();
                cy.get('[data-cy=localized-text]').first().should(phase === 'pending' ? 'not.be.disabled' : 'be.disabled');
                cy.get('[data-cy=live-update]').should(phase === 'pending' ? 'not.be.disabled' : 'be.disabled');
            } else cy.get('[data-cy=general-results-editor]').should('not.exist');
        });
    }

    it('saves metadata without column definitions', () => {
        const tournamentInfo: TournamentInfo = { ...info, state: TournamentState.Pending, data: { name: { en: 'Custom' }, description: { en: 'Rules' }, row_type: [{ key: 'score', label: 'Score', type: 'number' }], registration_mode: 'fixed', participant_duration: null } };
        cy.intercept('POST', '**/api/tournament/general/set', { body: tournamentInfo }).as('set');
        cy.intercept('POST', '**/api/tournament/general/columns', { body: tournamentInfo }).as('columns');
        mountHost(tournamentInfo);
        cy.contains('[data-cy=general-host-tabs] [role=tab]', 'Metadata').click();
        cy.contains('.general-config button', /^Save$/).click();
        cy.wait('@set').its('request.body').should('deep.equal', {
            tournament_id: 42,
            name: { en: 'Custom' },
            description: { en: 'Rules' },
            start_time: '2000-01-01T00:00:00.000Z',
            end_time: '2000-01-02T00:00:00.000Z',
            registration_mode: 'fixed',
            participant_duration: null,
            live_update: false,
            allow_arbiter: true,
        });
        cy.get('@columns.all').should('have.length', 0);
        cy.get('@updated').should('have.been.calledTwice');
    });

    it('saves a combined column and result draft without metadata or clearing the draft', () => {
        cy.intercept('POST', '**/api/tournament/general/set', { body: info }).as('set');
        cy.intercept('POST', '**/api/tournament/general/columns', { body: info }).as('columns');
        cy.intercept('POST', '**/api/tournament/general/results', { body: {} }).as('save');
        const tournamentInfo = { ...info, start_time: '2000-01-01T00:00:00.123456Z', end_time: '2000-01-02T00:00:00.987654Z' };
        mountHost(tournamentInfo);
        const results: GeneralResultInput[] = [{ user_id: null, display_name: 'A', rank: 1, rank_score: 7, row_data: {} }];
        const rowType = [{ key: 'note', label: 'New column', type: 'string' }];
        cy.get('[data-cy=general-results-file]').selectFile({ contents: Cypress.Buffer.from(JSON.stringify({ tournament_id: 42, row_type: rowType, results })), fileName: 'results.json', mimeType: 'application/json' }, { force: true });
        cy.get('[data-cy=general-results-draft]').should('be.visible');
        cy.get('[data-cy=general-results-view]').click();
        cy.get('[data-cy=general-results-save]').click();
        cy.wait('@columns').its('request.body').should('have.all.keys', ['tournament_id', 'row_type']).and('include', { tournament_id: 42 }).its('row_type').should('have.length', 1).its('0').should('include', { label: 'New column', type: 'string' });
        cy.wait('@save').its('request.body.display_name').should('eq', 'A');
        cy.wait(['@info', '@task', '@results']);
        cy.get('@set.all').should('have.length', 0);
        cy.closeElNotifications();
        cy.get('[data-cy=general-results-draft] code').should('contain.text', 'New column');
        cy.get('[data-cy=general-results-view]').should('contain.text', 'JSON');
        cy.get('@updated').should('have.been.calledThrice');
    });

    it('forwards a manual participant and refreshes tournament data', () => {
        cy.intercept('POST', '**/api/tournament/general/participant/supplement', { body: { id: 71, user_id: 123, tournament_id: 42, token: 'TEST', start_time: '2000-01-01T01:00:00Z', end_time: '2000-01-01T03:00:00Z' } }).as('manualParticipant');
        mountHost();
        cy.contains('[data-cy=general-host-tabs] [role=tab]', 'Manual participants').click();
        cy.get('[data-cy=general-manual-participant]').within(() => {
            cy.get('[data-cy=user-id]').type('123');
            cy.get('[data-cy=start-time] input').type('2000-01-01 09:00:00{enter}');
            cy.get('[data-cy=end-time] input').type('2000-01-01 11:00:00{enter}');
            cy.get('[data-cy=token]').type('TEST');
            cy.contains('button', 'Add manual participant').click();
        });
        cy.wait('@manualParticipant');
        cy.get('@participant').its('firstCall.args.0.id').should('eq', 71);
        cy.wait(['@info', '@task', '@results']);
    });

    it('uses the result entry task event to freeze host operations', () => {
        cy.intercept('POST', '**/api/tournament/general/award', { statusCode: 202, body: { id: 'award-task', status: 'READY' } }).as('award');
        mountHost();
        cy.contains('button', /^Award$/).click();
        cy.wait('@results');
        cy.contains('.el-dialog button', 'Confirm').click();
        cy.wait('@award');
        cy.get('.host-actions [role=status]').should('have.text', 'READY');
        cy.get('@blocked').should('have.been.calledWith', true);
        cy.contains('button', 'Download JSON template').should('be.disabled');
        cy.contains('[data-cy=general-host-tabs] [role=tab]', 'Manual participants').should('have.class', 'is-disabled');
    });
});
