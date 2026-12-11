import tinycolor from 'tinycolor2';

import Top1Ranking from './Top1Ranking.vue';

import $axios from '@/http';
import i18n from '@/i18n';
import type { TopRecords } from '@/services/topRankingService';
import { colorThemes } from '@/store/color';
import { pinia } from '@/store/create';
import { hashRouter, installHashHistoryCleanup } from '@cy/support/hashHistory';
import { mockVideoInfo } from '@cy/support/videoInfo';

const records: TopRecords = {
    'std:bt': { videos: [{ value: 1000, video_id: 7001 }, { value: 9000, video_id: 7002 }] },
    'std:bb': { videos: [{ value: 5.55555, video_id: 7002 }] },
    'std:bs': { videos: [{ value: 2, video_id: 7003 }] },
    'nf:bt': { videos: [{ value: 0, video_id: 7004 }] },
    'nf:bb': { videos: [{ value: 1, video_id: 7005 }] },
    'nf:bs': { videos: [{ value: 1, video_id: 7006 }] },
};

function mountRanking(initialPath = '/ranking/speed/top1') {
    const router = hashRouter({ initialPath });
    cy.wrap(router.isReady()).then(() => {
        cy.mount(Top1Ranking, { props: { colored: true }, global: { plugins: [i18n, pinia, router], config: { globalProperties: { $axios } } } });
    });
    return router;
}

describe('<Top1Ranking />', () => {
    installHashHistoryCleanup();
    beforeEach(() => {
        cy.mockPlayerNameFallback();
        mockVideoInfo([7001, 7002, 7003, 7004, 7005, 7006].map((id) => ({ id, software: 'e' })));
    });

    it('renders twelve grouped first scores and links, colors singles, and synchronizes sort, NF and pagination', () => {
        cy.intercept('GET', '**/api/speedranking/top/top1/rank*', { count: 41, players: [{ player_id: 42, records }] }).as('ranking');
        const router = mountRanking();
        cy.wait('@ranking').its('request.query').should('include', { level: 'sum', stat: 't', nf: 'false', start: '0', end: '20' });
        cy.get('.top1-ranking-table thead').extractTableData().should('deep.equal', [
            ['#', 'Player', 'Beginner', 'Intermediate', 'Expert', 'Sum'],
            ['Time', 'Bvs', 'Stnb', 'Time', 'Bvs', 'Stnb', 'Time', 'Bvs', 'Stnb', 'Time', 'Bvs', 'Stnb'],
        ]);
        cy.get('.top1-ranking-table tbody').extractTableData().should((rows) => {
            expect(rows[0]?.slice(2)).to.deep.equal(['1.000', '5.556', '72.000', '999.999', '0.000', '0.000', '999.999', '0.000', '0.000', '2000.998', '5.556', '72.000']);
        });
        cy.get('tbody [data-field=bt] a').should('have.attr', 'href', '#/video/7001');
        cy.get('tbody [data-field=bb]').should('have.attr', 'title', '5.55555').and('have.css', 'background-color', tinycolor(colorThemes.bvs.value.getColor(5.55555)).toRgbString());
        cy.get('tbody [data-field=bt]').should('have.css', 'background-color', tinycolor(colorThemes.btime.value.getColor(1)).toRgbString());
        cy.get('tbody [data-field=bs]').should('have.css', 'background-color', tinycolor(colorThemes.stnb.value.getColor(72)).toRgbString());
        cy.get('tbody [data-field^=sum]').should(($cells) => {
            expect([...$cells].every((cell) => cell.style.backgroundColor === '' && cell.querySelector('a') === null)).to.equal(true);
        });
        cy.get('.base-pagination [data-cy=next]').click();
        cy.wait('@ranking').its('request.query').should('include', { start: '20', end: '40' });
        cy.get('.nf-toggle input').check();
        cy.wait('@ranking').its('request.query').should('include', { nf: 'true', start: '0', end: '20' });
        cy.get('.top1-ranking-table tbody').extractTableData().should((rows) => {
            expect(rows[0]?.[2]).to.equal('0.000');
            expect(rows[0]?.[11]).to.equal('1999.998');
        });
        cy.get('thead [data-field=es]').click();
        cy.wait('@ranking').its('request.query').should('include', { level: 'e', stat: 's', nf: 'true' });
        cy.wrap(router).its('currentRoute.value.query').should('include', { sort: 'es', nf: '1', start: '1' });
    });

    it('opens a deep link and refreshes after a failed request', () => {
        cy.intercept('GET', '**/api/speedranking/top/top1/rank*', { statusCode: 500 }).as('failed');
        mountRanking('/ranking/speed/top1?sort=sums&nf=1&start=21&page_size=20');
        cy.wait('@failed').its('request.query').should('include', { level: 'sum', stat: 's', nf: 'true', start: '20', end: '40' });
        cy.get('[role=alert]').should('be.visible');
        cy.intercept('GET', '**/api/speedranking/top/top1/rank*', { count: 41, players: [{ player_id: 42, records }] }).as('retry');
        cy.get<ComponentWrapper<typeof Top1Ranking>>('@vue').then((wrapper) => wrapper.vm.refresh());
        cy.wait('@retry');
        cy.get('[role=alert]').should('not.exist');
        cy.get('.top1-ranking-table tbody').extractTableData().should((rows) => {
            expect(rows[0]?.[0]).to.equal('21');
            expect(rows[0]?.[13]).to.equal('36.000');
        });
    });
});
