import MedalArt from './MedalArt.vue';

import i18n from '@/i18n';
import { defaultMedalPalette } from '@/services/medalPalette';
import { resetMedalPalette, updateMedalPalette } from '@/services/medalPaletteStore';

describe('medal marks', () => {
    let initialDark = false;
    beforeEach(() => {
        resetMedalPalette();
        cy.document().then((document) => {
            initialDark = document.documentElement.classList.contains('dark');
            document.documentElement.classList.remove('dark');
        });
    });
    afterEach(() => {
        cy.document().then((document) => document.documentElement.classList.toggle('dark', initialDark));
    });
    it('colors the mark and stars by score tier in each theme and leaves the threshold unlined', () => {
        cy.mount(MedalArt, { props: { series: 'b', code: 'ability.time.b', stage: 10000, size: 72 }, global: { plugins: [i18n] } });
        cy.get('.medal-graphic').should('have.attr', 'data-score-tier', '2');
        cy.get('.medal-body').should('have.css', 'mask-image').and('contain', '/assets/medal-marks/breakthrough.webp?v=');
        cy.get('.medal-body').should('have.css', 'background-color', 'rgb(48, 108, 155)');
        cy.get('.plate .stage-number').should('have.text', '10').and('have.css', 'border-bottom-width', '0px');
        cy.get('.difficulty').should('have.css', 'mask-image').and('contain', '/difficulty/b.webp?v=');
        cy.get('.difficulty').should('have.css', 'background-color', 'rgb(48, 108, 155)');
        cy.document().then((document) => {
            document.documentElement.classList.add('dark');
        });
        cy.get('.medal-body').should('have.css', 'background-color', 'rgb(113, 180, 230)');
        cy.get('.difficulty').should('have.css', 'background-color', 'rgb(113, 180, 230)');
        cy.then(() => {
            const config = defaultMedalPalette();
            config.colors[1] = '#123456';
            updateMedalPalette(config);
        });
        cy.get('.medal-body').should('have.css', 'background-color', 'rgb(18, 52, 86)');
        cy.get('.difficulty').should('have.css', 'background-color', 'rgb(18, 52, 86)');
    });
    it('uses the NF mark and honors a threshold-specific color in corner mode', () => {
        const config = defaultMedalPalette();
        config.stages['ability.stnb.nf.e'] = { 100: '#AB3456' };
        updateMedalPalette(config);
        cy.mount(MedalArt, { props: { series: 'mn', code: 'ability.stnb.nf.e', stage: 100, size: 48, cornerPlate: true }, global: { plugins: [i18n] } });
        cy.get('.medal-body').should('have.css', 'mask-image').and('contain', '/assets/medal-marks/mastery-nf.webp?v=');
        cy.get('.difficulty').should('have.css', 'mask-image').and('contain', '/difficulty/e.webp?v=');
        cy.get('.medal-body').should('have.css', 'background-color', 'rgb(171, 52, 86)');
        cy.get('.difficulty').should('have.css', 'background-color', 'rgb(171, 52, 86)');
        cy.get('.corner-plate .stage-number').should('have.text', '100').and('have.css', 'border-bottom-width', '0px');
    });
    it('shows the linked sites in their original colors', () => {
        cy.mount(MedalArt, { props: { series: 'a', code: 'novice.saolei', stage: 1, size: 32 }, global: { plugins: [i18n] } });
        cy.get('img.medal-body').should('have.attr', 'src').and('contain', '/assets/medal-marks/saolei.webp?v=');
        cy.get<HTMLImageElement>('img.medal-body').should(($img) => {
            expect($img[0].naturalWidth).to.be.greaterThan(0);
        }).and('have.css', 'mask-image', 'none');
    });
    it('keeps the awarded year below the annual mark', () => {
        cy.mount(MedalArt, { props: { series: 'wt', code: 'weekly.2026.total', stage: 1, size: 32 }, global: { plugins: [i18n] } });
        cy.get('.medal-body').should('have.css', 'mask-image').and('contain', '/assets/medal-marks/weekly-speed-2026-total.webp?v=');
        cy.get('.medal-body').should('have.css', 'background-color', 'rgb(147, 93, 34)');
        cy.get('.annual-year').should('have.text', '2026');
        cy.get('.medal-graphic').should(($graphic) => {
            const art = $graphic.find('.art-stage')[0].getBoundingClientRect();
            const year = $graphic.find('.annual-year')[0].getBoundingClientRect();
            expect(year.top).to.be.at.least(art.bottom);
        });
    });
    it('keeps the default number row outside the centered body', () => {
        cy.mount(MedalArt, { props: { series: 'm', code: 'ability.stnb.e', stage: 100, size: 32 }, global: { plugins: [i18n] } });
        cy.get('.plate').should('have.text', '100');
        cy.get('.medal-graphic').should(($graphic) => {
            const art = $graphic.find('.art-stage')[0].getBoundingClientRect();
            const body = $graphic.find('.medal-body')[0].getBoundingClientRect();
            const number = $graphic.find('.plate')[0].getBoundingClientRect();
            expect(Math.abs(body.x + body.width / 2 - art.x - art.width / 2)).to.be.lessThan(1);
            expect(Math.abs(body.y + body.height / 2 - art.y - art.height / 2)).to.be.lessThan(1);
            expect(number.top).to.be.at.least(art.bottom);
        });
    });
    for (const size of [56, 64, 80]) {
        it(`starts a long corner number beside the icon without adding a row at ${size}px`, () => {
            cy.mount(MedalArt, { props: { series: 'h', code: 'shareholder.origin', stage: 100000, size, cornerPlate: true }, global: { plugins: [i18n] } });
            cy.get('.plate').should('not.exist');
            cy.get('.corner-plate').should('have.text', '100000').and('be.visible');
            cy.get('.medal-graphic').should(($graphic) => {
                const art = $graphic.find('.art-stage')[0].getBoundingClientRect();
                const number = $graphic.find('.corner-plate')[0].getBoundingClientRect();
                expect($graphic[0].getBoundingClientRect().height).to.be.closeTo(size, 1);
                expect(number.top).to.be.greaterThan(art.top + art.height / 2);
                expect(number.left).to.be.closeTo(art.right + 2, 1);
                expect(number.right).to.be.greaterThan(art.right);
                expect(number.bottom).to.be.closeTo(art.bottom, 3);
            });
        });
    }
    it('keeps a medal without a number at icon height in corner mode', () => {
        cy.mount(MedalArt, { props: { series: 'r', code: 'novice.realname', stage: 1, size: 48, cornerPlate: true }, global: { plugins: [i18n] } });
        cy.get('.medal-body').should('have.css', 'background-color', 'rgb(36, 114, 103)');
        cy.get('.corner-plate').should('not.exist');
        cy.get('.medal-graphic').invoke('outerHeight').should('be.closeTo', 48, 1);
    });
});
