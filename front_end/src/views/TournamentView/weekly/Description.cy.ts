import Description from './Description.vue';

import i18n from '@/i18n';
import { WeeklyTournamentFormat } from '@/utils/weekly';

function mountDescription(tournamentFormat: WeeklyTournamentFormat = WeeklyTournamentFormat.Classic) {
    cy.mount(Description, {
        props: { tournamentFormat },
        global: { plugins: [i18n] },
    });
}

describe('<Weekly Description />', () => {
    afterEach(() => {
        i18n.global.locale.value = 'en';
    });

    it('defaults to the classic format', () => {
        mountDescription();
        cy.get('body').should('contain.text', 'Format: Classic.')
            .and('contain.text', 'Standard mode (NF included)');
    });

    it('explains eligibility for NF', () => {
        mountDescription(WeeklyTournamentFormat.NF);
        cy.get('body').should('contain.text', 'Format: NF.')
            .and('contain.text', 'Standard mode with 0 effective right clicks (NF)')
            .and('contain.text', 'The default scores are 60s');
    });

    it('explains eligibility for Strict NG', () => {
        mountDescription(WeeklyTournamentFormat.QWC);
        cy.get('body').should('contain.text', 'Format: Strict NG.')
            .and('contain.text', 'Strict NG mode (NF included; distinct from Speed NG)');
    });

    it('explains eligibility for Strict NG NF', () => {
        mountDescription(WeeklyTournamentFormat.QWCNF);
        cy.get('body').should('contain.text', 'Format: Strict NG NF.')
            .and('contain.text', 'Strict NG mode with 0 effective right clicks (NF; distinct from Speed NG)');
    });

    it('uses the upstream strict NG wording in Chinese', () => {
        i18n.global.locale.value = 'zh-cn';
        mountDescription(WeeklyTournamentFormat.QWCNF);
        cy.get('body').should('contain.text', '本场为强无猜NF赛制')
            .and('contain.text', '强无猜模式，且有效右键为 0（NF；不同于竞速无猜）')
            .and('contain.text', '局数不够的');
    });

    it('uses the upstream strict NG wording in Spanish', () => {
        i18n.global.locale.value = 'es';
        mountDescription(WeeklyTournamentFormat.QWC);
        cy.get('body').should('contain.text', 'Sin azar estricto')
            .and('not.contain.text', 'Sin adivinar estricto')
            .and('contain.text', 'NF incluido');
    });
});
