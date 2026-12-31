import { defineComponent, h, reactive } from 'vue';
import type { Plugin } from 'vue';
import { createI18n } from 'vue-i18n';

import PublicTournament from './PublicTournament.vue';

import $axios from '@/http';
import i18n from '@/i18n';
import { globalNow } from '@/utils/datetime';
import { TournamentState } from '@/utils/ms_const';
import { Tournament, TournamentParticipant } from '@/utils/tournaments';
import type { VideoAbstract } from '@/utils/videoabstract';
import { FakeDirectoryHandle, setDirectoryPicker } from '@cy/support/autoUploader';

function mountTournament(index = 0, state = TournamentState.Normal, translations: Plugin = i18n) {
    const data = reactive({
        tournament: new Tournament({ id: 7, name: 'Test tournament', state, start_time: '2000-01-01', end_time: '2099-01-01' }),
        participants: [new TournamentParticipant({ id: 10, tournament_id: 7, user_id: 99, start_time: new Date('2000-01-01'), end_time: new Date('2099-01-01') })],
        index,
    });
    const refreshParticipants = cy.stub().as('refreshParticipants').resolves();
    const Host = defineComponent({
        setup: () => () => h(PublicTournament<TournamentParticipant>, {
            ...data, loading: false, autoUploaderEnabled: true, autoUploaderFilter: () => true, refreshParticipants,
        }, {
            description: () => h('p', 'Description'),
            participationGuide: () => h('p', 'Registration'),
            autoUploaderFilter: () => h('span', 'Custom filter'),
            allSummary: ({ onParticipantSelect }: { onParticipantSelect: (item: TournamentParticipant) => void }) => h('button', { onClick: () => {
                onParticipantSelect(data.participants[0]);
            } }, 'Player row'),
            personalSummary: ({ videos }: { videos: VideoAbstract[] }) => h('p', { 'data-cy': 'summary-count' }, `Videos: ${videos.length}`),
        }),
    });
    cy.mount(Host, { global: { plugins: [translations], config: { globalProperties: { $axios } } } });
    return data;
}

describe('<PublicTournament />', () => {
    beforeEach(() => {
        cy.mockPlayerNameFallback();
    });
    afterEach(() => {
        setDirectoryPicker();
    });

    it('shows only the participant tab until registration and separates the two refresh actions', () => {
        cy.intercept('GET', '**/api/tournament/get_videos/participant*', { body: [] }).as('videos');
        const data = mountTournament(-1);
        cy.get('#tab-personal').should('not.exist');
        cy.get('.auto-uploader').should('not.exist');
        cy.contains('h3.tournament-section-heading', 'Automatic replay upload').should('not.exist');
        cy.contains('Export all video stats').should('not.exist');
        cy.get('[data-cy=participants-refresh]').click();
        cy.get('@refreshParticipants').should('have.been.calledOnce');
        cy.get('@videos.all').should('have.length', 0);

        cy.then(() => {
            data.index = 0;
        });
        cy.wait('@videos');
        cy.contains('h3.tournament-section-heading', 'Automatic replay upload').should('be.visible');
        cy.contains('.tournament-auto-upload a', 'Upload guide').should('be.visible').
            and('have.attr', 'href').and('match', /\/(en\/)?guide\/tournament#auto-upload$/);
        cy.contains('.tournament-auto-upload a', 'Upload guide').should('have.attr', 'target', '_blank').and('have.attr', 'rel', 'noopener noreferrer');
        cy.get('#tab-personal').click();
        cy.get('[data-cy=summary-count]').should('be.visible');
        cy.get('[data-cy=personal-score-refresh]').click();
        cy.wait('@videos');
        cy.get('@refreshParticipants').should('have.been.calledOnce');
        cy.contains('Management').should('not.exist');
        cy.then(() => {
            data.index = -1;
        });
        cy.get('#tab-personal').should('not.exist');
        cy.get('#tab-participants').should('have.class', 'is-active');
        cy.get('.tournament-auto-upload').should('not.be.visible');
    });

    for (const { locale, browserLanguage } of [
        { locale: 'zh-cn', browserLanguage: 'en-US' },
        { locale: 'en', browserLanguage: 'zh-CN' },
    ]) {
        it(`leaves upload guide language selection to VitePress for interface language ${locale}`, () => {
            const path = '/docs/guide/tournament#auto-upload';
            const translations = createI18n({ legacy: false, locale, messages: i18n.global.messages.value });
            cy.window().then((win) => {
                cy.stub(win.navigator, 'languages').value([browserLanguage]);
                cy.stub(win.navigator, 'language').value(browserLanguage);
            });
            cy.intercept('GET', '**/api/tournament/get_videos/participant*', { body: [] }).as('videos');
            mountTournament(0, TournamentState.Normal, translations);
            cy.wait('@videos');
            cy.get('.tournament-auto-upload a').should('be.visible').and('have.attr', 'href').and('satisfy', (href: string) => href.endsWith(path));
            cy.then(() => {
                translations.global.locale.value = locale === 'en' ? 'zh-cn' : 'en';
            });
            cy.get('.tournament-auto-upload a').should('have.attr', 'href').and('satisfy', (href: string) => href.endsWith(path));
        });
    }

    it('blocks upload while fetching videos and blocks refresh while watching, across tab switches', () => {
        const started = cy.stub().as('videosStarted');
        let release!: () => void;
        const gate = new Promise<void>((resolve) => {
            release = resolve;
        });
        cy.intercept('GET', '**/api/tournament/get_videos/participant*', (req) => {
            started();
            return gate.then(() => {
                req.reply({ body: [] });
            });
        }).as('videos');
        setDirectoryPicker(new FakeDirectoryHandle());
        mountTournament();
        cy.get('@videosStarted').should('have.been.calledOnce');
        cy.contains('button', 'Select folder').should('be.disabled');
        cy.then(() => {
            release();
        });
        cy.wait('@videos');
        cy.contains('button', 'Select folder').click();
        cy.contains('.el-dialog button', 'Upload new replays only').click();
        cy.contains('Auto-upload active: videos').should('be.visible');
        cy.get('[data-cy=personal-score-refresh]').should('be.disabled');
        cy.get('#tab-personal').click();
        cy.get('#tab-participants').click();
        cy.contains('Auto-upload active: videos').should('be.visible');
        cy.get('@showDirectoryPicker').should('have.been.calledOnce');
        cy.contains('button', 'Pause').click();
        cy.get('[data-cy=personal-score-refresh]').should('be.enabled');
    });

    it('keeps finished tournament data accessible and exports only after awards', () => {
        cy.intercept('GET', '**/api/tournament/get_videos/participant*', { body: [] }).as('videos');
        cy.intercept('GET', '**/api/tournament/get_videos/tournament*', { body: { videos: [], next_cursor: null, total: 0 } }).as('allVideos');
        const data = mountTournament();
        cy.wait('@videos');
        cy.then(() => {
            data.tournament.endDate = new Date(globalNow.value.getTime() - 1000);
        });
        cy.get('#tab-personal').should('be.visible');
        cy.contains('Registration').should('not.exist');
        cy.get('.auto-uploader').should('not.be.visible');
        cy.contains('h3.tournament-section-heading', 'Automatic replay upload').should('not.be.visible');
        cy.contains('Export all video stats').should('not.exist');
        cy.then(() => {
            data.tournament.state = TournamentState.Awarded;
        });
        cy.get('[data-cy=all-participants-tabs]').should('be.visible');
        cy.contains('button', 'Export all video stats').should('have.length', 1).click();
        cy.wait('@allVideos');
        cy.contains('button', 'Player row').click();
        cy.get('[data-cy=all-participants-tabs] #tab-10').should('have.class', 'is-active').and('contain.text', 'User#99');
        cy.get('[data-cy=summary-count]').should('be.visible');
        cy.contains('Download videos').should('not.exist');
    });
});
