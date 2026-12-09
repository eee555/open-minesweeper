import MedalPaletteSettings from './MedalPaletteSettings.vue';

import i18n from '@/i18n';
import { resetMedalPalette } from '@/services/medalPaletteStore';

describe('medal palette settings', () => {
    const originalLocale = i18n.global.locale.value;
    beforeEach(() => {
        i18n.global.locale.value = 'en';
        resetMedalPalette();
    });
    afterEach(() => {
        i18n.global.locale.value = originalLocale;
    });
    it('lists the single-difficulty medal series and renders all five tiers for the selected series', () => {
        cy.mount(MedalPaletteSettings, { global: { plugins: [i18n] } });
        cy.get('.medal-colors select option').should('have.length', 24);
        cy.get('.medal-colors select').select('ability.stnb.nf.e');
        cy.get('.medal-colors .medal-graphic').should('have.length', 5);
        cy.get('.medal-colors .medal-body').first().should('have.css', 'mask-image').and('contain', '/assets/medal-marks/mastery-nf.webp?v=1');
        cy.get('.medal-colors .medal-body').should(($marks) => {
            const colors = $marks.toArray().map((mark) => Cypress.$(mark).css('background-color'));
            expect(new Set(colors).size).to.equal(5);
        });
        cy.get('.medal-colors .difficulty').first().should('have.css', 'mask-image').and('contain', '/difficulty/e.webp?v=1');
    });
    it('applies a complete HEX value without waiting for blur', () => {
        cy.mount(MedalPaletteSettings, { global: { plugins: [i18n] } });
        cy.get('.palette-row .hex').first().clear();
        cy.get('.palette-row .hex').first().type('#123456');
        cy.get('.palette-row .medal-body').first().should('have.css', 'background-color', 'rgb(18, 52, 86)');
        cy.get('.medal-colors [role=status]').should('have.text', 'Personal colors saved in this browser.');
    });
});
