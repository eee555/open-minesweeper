import { h } from 'vue';
import { createMemoryHistory, createRouter } from 'vue-router';

import TournamentView from './TournamentView.vue';

import $axios from '@/http';
import i18n from '@/i18n';
import { TournamentState, TournamentSubclass } from '@/utils/ms_const';
import type { TournamentInfo } from '@/utils/tournaments';

function assertTournamentNames(names: string[]) {
    cy.get('.el-table:visible .el-table__row').should('have.length', names.length);
    cy.get('table:visible').getTable().should((rows) => {
        expect(rows.map((row) => row.Tournament)).to.have.members(names);
    });
}

function assertListFilters(category: string, subclasses: string[] = [], states: string[] = [], alias: `@${string}` = '@tournaments') {
    cy.wait(alias).then(({ request }) => {
        const params = new URL(request.url).searchParams;
        expect(params.get('category')).to.equal(category);
        expect(params.getAll('subclass')).to.deep.equal(subclasses);
        expect(params.getAll('state')).to.deep.equal(states);
    });
}

function assertActionRow() {
    cy.get('.tournament-list-actions button').should(($buttons) => {
        expect($buttons).to.have.length(2);
        const refresh = $buttons[0].getBoundingClientRect();
        const host = $buttons[1].getBoundingClientRect();
        expect($buttons[1].textContent).to.contain('Host a tournament');
        expect(host.left).to.be.at.least(refresh.right);
        expect(Math.abs((host.top + host.bottom) / 2 - (refresh.top + refresh.bottom) / 2)).to.be.lessThan(1);
    });
}

describe('<TournamentView />', () => {
    it('filters each tab, caches visits and refreshes only the current tab', () => {
        const tournaments: TournamentInfo[] = [
            { id: 1, name: 'Active GSC', subclass: TournamentSubclass.GSC, state: TournamentState.Normal },
            { id: 2, name: 'Past GSC', subclass: TournamentSubclass.GSC, state: TournamentState.Awarded },
            { id: 3, name: 'Past MiniGSC', subclass: TournamentSubclass.MiniGSC, state: TournamentState.Awarded },
            { id: 4, name: 'Active speed', subclass: TournamentSubclass.Weekly, state: TournamentState.Normal },
            { id: 5, name: 'Past speed', subclass: TournamentSubclass.Weekly, state: TournamentState.Awarded },
            { id: 6, name: 'Active efficiency', subclass: TournamentSubclass.WeeklyEff, state: TournamentState.Normal },
            { id: 7, name: 'Past efficiency', subclass: TournamentSubclass.WeeklyEff, state: TournamentState.Awarded },
            { id: 8, name: 'Active other', subclass: TournamentSubclass.General, state: TournamentState.Normal },
            { id: 9, name: 'Past other', subclass: TournamentSubclass.General, state: TournamentState.Awarded },
            { id: 10, name: 'Pending GSC', subclass: TournamentSubclass.GSC, state: TournamentState.Pending },
            { id: 11, name: 'Cancelled speed', subclass: TournamentSubclass.Weekly, state: TournamentState.Cancelled },
            { id: 12, name: 'Pending efficiency', subclass: TournamentSubclass.WeeklyEff, state: TournamentState.Pending },
            { id: 13, name: 'Cancelled other', subclass: TournamentSubclass.General, state: TournamentState.Cancelled },
        ];
        let requestCount = 0;
        let releaseRefresh!: () => void;
        const refreshResponse = new Promise<void>((resolve) => {
            releaseRefresh = resolve;
        });
        cy.mockPlayerNameFallback();
        cy.intercept('GET', '**/api/tournament/get_list*', (req) => {
            const params = new URL(req.url).searchParams;
            const category = params.get('category');
            const subclasses = params.getAll('subclass');
            const states = params.getAll('state');
            requestCount++;
            const body = tournaments.filter((item) => {
                if (category === 'normal' && item.state !== TournamentState.Normal) return false;
                if (category === 'other' && item.state !== TournamentState.Pending && item.state !== TournamentState.Cancelled) return false;
                return (subclasses.length === 0 || subclasses.includes(item.subclass ?? '')) && (states.length === 0 || states.includes(item.state ?? ''));
            });
            if (requestCount === 8) {
                req.alias = 'tournamentRefresh';
                return refreshResponse.then(() => {
                    req.reply({ body });
                });
            }
            req.reply({ body });
        }).as('tournaments');

        const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/tournament', component: { render: () => h('div') } }] });
        void router.push('/tournament');
        cy.wrap(router.isReady()).then(() => cy.mount(TournamentView, { global: { plugins: [router, i18n], config: { globalProperties: { $axios } } } }));
        assertListFilters('normal');
        assertActionRow();
        cy.get('[role=tab]').should(($tabs) => {
            expect([...$tabs].map((tab) => tab.textContent?.trim())).to.deep.equal(['Active', 'GSC', 'Speed Weekly', 'Efficiency Weekly', 'Other', 'Pending', 'Cancelled']);
        });
        assertTournamentNames(['Active GSC', 'Active speed', 'Active efficiency', 'Active other']);

        cy.contains('[role=tab]', /^GSC$/).click();
        assertListFilters('all', ['g', 'm']);
        assertTournamentNames(['Active GSC', 'Past GSC', 'Past MiniGSC', 'Pending GSC']);
        cy.contains('[role=tab]', /^Speed Weekly$/).click();
        assertListFilters('all', ['w']);
        assertTournamentNames(['Active speed', 'Past speed', 'Cancelled speed']);
        cy.contains('[role=tab]', /^Efficiency Weekly$/).click();
        assertListFilters('all', ['e']);
        assertTournamentNames(['Active efficiency', 'Past efficiency', 'Pending efficiency']);
        cy.contains('[role=tab]', /^Other$/).click();
        assertListFilters('all', ['u']);
        assertTournamentNames(['Active other', 'Past other', 'Cancelled other']);
        cy.contains('[role=tab]', /^Pending$/).click();
        assertListFilters('all', [], ['p']);
        assertTournamentNames(['Pending GSC', 'Pending efficiency']);
        cy.contains('[role=tab]', /^Cancelled$/).click();
        assertListFilters('all', [], ['c']);
        assertTournamentNames(['Cancelled speed', 'Cancelled other']);
        cy.contains('[role=tab]', /^GSC$/).click();
        assertTournamentNames(['Active GSC', 'Past GSC', 'Past MiniGSC', 'Pending GSC']);
        cy.then(() => expect(requestCount).to.equal(7));

        cy.then(() => tournaments.push({ id: 14, name: 'New GSC', subclass: TournamentSubclass.GSC, state: TournamentState.Cancelled }));
        cy.get('.tournament-list-refresh').should('have.length', 1).and('be.visible').click();
        cy.get('.tournament-list-refresh').should('be.disabled').find('.pi-refresh').should('have.class', 'pi-spin');
        cy.contains('[role=tab]', /^Active$/).click();
        assertTournamentNames(['Active GSC', 'Active speed', 'Active efficiency', 'Active other']);
        cy.get('.tournament-list-refresh').should('be.enabled');
        cy.then(() => {
            releaseRefresh();
        });
        assertListFilters('all', ['g', 'm'], [], '@tournamentRefresh');
        assertTournamentNames(['Active GSC', 'Active speed', 'Active efficiency', 'Active other']);
        cy.contains('[role=tab]', /^GSC$/).click();
        assertTournamentNames(['Active GSC', 'Past GSC', 'Past MiniGSC', 'Pending GSC', 'New GSC']);
        cy.get('.tournament-list-refresh').should('be.enabled');
        cy.then(() => expect(requestCount).to.equal(8));
        cy.viewport(360, 720);
        assertActionRow();
    });
});
