import VideoModel from './VideoModel.vue';

import $axios from '@/http';
import i18n from '@/i18n';
import { installAdminCsrfInterceptor } from '@/services/adminCsrf';

let csrfInterceptor: number | undefined;

afterEach(() => {
    if (csrfInterceptor !== undefined) $axios.interceptors.request.eject(csrfInterceptor);
    csrfInterceptor = undefined;
});

function loadVideo(reason = '', state = reason ? 'b' : 'c') {
    cy.intercept('GET', '/api/video/admin/detail/12', { id: 12, state, video__freeze_reason: reason }).as('detail');
    cy.mount(VideoModel, { global: { plugins: [i18n], config: { globalProperties: { $axios } } } });
    cy.get('[data-cy=video-id] input').clear();
    cy.get('[data-cy=video-id] input').type('12');
    cy.get('[data-cy=video-query]').click();
    cy.wait('@detail');
}

function installApprovalCsrf() {
    cy.clearCookie('csrftoken');
    csrfInterceptor = installAdminCsrfInterceptor($axios, () => true);
    cy.intercept('GET', '/api/userprofile/admin/csrf', { csrf_token: 'approve-token' }).as('approveAccess');
}

describe('staff video review actions', () => {
    it('keeps the field unselected until staff chooses the value to save', () => {
        cy.intercept('POST', '**/video/set/', { body: {} }).as('saveField');
        loadVideo();
        cy.get('select[aria-label="Field"]').should('have.prop', 'value', '');
        cy.get('select[aria-label="Field"]').should('have.prop', 'selectedIndex', 0);
        cy.get('select[aria-label="Field"]').select('state');
        cy.get('select[aria-label="Field"]').parent().next().find('input').type('c');
        cy.contains('button', 'Save').click();
        cy.wait('@saveField').its('request.body').should((body: string) => {
            expect(Object.fromEntries(new URLSearchParams(body))).to.deep.equal({ id: '12', field: 'state', value: 'c' });
        });
        cy.closeElNotifications();
    });

    it('automatically supplies CSRF for an existing staff action through the website interceptor', () => {
        cy.clearCookie('csrftoken');
        csrfInterceptor = installAdminCsrfInterceptor($axios, () => true);
        cy.intercept('GET', '/api/userprofile/admin/csrf', { csrf_token: 'staff-token' }).as('csrf');
        cy.intercept('POST', '**/video/set/', (request) => {
            expect(request.headers['x-csrftoken']).to.equal('staff-token');
            request.reply({ statusCode: 204, body: '' });
        }).as('saveField');
        loadVideo();
        cy.get('select[aria-label="Field"]').select('state');
        cy.get('select[aria-label="Field"]').parent().next().find('input').type('c');
        cy.contains('button', 'Save').click();
        cy.wait('@csrf');
        cy.wait('@saveField');
        cy.closeElNotifications();
    });

    it('requires a loaded video and a reason, then saves the trimmed multiline reason with CSRF', () => {
        const reason = 'First line\nSecond line';
        cy.intercept('GET', '/api/video/admin/freeze', { csrf_token: 'freeze-token' }).as('access');
        cy.intercept('POST', '/api/video/admin/freeze', (request) => {
            expect(request.headers['x-csrftoken']).to.equal('freeze-token');
            expect(request.headers['content-type']).to.contain('application/json');
            expect(request.body).to.deep.equal({ id: 12, freeze_reason: reason });
            request.reply({ id: 12, state: 'b', freeze_reason: reason });
        }).as('freeze');
        loadVideo();
        cy.get('[data-cy=freeze-video]').should('be.disabled');
        cy.get('[data-cy=freeze-reason]').type(`  ${reason}  `);
        cy.get('[data-cy=freeze-video]').click();
        cy.wait('@access');
        cy.wait('@freeze');
        cy.closeElNotifications();
        cy.get('[data-cy=video-detail]').should('contain.text', reason);
        cy.get('[data-cy=freeze-reason]').should('have.value', reason);
        cy.get('[data-cy=video-id] input').clear();
        cy.get('[data-cy=video-id] input').type('13');
        cy.get('[data-cy=freeze-video]').should('be.disabled');
    });

    it('loads and lets staff edit the saved reason', () => {
        loadVideo('Original reason');
        cy.get('[data-cy=freeze-reason]').should('have.value', 'Original reason');
        cy.get('[data-cy=freeze-reason]').clear();
        cy.get('[data-cy=freeze-reason]').type('Updated reason');
        cy.get('[data-cy=freeze-video]').should('not.be.disabled');
    });

    it('keeps the draft and current details when freezing fails', () => {
        cy.intercept('GET', '/api/video/admin/freeze', { csrf_token: 'freeze-token' });
        cy.intercept('POST', '/api/video/admin/freeze', { statusCode: 403, body: { detail: 'Forbidden' } }).as('freeze');
        loadVideo();
        cy.get('[data-cy=freeze-reason]').type('Draft reason');
        cy.get('[data-cy=freeze-video]').click();
        cy.wait('@freeze');
        cy.closeElNotifications();
        cy.get('[data-cy=freeze-reason]').should('have.value', 'Draft reason');
        cy.get('[data-cy=video-detail]').should('not.contain.text', 'Draft reason');
        cy.get('[data-cy=freeze-video]').should('not.be.disabled');
    });

    it('requires a loaded pending or frozen video before approval', () => {
        loadVideo();
        cy.get('[data-cy=approve-video]').should('be.disabled');
    });

    for (const state of ['a', 'b']) {
        it(`approves state ${state} with CSRF and preserves the saved freeze reason`, () => {
            installApprovalCsrf();
            cy.intercept('POST', '/api/video/admin/approve', (request) => {
                expect(request.headers['x-csrftoken']).to.equal('approve-token');
                expect(request.headers['content-type']).to.contain('application/json');
                expect(request.body).to.deep.equal({ id: 12 });
                request.reply({ id: 12, state: 'd', freeze_reason: 'Original reason' });
            }).as('approve');
            loadVideo('Original reason', state);
            cy.get('[data-cy=approve-video]').should('not.be.disabled');
            cy.get('[data-cy=approve-video]').click();
            cy.wait('@approveAccess');
            cy.wait('@approve');
            cy.closeElNotifications();
            cy.get('[data-cy=video-detail]').should('contain.text', 'd');
            cy.get('[data-cy=video-detail]').should('contain.text', 'Original reason');
            cy.get('[data-cy=freeze-reason]').should('have.value', 'Original reason');
            cy.get('[data-cy=approve-video]').should('be.disabled');
        });
    }

    it('keeps frozen details when approval fails', () => {
        installApprovalCsrf();
        cy.intercept('POST', '/api/video/admin/approve', { statusCode: 409, body: { detail: 'Conflict' } }).as('approve');
        loadVideo('Original reason');
        cy.get('[data-cy=approve-video]').click();
        cy.wait('@approve');
        cy.closeElNotifications();
        cy.get('[data-cy=video-detail]').should('contain.text', 'Original reason');
        cy.get('[data-cy=freeze-reason]').should('have.value', 'Original reason');
        cy.get('[data-cy=approve-video]').should('not.be.disabled');
    });
});
