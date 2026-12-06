import { h } from 'vue';

import Footer from '@/components/Footer.vue';
import $axios from '@/http';
import i18n from '@/i18n';
import { serviceConfig } from '@/services/store';
import { local } from '@/store';
import { TournamentState, TournamentSubclass } from '@/utils/ms_const';
import { hashRouter, installHashHistoryCleanup } from '@cy/support/hashHistory';
import { mockVideoInfo, seedVideoInfoCache } from '@cy/support/videoInfo';

const fixedNow = new Date('2026-07-22T12:00:00Z').getTime();
const fullDay = 86400000;

const latestUpdatesResponse = {
    101: JSON.stringify({
        state: 'c',
        software: 'e',
        time: '2026-07-22T08:00:00Z',
        player_id: 7,
        level: 'e',
        mode: '00',
        timems: 59987,
        bv: 151,
        cl: 250,
        ce: 170,
    }),
    102: JSON.stringify({
        state: 'd',
        software: 'a',
        time: '2026-07-22T09:00:00Z',
        player_id: 8,
        level: 'i',
        mode: '00',
        right_ce: 0,
        flag: 0,
        timems: 40234,
        bv: 82,
        cl: 140,
        ce: 96,
    }),
};

const newsVideoRows = [{ id: 301, software: 'e' }, { id: 302, software: 'a' }];

const newsEvents = [
    {
        id: 'news-pb-1',
        category: 'pb',
        occurred_at: fixedNow - 3600000,
        player_id: 7,
        payload: {
            field: 'std:b:10',
            old: { timems: 12340, video_id: 101, rank: 8 },
            new: { timems: 9876, video_id: 102, rank: 3 },
        },
    },
    {
        id: 'news-lsf-1',
        category: 'lsf',
        occurred_at: fixedNow - 7200000,
        player_id: 8,
        payload: {
            video_id: 301,
            video_ids: [301, 302],
            old: { lsf: 3200.5, rank: 40 },
            new: { lsf: 4100.25, rank: 28 },
        },
    },
    {
        id: 'news-eff-1',
        category: 'eff',
        occurred_at: fixedNow - 10800000,
        player_id: 7,
        payload: {
            field: 'thrp:i',
            old: { value: 0.8, video_id: 101, rank: 8, count: null, timems: null },
            new: { value: 0.9, video_id: 102, rank: 3, count: null, timems: null },
        },
    },
];

function normalTournamentResponse() {
    return [
        {
            id: 401,
            name: { en: 'Upcoming Cup' },
            subclass: TournamentSubclass.GSC,
            data: { order: 401, token: 'G00401' },
            start_time: new Date(fixedNow + 2 * fullDay + 3 * 3600000 + 4 * 60000 + 5000).toISOString(),
            end_time: new Date(fixedNow + 3 * fullDay).toISOString(),
            state: TournamentState.Normal,
            host_id: 1,
        },
        {
            id: 402,
            name: { en: 'Ongoing Cup' },
            subclass: TournamentSubclass.Weekly,
            data: { year: 2099, week: 42, tournament_format: 'c' },
            start_time: new Date(fixedNow - fullDay).toISOString(),
            end_time: new Date(fixedNow + 3 * 3600000 + 4 * 60000 + 5000).toISOString(),
            state: TournamentState.Normal,
            host_id: 1,
        },
        {
            id: 403,
            name: { en: 'Finished Cup' },
            subclass: TournamentSubclass.GSC,
            data: { order: 403, token: 'G00403' },
            start_time: new Date(fixedNow - 3 * fullDay).toISOString(),
            end_time: new Date(fixedNow - 2 * 3600000 - 3 * 60000 - 4000).toISOString(),
            state: TournamentState.Normal,
            host_id: 1,
        },
    ];
}

function mountGlobal() {
    return {
        plugins: [i18n, hashRouter()],
        config: {
            globalProperties: {
                $axios,
            },
        },
    };
}

function mockHomeQueueRequests() {
    const newest = Object.entries(latestUpdatesResponse).map(([id, json]) => ({ id: Number(id), ...JSON.parse(json) as Record<string, unknown> }));
    const metadata = mockVideoInfo([...newest, ...newsVideoRows]);
    seedVideoInfoCache([...newest, ...newsVideoRows]);
    cy.intercept({ method: 'GET', pathname: '/api/video/updates/latest' }, { body: { next_since: fixedNow,
        since_index: newest.length + 1,
        items: [
            { id: 103 },
            ...metadata.slice(0, newest.length),
        ] } }).as('newestQueue');
    cy.intercept({ method: 'GET', pathname: '/api/video/review_queue' }, { body: [] }).as('reviewQueue');
    cy.intercept({ method: 'GET', pathname: '/api/tournament/get_list' }, { body: normalTournamentResponse() }).as('normalTournaments');
    cy.intercept({ method: 'GET', pathname: '/api/news/events' }, { body: newsEvents }).as('newsEvents');
}

function configureUserInfoService() {
    serviceConfig.value.userInfoBatchDelay = 0;
    serviceConfig.value.userInfoBatchSize = 100;
    serviceConfig.value.userInfoLastUpdate = 0;
}

function mountHomeView() {
    cy.then(() => import('./App.vue')).then(({ default: App }) => {
        cy.mount({
            render: () => h('main', {
                class: 'home-test-layout',
                style: { container: 'home-layout / inline-size', display: 'flex', flexDirection: 'column', height: '700px', overflow: 'auto' },
            }, [h(App), h(Footer)]),
        }, { global: mountGlobal() });
    });
    cy.tick(0);
}

describe('HomeView components', () => {
    installHashHistoryCleanup();

    beforeEach(() => {
        local.value.language = 'en';
        cy.viewport(1280, 800);
        cy.clock(fixedNow, ['Date']);
        cy.clearLocalStorage();
        configureUserInfoService();
        mockHomeQueueRequests();
        cy.mockPlayerNameFallback();
    });

    it('renders the real home queue components in the expected tab layout', () => {
        mountHomeView();

        cy.get('.home-content .el-tabs').should('have.length', 1);
        cy.get('.home-news-tabs .el-tabs__item').should('have.length', 5);
        cy.get('.home-news-tabs .el-tabs__item').last().should('have.text', 'Latest');
        cy.get('.home-news-tabs .el-tabs__item button').should('not.exist');
        cy.get('.home-news-refresh').should('have.length', 1).and('be.visible');
        cy.get('.home-news-refresh').then(($button) => {
            cy.get('.home-news-tabs .el-tabs__item').last().should(($tab) => {
                const [button] = $button.toArray();
                const [tab] = $tab.toArray();
                const buttonRect = button.getBoundingClientRect();
                const tabRect = tab.getBoundingClientRect();
                expect(Math.abs(buttonRect.top - tabRect.top), '与 tab 同一行').to.be.lessThan(12);
                expect(buttonRect.left, '位于 tab 项右侧').to.be.greaterThan(tabRect.right);
            });
        });
        cy.contains('.home-news-tabs .el-tabs__item', 'News').should('be.visible');
        cy.contains('.home-news-tabs .el-tabs__item', 'PB').should('be.visible');
        cy.contains('.home-news-tabs .el-tabs__item', 'LSF').should('be.visible');
        cy.contains('.home-news-tabs .el-tabs__item', 'Eff').should('be.visible');
        cy.wait('@newsEvents');
        cy.get('[data-cy=news-pb]').should('contain.text', 'broke the Beginner 10 PB: 12.340(8) → 9.876(3)');
        cy.get('[data-cy=news-lsf]').should('contain.text', '\'s LSF: 3200.50(40) → 4100.25(28)');
        cy.get('[data-cy=news-eff]').should('contain.text', 'broke the ThrP Intermediate record: 0.800(8) → 0.900(3)');
        cy.get('[data-cy=news-lsf] .news-sentence .video-preview-link').should('have.length', 2);
        cy.contains('.normal-tournament-card', 'Active Tournaments').should('be.visible');
        cy.contains('.home-news-tabs .el-tabs__item', 'News').should('have.class', 'is-active');
        cy.get('#tab-review').should('not.exist');
        cy.wait('@normalTournaments');
        cy.get('@newestQueue.all').should('have.length', 0);
        cy.get('@reviewQueue.all').should('have.length', 0);
    });

    it('loads the latest modified videos and skips deleted records', () => {
        seedVideoInfoCache([{ id: 103, timems: 12345 }]);
        mountHomeView();
        cy.get('#tab-newest').click();

        cy.wait('@newestQueue').its('request.query').should('deep.equal', { since: '0' });
        cy.contains('.el-tabs__item', 'Latest').should('be.visible');
        cy.contains('table:visible', '59.987').should('be.visible');
        cy.contains('table:visible', '151').should('be.visible');
        cy.contains('table:visible', '2.517').should('be.visible');
        cy.contains('table:visible', '40.234').should('be.visible');
        cy.contains('table:visible', '2.038').should('be.visible');
        cy.get('#pane-newest table').getTable().should((rows) => {
            expect(JSON.stringify(rows[0])).to.contain('59.987');
            expect(JSON.stringify(rows[1])).to.contain('40.234');
            expect(JSON.stringify(rows)).not.to.contain('12.345');
        });
    });

    it('refreshes incrementally, replaces repeated IDs and removes deleted videos', () => {
        let refreshCount = 0;
        const fixtures = [
            { id: 101, ...JSON.parse(latestUpdatesResponse[101]) as Record<string, unknown> },
            { id: 102, ...JSON.parse(latestUpdatesResponse[102]) as Record<string, unknown> },
            ...newsVideoRows,
            { id: 104, timems: 4444 },
        ];
        mockVideoInfo(fixtures, 'videoMetadata', (id) => id !== 101 || refreshCount < 2);
        seedVideoInfoCache(fixtures);
        const changed = { id: 101, player: 11, upload_time: '2026-07-22T08:00:00Z', state: 'a', ongoing_tournament: false };
        const added = { id: 104, player: 12, upload_time: '2026-07-22T07:00:00Z', state: 'c', ongoing_tournament: false };
        const unchanged = { id: 102, player: 8, upload_time: '2026-07-22T09:00:00Z', state: 'd', ongoing_tournament: false };
        const batches = [
            { next_since: fixedNow + 1000, since_index: 2, items: [added, changed, unchanged] },
            { next_since: fixedNow + 2000, since_index: 2, items: [{ id: changed.id }, { ...added, state: 'd', player: 13 }, unchanged] },
            { next_since: fixedNow + 2000, since_index: 1, items: [{ id: changed.id }, { ...added, state: 'd', player: 13 }, unchanged] },
        ];
        mountHomeView();
        cy.get('#tab-newest').click();
        cy.wait('@newestQueue');
        cy.wait('@parsedVideoInfo');
        cy.get('#pane-newest table').extractTableData().should((table) => {
            expect(table.slice(1)).to.have.length(2);
        });
        cy.intercept({ method: 'GET', pathname: '/api/video/updates/latest' }, (request) => {
            request.reply({ body: batches[refreshCount++] });
        }).as('videoUpdates');

        cy.get('.home-news-refresh', { timeout: 6000 }).should('be.enabled').click();
        cy.wait('@videoUpdates').its('request.query').should('deep.equal', { since: String(fixedNow) });
        cy.wait('@parsedVideoInfo');
        cy.get('#pane-newest table').extractTableData().should((table) => {
            const rows = table.slice(1);
            expect(rows).to.have.length(3);
            expect(JSON.stringify(rows[0])).to.contain('4.444');
            expect(JSON.stringify(rows[1])).to.contain('59.987');
            expect(JSON.stringify(rows[2])).to.contain('40.234');
        });
        cy.get('#pane-newest a[href="#/player/11"]').should('have.length', 1);

        cy.get('.home-news-refresh', { timeout: 6000 }).should('be.enabled').click();
        cy.wait('@videoUpdates').its('request.query').should('deep.equal', { since: String(fixedNow + 1000) });
        cy.wait('@parsedVideoInfo');
        cy.get('#pane-newest table').extractTableData().should((table) => {
            const rows = table.slice(1);
            expect(rows).to.have.length(2);
            expect(JSON.stringify(rows[0])).to.contain('4.444');
            expect(JSON.stringify(rows[1])).to.contain('40.234');
        });
        cy.get('#pane-newest a[href="#/player/13"]').should('have.length', 1);

        cy.get('.home-news-refresh', { timeout: 6000 }).should('be.enabled').click();
        cy.wait('@videoUpdates').its('request.query').should('deep.equal', { since: String(fixedNow + 2000) });
        cy.wait('@parsedVideoInfo');
        cy.get('#pane-newest table').extractTableData().should((table) => {
            expect(table.slice(1)).to.have.length(2);
        });
        cy.get('@newestQueue.all').should('have.length', 1);
    });

    it('loads normal tournaments with relative state times', () => {
        mountHomeView();

        cy.wait('@normalTournaments').its('request.query').should('deep.equal', { category: 'normal' });
        cy.get('.normal-tournament-card .card-title a').should('have.attr', 'href', '/#/tournament');
        cy.contains('.normal-tournament-name a', 'Upcoming Cup').
            should('be.visible').
            and('have.attr', 'href', '/#/tournament/401');
        cy.contains('.normal-tournament-name a', 'Ongoing Cup').
            should('be.visible').
            and('have.attr', 'href', '/#/tournament/402');
        cy.contains('.normal-tournament-name a', 'Finished Cup').
            should('be.visible').
            and('have.attr', 'href', '/#/tournament/403');
        cy.contains('.normal-tournament-card .text-warning', 'starts in 2d 03:04:05').should('be.visible');
        cy.contains('.normal-tournament-card .text-danger', 'ends in 03:04:05').should('be.visible');
        cy.contains('.normal-tournament-card .text-success', 'ended 02:03:04 ago').should('be.visible');
        cy.get('[data-cy=refresh-normal-tournaments]').click();
        cy.wait('@normalTournaments').its('request.query').should('deep.equal', { category: 'normal' });
    });

    it('shows tournaments, contact links and friendly links in sidebar order', () => {
        mountHomeView();

        cy.get('.home-sidebar > section > .card-title').should(($titles) => {
            expect([...$titles].map((title) => title.textContent?.trim())).to.deep.equal(['Active Tournaments', 'Contact', 'Links']);
        });
        for (const [label, href] of [
            ['GitHub', 'https://github.com/eee555/saolei_website'],
            ['Gitee', 'https://gitee.com/ee55/saolei_website'],
            ['Discord', 'https://discord.gg/ks8ngPX5bT'],
            ['QQ', 'https://qm.qq.com/q/WLLhhUfpOq'],
            ['Mineracer', 'https://mineracer.com/'],
            ['扫雷网 saolei.wang', 'http://saolei.wang'],
            ['Authoritative Minesweeper', 'https://minesweepergame.com'],
            ['Minesweeper.Online', 'https://minesweeper.online'],
            ['扫雷联萌 League of Minesweeper', 'http://tapsss.com'],
            ['Scoreganizer', 'https://scoreganizer.net'],
        ] as const) {
            cy.contains('.home-sidebar a', label).should('have.attr', 'href', href).
                and('have.attr', 'target', '_blank').and('have.attr', 'rel', 'noopener noreferrer');
        }
    });

    it('fills the available height on wide layouts and stacks naturally on narrow layouts', () => {
        cy.intercept({ method: 'GET', pathname: '/api/news/events' }, {
            body: Array.from({ length: 60 }, (_, index) => ({ ...newsEvents[index % newsEvents.length], id: `layout-${index}` })),
        }).as('longNews');
        mountHomeView();
        cy.wait('@longNews');

        cy.get('.home-news-tabs > .el-tabs__content').should(($content) => {
            expect($content[0].clientHeight).to.be.greaterThan(240);
            expect($content[0].scrollHeight).to.be.greaterThan($content[0].clientHeight);
        });
        cy.get('.home-test-layout').should(($layout) => {
            expect($layout[0].scrollHeight).to.be.at.most($layout[0].clientHeight + 1);
        });

        cy.viewport(640, 800);
        cy.get('.home-sidebar').should(($sidebar) => {
            const tabs = $sidebar.prev('.home-news-tabs-wrapper');
            expect(tabs).to.have.length(1);
            expect($sidebar[0].getBoundingClientRect().top).to.be.at.least(tabs[0].getBoundingClientRect().bottom);
        });
        cy.get('.home-test-layout').should(($layout) => {
            expect($layout[0].scrollHeight).to.be.greaterThan($layout[0].clientHeight);
        });
        cy.contains('.home-friendly-links-card a', 'Scoreganizer').scrollIntoView();
        cy.contains('.home-friendly-links-card a', 'Scoreganizer').should('be.visible');
    });

    it('loads news lazily, only for tabs that have been opened', () => {
        mountHomeView();

        cy.wait('@newsEvents');
        cy.get('@newsEvents.all').should('have.length', 1);

        cy.contains('.home-news-tabs .el-tabs__item', 'PB').click();
        cy.wait('@newsEvents');
        cy.get('@newsEvents.all').should('have.length', 2);

        cy.contains('.home-news-tabs .el-tabs__item', 'LSF').click();
        cy.wait('@newsEvents');
        cy.get('@newsEvents.all').should('have.length', 3);

        cy.contains('.home-news-tabs .el-tabs__item', 'Eff').click();
        cy.wait('@newsEvents');
        cy.get('@newsEvents.all').should('have.length', 4);

        cy.contains('.home-news-tabs .el-tabs__item', 'News').click();
        cy.get('.home-news-tabs .el-tabs__item.is-active').should('contain.text', 'News');
        cy.get('[data-cy=news-pb]').should('exist');
        cy.get('@newsEvents.all').should('have.length', 4);
        cy.get('@newestQueue.all').should('have.length', 0);

        cy.get('#tab-newest').click();
        cy.wait('@newestQueue');
        cy.contains('.home-news-tabs .el-tabs__item', 'News').click();
        cy.get('#tab-newest').click();
        cy.get('@newestQueue.all').should('have.length', 1);
        cy.get('@reviewQueue.all').should('have.length', 0);
    });

    it('refreshes only the active news tab from the header button', () => {
        mountHomeView();

        cy.wait('@newsEvents').its('request.query.category').should('eq', 'all');
        cy.get('@newsEvents.all').should('have.length', 1);
        cy.get('.home-news-refresh').should('be.visible');
        cy.get('.home-news-refresh').click();
        cy.wait('@newsEvents').its('request.query.category').should('eq', 'all');
        cy.get('@newsEvents.all').should('have.length', 2);

        cy.contains('.home-news-tabs .el-tabs__item', 'PB').click();
        cy.wait('@newsEvents').its('request.query.category').should('eq', 'pb');
        cy.get('@newsEvents.all').should('have.length', 3);
        cy.get('.home-news-refresh').should('not.be.disabled');
        cy.get('.home-news-refresh').click();
        cy.wait('@newsEvents').its('request.query.category').should('eq', 'pb');
        cy.get('@newsEvents.all').should('have.length', 4);
    });
});
