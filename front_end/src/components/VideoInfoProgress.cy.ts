import { defineComponent, h } from 'vue';

import VideoInfoProgress from './VideoInfoProgress.vue';

import i18n from '@/i18n';
import { serviceConfig } from '@/services/store';
import { fetchVideoInfos } from '@/services/videoInfoService';
import { hashRouter, installHashHistoryCleanup } from '@cy/support/hashHistory';
import { mockVideoInfo } from '@cy/support/videoInfo';

describe('<VideoInfoProgress />', () => {
    installHashHistoryCleanup();

    it('keeps global background progress visible across navigation without moving content', () => {
        cy.clock(0, ['setTimeout', 'clearTimeout']);
        serviceConfig.value.videoInfoBatchSize = 1;
        serviceConfig.value.videoInfoBatchDelay = 500;
        const metadata = mockVideoInfo([{ id: 91001 }, { id: 91002 }]);
        const router = hashRouter({ initialPath: '/player/7/videos' });
        cy.mount(defineComponent({
            expose: [],
            render: () => h('div', [
                h('button', { onClick: () => {
                    void fetchVideoInfos(metadata);
                } }, 'Load'),
                h('button', { onClick: () => {
                    void router.push('/ranking');
                } }, 'Other page'),
                h('button', { onClick: () => {
                    void router.push('/player/7/videos');
                } }, 'Videos'),
                h('header', { style: { position: 'relative', height: '36px' } }, [h(VideoInfoProgress)]),
                h('div', { 'data-cy': 'progress-content' }, 'Content'),
            ]),
        }), { global: { plugins: [i18n, router] } });
        let contentTop = 0;
        cy.get('[data-cy=progress-content]').then(($content) => {
            contentTop = $content[0].getBoundingClientRect().top;
        });
        cy.contains('button', 'Load').click();
        cy.get('[role=progressbar]').should('be.visible').and('have.attr', 'aria-valuenow', '0').and('have.attr', 'aria-valuemax', '2');
        cy.get('[data-cy=progress-content]').should(($content) => {
            expect($content[0].getBoundingClientRect().top).to.equal(contentTop);
        });
        cy.get('[role=dialog], .el-overlay').should('not.exist');
        cy.contains('button', 'Other page').click();
        cy.get('[role=progressbar]').should('be.visible');
        cy.tick(500);
        cy.wait('@parsedVideoInfo');
        cy.contains('button', 'Videos').click();
        cy.get('[role=progressbar]').should('have.attr', 'aria-valuenow', '1').and('have.attr', 'aria-valuemax', '2');
        cy.tick(500);
        cy.wait('@parsedVideoInfo');
        cy.get('[role=progressbar]').should('not.exist');
        cy.contains('button', 'Load').click();
        cy.get('[role=progressbar]').should('not.exist');
        cy.get('@parsedVideoInfo.all').should('have.length', 2);
    });

    afterEach(() => {
        serviceConfig.value.videoInfoBatchSize = 100;
        serviceConfig.value.videoInfoBatchDelay = 250;
    });
});
