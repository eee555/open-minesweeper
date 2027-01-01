import VideoReview from './VideoReview.vue';

import $axios from '@/http';
import i18n from '@/i18n';
import { installAdminCsrfInterceptor } from '@/services/adminCsrf';
import { store } from '@/store';
import { hashRouter, installHashHistoryCleanup } from '@cy/support/hashHistory';
import { mockVideoInfo } from '@cy/support/videoInfo';

const TABLE = '[data-cy=video-list-table] table';
let csrfInterceptor: number | undefined;

function metadata(id: number, state = 'a', freezeReason = '') {
    return { id, player: 42, state, ongoing_tournament: false, upload_time: '2026-12-01T00:00:00Z', freeze_reason: freezeReason };
}

function mountReview(path = '/staff/video-review') {
    const router = hashRouter({ initialPath: path });
    cy.wrap(router.isReady()).then(() => {
        cy.mount(VideoReview, {
            global: { plugins: [i18n, router], config: { globalProperties: { $axios } } },
        });
    });
}

describe('administrator video review', () => {
    installHashHistoryCleanup();

    beforeEach(() => {
        store.user.is_staff = true;
        cy.mockPlayerNameFallback();
        cy.clearLocalStorage('video-list-columns:mixed-players');
        cy.setCookie('csrftoken', 'review-csrf-token');
        cy.intercept('GET', '/api/userprofile/admin/csrf', { csrf_token: 'review-csrf-token' });
        csrfInterceptor = installAdminCsrfInterceptor($axios, () => store.user.is_staff);
        mockVideoInfo([101, 126, 201, 301, 401, 402].map((id) => ({ id })));
    });

    afterEach(() => {
        if (csrfInterceptor !== undefined) $axios.interceptors.request.eject(csrfInterceptor);
        csrfInterceptor = undefined;
    });

    it('pages on the server and returns from an emptied last page after approval', () => {
        let approved = false;
        cy.intercept({ method: 'GET', pathname: '/api/video/admin/review' }, (request) => {
            expect(request.query.state).to.equal('a');
            expect(request.query.count).to.equal('25');
            const start = Number(request.query.start);
            request.reply({ total: approved ? 25 : 26, items: start === 1 ? [metadata(101)] : approved ? [] : [metadata(126)] });
        }).as('page');
        cy.intercept('POST', '/api/video/admin/approve', (request) => {
            expect(request.headers['x-csrftoken']).to.equal('review-csrf-token');
            expect(request.body).to.deep.equal({ id: 126 });
            approved = true;
            request.reply({ id: 126, state: 'd', freeze_reason: '' });
        }).as('approve');
        mountReview();
        cy.wait('@page');
        cy.get('[data-cy=review-pending]').should('have.attr', 'aria-pressed', 'true');
        cy.get('[data-cy=video-row-actions][data-video-id=101]').should('exist');
        cy.get('[data-cy=review-pagination] [data-cy=report]').should('have.text', '1-25 / 26');
        cy.get('[data-cy=review-pagination] [data-cy=next]').click();
        cy.wait('@page').its('request.query.start').should('equal', '26');
        cy.get('[data-cy=video-row-actions][data-video-id=126]').click();
        cy.get('[data-cy=review-approve]').click();
        cy.wait('@approve');
        cy.closeElNotifications();
        cy.get('[data-cy=video-row-actions][data-video-id=101]').should('exist');
        cy.get('[data-cy=review-pagination] [data-cy=report]').should('have.text', '1-25 / 25');
    });

    it('freezes pending videos with a trimmed multiline reason and preserves a failed draft', () => {
        cy.intercept({ method: 'GET', pathname: '/api/video/admin/review' }, { items: [metadata(201)], total: 1 });
        cy.intercept('POST', '/api/video/admin/freeze', (request) => {
            expect(request.headers['content-type']).to.contain('application/json');
            expect(request.headers['x-csrftoken']).to.equal('review-csrf-token');
            expect(request.body).to.deep.equal({ id: 201, freeze_reason: 'first line\nsecond line' });
            request.reply({ statusCode: 503, body: { detail: 'Unavailable' } });
        }).as('freeze');
        mountReview();
        cy.get('[data-cy=video-row-actions][data-video-id=201]').click();
        cy.get('[data-cy=review-freeze]').click();
        cy.get('[data-cy=review-save-freeze]').should('be.disabled');
        cy.get('[data-cy=review-freeze-reason]').type('  first line{enter}second line  ');
        cy.get('[data-cy=review-save-freeze]').click();
        cy.wait('@freeze');
        cy.closeElNotifications();
        cy.get('[data-cy=review-freeze-reason]').should('have.value', '  first line\nsecond line  ');
        cy.get('[data-cy=review-save-freeze]').should('not.be.disabled');
    });

    it('opens the frozen group from its URL, edits its saved reason and approves', () => {
        let reason = 'Saved reason\n<script>plain text</script>';
        let unfrozen = false;
        cy.intercept({ method: 'GET', pathname: '/api/video/admin/review' }, (request) => {
            expect(request.query.state).to.equal('b');
            request.reply({ items: unfrozen ? [] : [metadata(301, 'b', reason)], total: unfrozen ? 0 : 1 });
        }).as('page');
        cy.intercept('GET', '/api/video/admin/detail/301', { statusCode: 500 }).as('detail');
        cy.intercept('POST', '/api/video/admin/freeze', (request) => {
            expect(request.body).to.deep.equal({ id: 301, freeze_reason: 'Updated reason' });
            reason = 'Updated reason';
            request.reply({ id: 301, state: 'b', freeze_reason: reason });
        }).as('freeze');
        cy.intercept('POST', '/api/video/admin/approve', (request) => {
            expect(request.body).to.deep.equal({ id: 301 });
            unfrozen = true;
            request.reply({ id: 301, state: 'd', freeze_reason: reason });
        }).as('approve');
        mountReview('/staff/video-review?state=b');
        cy.wait('@page');
        cy.get('[data-cy=review-frozen]').should('have.attr', 'aria-pressed', 'true');
        cy.get(TABLE).extractTableData().should((rows) => {
            expect(rows[0]?.at(-2)).to.equal('Freeze reason');
            expect(rows[1]?.at(-2)).to.equal('Saved reason\n<script>plain text</script>');
        });
        cy.get(`${TABLE} .review-freeze-reason`).should('have.css', 'white-space', 'pre-wrap').find('script').should('not.exist');
        cy.get('[data-cy=video-row-actions][data-video-id=301]').click();
        cy.get('[data-cy=review-approve]').should('exist');
        cy.get('[data-cy=review-freeze]').click();
        cy.get('[data-cy=review-freeze-reason]').should('have.value', 'Saved reason\n<script>plain text</script>').clear();
        cy.get('@detail.all').should('have.length', 0);
        cy.get('[data-cy=review-freeze-reason]').type('Updated reason');
        cy.get('[data-cy=review-save-freeze]').click();
        cy.wait('@freeze');
        cy.closeElNotifications();
        cy.get('.el-dialog').should('not.exist');
        cy.get(`${TABLE} tbody`).extractTableData().should((rows) => {
            expect(rows[0]?.at(-2)).to.equal('Updated reason');
        });
        cy.get('[data-cy=video-row-actions][data-video-id=301]').click();
        cy.get('[data-cy=review-approve]').click();
        cy.wait('@approve');
        cy.closeElNotifications();
        cy.get('[data-cy=video-row-actions]').should('not.exist');
        cy.get('[data-cy=review-pagination] [data-cy=report]').should('have.text', '0-0 / 0');
    });

    it('ignores a pending response after changing to the frozen group', () => {
        const pending = Promise.withResolvers<undefined>();
        cy.intercept({ method: 'GET', pathname: '/api/video/admin/review' }, async (request) => {
            if (request.query.state === 'a') {
                request.alias = 'pending';
                await pending.promise;
                request.reply({ items: [metadata(401)], total: 1 });
            } else {
                request.alias = 'frozen';
                request.reply({ items: [metadata(402, 'b')], total: 1 });
            }
        });
        mountReview();
        cy.get('[data-cy=review-frozen]').click();
        cy.wait('@frozen');
        cy.then(() => {
            pending.resolve(undefined);
        });
        cy.wait('@pending');
        cy.get('[data-cy=video-row-actions][data-video-id=402]').should('exist');
        cy.get('[data-cy=video-row-actions][data-video-id=401]').should('not.exist');
    });

    it('does not request or expose the list to a nonstaff user', () => {
        store.user.is_staff = false;
        cy.intercept({ method: 'GET', pathname: '/api/video/admin/review' }, { items: [], total: 0 }).as('page');
        mountReview();
        cy.contains('[role=alert]', 'Only staff').should('exist');
        cy.get('@page.all').should('have.length', 0);
        cy.get(TABLE).should('not.exist');
    });
});
