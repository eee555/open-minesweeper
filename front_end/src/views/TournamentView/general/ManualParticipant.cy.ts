import ManualParticipant from './ManualParticipant.vue';

import i18n from '@/i18n';
import { store } from '@/store';
import { pinia } from '@/store/create';

const response = { id: 71, user_id: 123, tournament_id: 42, token: 'TEST', start_time: '2000-01-01T01:00:00Z', end_time: '2000-01-01T03:00:00Z', has_videos: false };

function mountManual(disabled = false) {
    cy.mount(ManualParticipant, { props: { tournamentId: 42, disabled, onParticipant: cy.stub().as('participant') }, global: { plugins: [pinia, i18n] } });
}
function fillWindow() {
    cy.get('[data-cy=start-time] input').type('2000-01-01 09:00:00{enter}');
    cy.get('[data-cy=end-time] input').type('2000-01-01 11:00:00{enter}');
    cy.get('[data-cy=token]').type('TEST');
}

describe('<ManualParticipant />', () => {
    beforeEach(() => {
        store.login({ id: 99, username: 'host', realname: 'Host' });
    });
    afterEach(() => {
        store.logout();
    });

    it('explains the purpose, availability and distinction between site users and external players before the form', () => {
        mountManual();
        cy.get('[data-cy=manual-participant-info]').should('not.have.attr', 'open');
        cy.get('[data-cy=manual-participant-info] > p').first().should('not.be.visible');
        cy.contains('[data-cy=manual-participant-info] > summary', 'Manual participant rules').click();
        cy.get('[data-cy=manual-participant-info]').should('have.attr', 'open');
        cy.get('[data-cy=manual-participant-info]').within(() => {
            cy.contains('p', 'other platforms or channels').should('be.visible').and('contain.text', 'past tournament');
            cy.contains('p', 'after the whole tournament ends and before awards').should('contain.text', 'no award task queued or running');
            cy.contains('dt', 'Site user').next('dd').should('contain.text', 'linked by user ID').and('contain.text', 'credited to that account');
            cy.contains('dt', 'External player').next('dd').should('contain.text', 'name unique within this tournament').and('contain.text', 'receives no account credit');
            cy.contains('p', 'entire personal window must lie within the tournament window').should('be.visible');
            cy.contains('p', 'returns the existing record without replacing its window, token or results').should('contain.text', 'case-sensitive');
            cy.contains('p', 'Adding a manual participant does not save results').should('contain.text', 'Result display');
        });
        cy.get('[data-cy=manual-participant-info]').next('[data-cy=general-manual-participant]').should('exist');
        cy.get('[data-cy=manual-participant-info] > summary').click();
        cy.get('[data-cy=manual-participant-info] > p').first().should('not.be.visible');
        cy.get('[data-cy=general-manual-participant]').should('be.visible');
        cy.get('@participant').should('not.have.been.called');
    });

    it('requires both dates and submits a site user with UTC timestamps', () => {
        cy.intercept('POST', '**/api/tournament/general/participant/supplement', { body: response }).as('manualParticipant');
        mountManual();
        cy.get('label.checkbox input.checkbox-input[data-cy=external]').should('not.be.checked');
        cy.get('[data-cy=start-time] .el-date-editor').should('be.visible');
        cy.get('[data-cy=end-time] .el-date-editor').should('be.visible');
        cy.get('[data-cy=user-id]').type('123');
        cy.contains('button', 'Add manual participant').should('be.disabled');
        cy.get('@manualParticipant.all').should('have.length', 0);
        fillWindow();
        cy.contains('button', 'Add manual participant').click();
        cy.wait('@manualParticipant').its('request.body').should('deep.equal', { tournament_id: 42, user_id: 123, start_time: '2000-01-01T01:00:00.000Z', end_time: '2000-01-01T03:00:00.000Z', token: 'TEST' });
        cy.get('@participant').should('have.been.calledOnce');
        cy.get('@participant').its('firstCall.args.0').should('include', { id: 71, user_id: 123, tournament_id: 42, token: 'TEST' });
    });

    it('switches to an external name and submits a null user ID instead of the hidden site user', () => {
        cy.intercept('POST', '**/api/tournament/general/participant/supplement', { body: { ...response, user_id: 0, display_name: 'External' } }).as('manualParticipant');
        mountManual();
        cy.get('[data-cy=user-id]').type('123');
        cy.get('[data-cy=external]').check();
        cy.get('[data-cy=user-id]').should('not.exist');
        cy.get('[data-cy=display-name]').type('External');
        fillWindow();
        cy.contains('button', 'Add manual participant').click();
        cy.wait('@manualParticipant').its('request.body').should('deep.equal', { tournament_id: 42, user_id: null, display_name: 'External', start_time: '2000-01-01T01:00:00.000Z', end_time: '2000-01-01T03:00:00.000Z', token: 'TEST' });
        cy.get('@participant').its('firstCall.args.0').should('include', { id: 71, user_id: 0, display_name: 'External' });
    });

    it('does not send an incomplete identity or an empty token', () => {
        cy.intercept('POST', '**/api/tournament/general/participant/supplement', { body: response }).as('manualParticipant');
        mountManual();
        fillWindow();
        cy.contains('button', 'Add manual participant').click();
        cy.get('[data-cy=user-id]').should('match', ':invalid');
        cy.get('@manualParticipant.all').should('have.length', 0);
        cy.get('[data-cy=user-id]').type('123');
        cy.get('[data-cy=token]').clear();
        cy.contains('button', 'Add manual participant').click();
        cy.get('[data-cy=token]').should('match', ':invalid');
        cy.get('@manualParticipant.all').should('have.length', 0);
    });

    it('disables the form while the request is pending and enables it after success', () => {
        const pending = Promise.withResolvers<undefined>();
        cy.intercept('POST', '**/api/tournament/general/participant/supplement', async (request) => {
            await pending.promise;
            request.reply({ body: response });
        }).as('manualParticipant');
        mountManual();
        cy.get('[data-cy=user-id]').type('123');
        fillWindow();
        cy.contains('button', 'Add manual participant').click();
        cy.get('[data-cy=general-manual-participant]').find('input, button').each(($control) => {
            cy.wrap($control).should('be.disabled');
        });
        cy.then(() => {
            pending.resolve(undefined);
        });
        cy.wait('@manualParticipant');
        cy.get('@participant').should('have.been.calledOnce');
        cy.contains('button', 'Add manual participant').should('not.be.disabled');
    });

    it('preserves the form after an API failure and emits a participant only on a successful retry', () => {
        cy.intercept('POST', '**/api/tournament/general/participant/supplement', { statusCode: 500, body: { detail: 'Temporary failure' } }).as('failedManualParticipant');
        mountManual();
        cy.get('[data-cy=user-id]').type('123');
        fillWindow();
        cy.contains('button', 'Add manual participant').click();
        cy.wait('@failedManualParticipant').its('response.statusCode').should('eq', 500);
        cy.get('.el-notification .el-notification--error').should('be.visible');
        cy.closeElNotifications();
        cy.get('@participant').should('not.have.been.called');
        cy.get('[data-cy=user-id]').should('have.value', '123');
        cy.get('[data-cy=start-time] input').should('have.value', '2000-01-01 09:00:00');
        cy.get('[data-cy=end-time] input').should('have.value', '2000-01-01 11:00:00');
        cy.get('[data-cy=token]').should('have.value', 'TEST');
        cy.intercept('POST', '**/api/tournament/general/participant/supplement', { body: response }).as('retriedManualParticipant');
        cy.contains('button', 'Add manual participant').should('not.be.disabled').click();
        cy.wait('@retriedManualParticipant').its('response.statusCode').should('eq', 200);
        cy.get('@failedManualParticipant.all').should('have.length', 1);
        cy.get('@retriedManualParticipant.all').should('have.length', 1);
        cy.get('@participant').should('have.been.calledOnce');
    });

    it('disables every field when the parent blocks adding manual participants', () => {
        mountManual(true);
        cy.get('[data-cy=general-manual-participant]').find('input, button').each(($control) => {
            cy.wrap($control).should('be.disabled');
        });
        cy.get('@participant').should('not.have.been.called');
    });
});
