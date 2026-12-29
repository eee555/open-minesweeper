import TournamentRanking from './TournamentRankingTable.vue';

import $axios from '@/http';
import i18n from '@/i18n';
import type { TournamentUserRankField, TournamentUserRankingRow } from '@/services/tournamentService';
import { hashRouter, installHashHistoryCleanup } from '@cy/support/hashHistory';

function rankingRow(userId: number, init: Partial<TournamentUserRankingRow> = {}): TournamentUserRankingRow {
    return {
        user_id: userId,
        score_current: 12.5,
        last_updated: '2099-01-01T00:00:00Z',
        score_total: 100,
        general_total: 0,
        gsc_total: 60,
        gsc_best: 123456007,
        minigsc_total: 30,
        minigsc_best: 234567008,
        weekly_total: 40,
        weekly_classic_total: 30,
        weekly_classic_best: 34567802612,
        weekly_nf_total: 5,
        weekly_nf_best: 45678902613,
        weekly_qwc_total: 3,
        weekly_qwc_best: 12345602614,
        weekly_qwc_nf_total: 2,
        weekly_qwc_nf_best: 23456702615,
        weekly_eff_total: 50,
        weekly_eff_best: 456.123456,
        weekly_eff_best_year: 2026,
        weekly_eff_best_week: 13,
        ...init,
    };
}

function mountTournamentRanking(initialPath = '/ranking/tournament', kind: 'overall' | 'gsc' | 'minigsc' | 'weekly' = 'overall') {
    const router = hashRouter({ initialPath });
    cy.wrap(router.isReady()).then(() => cy.mount(TournamentRanking, {
        props: { kind },
        global: {
            plugins: [i18n, router],
            config: {
                globalProperties: {
                    $axios,
                },
            },
        },
    }));
    return router;
}

function requestQuery(req: { url: string }) {
    const url = new URL(req.url);
    return {
        sortBy: url.searchParams.get('sort_by') as TournamentUserRankField,
        start: Number(url.searchParams.get('start')),
        end: Number(url.searchParams.get('end')),
    };
}

describe('<TournamentRanking />', () => {
    installHashHistoryCleanup();

    it('renders overall tournament ranking columns without duplicate classic totals', () => {
        cy.mockPlayerNameFallback();
        cy.intercept('GET', '**/api/tournament/user-ranking*', {
            body: {
                total: 1,
                data: [
                    rankingRow(101),
                ],
            },
        }).as('ranking');

        mountTournamentRanking();

        cy.wait('@ranking').its('request.query').should('include', {
            sort_by: 'score_current',
            start: '0',
            end: '20',
        });
        cy.wait('@playerNameFallbackUserInfoBulk');
        cy.get('body').should(($body) => {
            expect($body.find('.el-loading-mask:visible')).to.have.length(0);
        });
        cy.get('.ranking-table thead button').should('have.length', 7);
        cy.get('[data-sort-field="score_current"]').should('have.attr', 'aria-pressed', 'true');
        cy.get('.ranking-table thead .caret-wrapper, .ranking-table thead i, .ranking-table thead svg').should('not.exist');
        cy.contains('User#101').should('be.visible');
        cy.get('.ranking-table table').extractTableData().should('deep.equal', [
            ['', 'Real Name', 'Current', 'History Total', 'GSC Total', 'Mini GSC Total', 'Speed Weekly Total', 'Efficiency Weekly Total', 'Custom Total'],
            ['1', 'User#101', '12.50', '100', '60', '30', '40', '50', '0'],
        ]);
    });

    it('resets pagination when selecting another ranking field', () => {
        cy.mockPlayerNameFallback();
        const requests: ReturnType<typeof requestQuery>[] = [];
        cy.intercept('GET', '**/api/tournament/user-ranking*', (req) => {
            const query = requestQuery(req);
            requests.push(query);
            req.reply({
                body: {
                    total: 45,
                    data: [
                        rankingRow(query.start + 101, {
                            score_current: query.sortBy === 'gsc_best' ? 20 : 10,
                        }),
                    ],
                },
            });
        }).as('ranking');

        const router = mountTournamentRanking('/ranking/tournament?sort=score_current&page=2');
        cy.wait('@ranking').its('request.query').should('include', { sort_by: 'score_current', start: '20', end: '40' });
        cy.get('[data-sort-field="score_current"]').click();
        cy.get('.el-pager li.is-active').should(($page) => {
            expect($page.text().trim()).to.equal('2');
        });
        cy.get('[data-sort-field="weekly_eff_total"]').click();
        cy.wait('@ranking');
        cy.get('.el-pager li.is-active').should(($page) => {
            expect($page.text().trim()).to.equal('1');
        });
        cy.get('[data-sort-field="weekly_eff_total"]').should('have.attr', 'aria-pressed', 'true');
        cy.get('[data-sort-field="score_current"]').should('have.attr', 'aria-pressed', 'false');
        cy.get('[data-sort-field="gsc_total"]').focus();
        cy.realPress('Enter');
        cy.wait('@ranking').its('request.query').should('include', { sort_by: 'gsc_total', start: '0', end: '20' });
        cy.wrap(router).its('currentRoute.value.query').should('deep.equal', { sort: 'gsc_total', page: '1', page_size: '20' });

        cy.then(() => {
            expect(requests).to.deep.equal([
                { sortBy: 'score_current', start: 20, end: 40 },
                { sortBy: 'weekly_eff_total', start: 0, end: 20 },
                { sortBy: 'gsc_total', start: 0, end: 20 },
            ]);
        });
    });

    it('renders an empty state spanning all ranking columns', () => {
        cy.intercept('GET', '**/api/tournament/user-ranking*', { body: { total: 0, data: [] } }).as('ranking');
        mountTournamentRanking();
        cy.wait('@ranking');
        cy.contains('.base-table-empty', 'No tournament ranking data').should('have.attr', 'colspan', '8');
    });

    it('renders all nine weekly metrics and sorts each format without a format selector', () => {
        cy.mockPlayerNameFallback();
        cy.intercept('GET', '**/api/tournament/user-ranking*', { body: { total: 1, data: [rankingRow(101)] } }).as('ranking');
        mountTournamentRanking('/ranking/tournament/weekly', 'weekly');
        cy.wait('@ranking').its('request.query.sort_by').should('equal', 'weekly_total');
        cy.wait('@playerNameFallbackUserInfoBulk');
        cy.get('.ranking-table table').extractTableData().should('deep.equal', [
            ['', 'Real Name', 'Total', 'Classic Total', 'Classic Best', 'NF Total', 'NF Best', 'Strict NG Total', 'Strict NG Best', 'Strict NG NF Total', 'Strict NG NF Best'],
            ['1', 'User#101', '40', '30', '345.678 (2026-W12)', '5', '456.789 (2026-W13)', '3', '123.456 (2026-W14)', '2', '234.567 (2026-W15)'],
        ]);
        for (const field of ['weekly_nf_total', 'weekly_nf_best', 'weekly_qwc_total', 'weekly_qwc_best', 'weekly_qwc_nf_total', 'weekly_qwc_nf_best']) {
            cy.get(`[data-sort-field="${field}"]`).click();
            cy.wait('@ranking').its('request.query.sort_by').should('equal', field);
        }
    });

    it('renders the independent MiniGSC ranking', () => {
        cy.mockPlayerNameFallback();
        cy.intercept('GET', '**/api/tournament/user-ranking*', { body: { total: 1, data: [rankingRow(101)] } }).as('ranking');
        mountTournamentRanking('/ranking/tournament/minigsc', 'minigsc');
        cy.wait('@ranking').its('request.query.sort_by').should('equal', 'minigsc_total');
        cy.wait('@playerNameFallbackUserInfoBulk');
        cy.get('.ranking-table table').extractTableData().should('deep.equal', [
            ['', 'Real Name', 'Total', 'Best', 'Best Edition'],
            ['1', 'User#101', '30', '234.567', 'MiniGSC#8'],
        ]);
        cy.get('[data-sort-field="minigsc_best"]').click();
        cy.wait('@ranking').its('request.query.sort_by').should('equal', 'minigsc_best');
    });
});
