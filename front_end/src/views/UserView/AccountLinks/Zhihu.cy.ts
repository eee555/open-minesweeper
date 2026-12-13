import App from './App.vue';
import ZhihuLink from './linking/ZhihuLink.vue';
import ZhihuPanel from './panels/ZhihuPanel.vue';
import { emptyLinks } from './testFixtures';

import { mountAccountLink, resetAccountLinkStore } from '@/components/accountlinks/testUtils';
import { AccountZhihu } from '@/utils/accountlinks';

const id = '000000000000000000000000000000ab';

describe('Zhihu account links', () => {
    it('shows both guide screenshots without requesting Zhihu', () => {
        cy.intercept('https://www.zhihu.com/**', () => {
            throw new Error('The guide must not query Zhihu');
        });
        mountAccountLink(ZhihuLink, { modelValue: '' });
        cy.get('[data-cy=zhihu-id-guide] summary').click();
        cy.get('[data-cy=zhihu-id-guide] img').should('have.length', 2).each(($img) => {
            cy.wrap($img).should('have.attr', 'alt').and('not.be.empty');
        });
        cy.contains('The account and ID in the screenshots are examples.').should('be.visible');
    });

    it('shows public verified profiles without offering guests a refresh', () => {
        resetAccountLinkStore(0, 1);
        cy.intercept('GET', '**/api/accountlink/1', { body: {
            ...emptyLinks,
            summary: [{ id: 1, platform: 'z', identifier: id, userprofile: 1, verified: true }],
            z: { id, parent: 1, name: 'Zhihu Name', url_token: 'current-profile', update_time: null },
        } }).as('links');
        mountAccountLink(App, { userId: 1 });
        cy.wait('@links');
        cy.get('[data-platform=z]').click();
        cy.contains('Zhihu Name').should('be.visible');
        cy.contains('a', 'Open Zhihu profile').should('have.attr', 'href', 'https://www.zhihu.com/people/current-profile');
        cy.contains('button', 'Refresh Zhihu profile').should('not.exist');
        cy.get('[data-cy=zhihu-profile-missing]').should('be.visible');
    });

    it('localizes a failed profile task while preserving the verified ID and allowing retry', () => {
        cy.intercept('POST', `**/api/accountlink/zhihu/${id}/refresh`, { statusCode: 202, body: { id: 'task', status: 'SUCCESSFUL', return_value: { type: 'error', object: 'zhihu', category: 'rate_limit' } } }).as('refresh');
        const refresh = cy.spy().as('complete');
        mountAccountLink(ZhihuPanel, { owner: true, verified: true, info: new AccountZhihu({ id, parent: 1, name: '', url_token: '', update_time: null }), onRefresh: refresh });
        cy.contains(id).should('be.visible');
        cy.contains('button', 'Refresh Zhihu profile').click();
        cy.wait('@refresh');
        cy.contains('Zhihu or Reader is temporarily rate limiting requests.').should('be.visible');
        cy.closeElNotifications();
        cy.contains(id).should('be.visible');
        cy.contains('button', 'Refresh Zhihu profile').should('be.enabled');
        cy.get('@complete').should('not.have.been.called');
    });

    it('does not refresh another account page after switching away from a pending profile update', () => {
        resetAccountLinkStore(1, 1);
        cy.clock(Date.now(), ['setTimeout', 'clearTimeout']);
        cy.intercept('GET', '**/api/accountlink/1', { body: {
            ...emptyLinks,
            summary: [{ id: 1, platform: 'z', identifier: id, userprofile: 1, verified: true }],
            z: { id, parent: 1, name: '', url_token: '', update_time: null },
        } }).as('links');
        cy.intercept('POST', `**/api/accountlink/zhihu/${id}/refresh`, { statusCode: 202, body: { id: 'task', status: 'READY', return_value: null } }).as('refresh');
        cy.intercept('GET', '**/api/accountlink/zhihu/tasks/task', { body: { id: 'task', status: 'SUCCESSFUL', return_value: { status: 'UPDATED', update_time: '2026-12-12T00:00:00Z' } } }).as('task');
        mountAccountLink(App, { userId: 1 });
        cy.wait('@links');
        cy.get('[data-platform=z]').click();
        cy.contains('button', 'Refresh Zhihu profile').click();
        cy.wait('@refresh');
        cy.get('[data-platform=B]').click();
        cy.tick(4000);
        cy.get('@task.all').should('have.length', 0);
        cy.get('@links.all').should('have.length', 1);
    });
});
