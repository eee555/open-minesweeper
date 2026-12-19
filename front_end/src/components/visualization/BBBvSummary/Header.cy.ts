import Header from './Header.vue';

import i18n from '@/i18n';
import { BBBvSummaryConfig } from '@/store';
import { pinia } from '@/store/create';
import { MS_Softwares } from '@/utils/ms_const';

const mountHeader = () => {
    cy.mount(Header, {
        global: {
            plugins: [i18n, pinia],
        },
    });
};

describe('<BBBvSummary Header />', () => {
    beforeEach(() => {
        cy.clearLocalStorage('bbbv-summary-config');
        Object.assign(BBBvSummaryConfig.value, { template: 'time', sortBy: 'timems', displayBy: 'time', sortDesc: false, softwareFilter: ['e', 'a', 'r', 'm'], zoom: 1, showIcon: 'software', newThresh: 1, newDateField: 'upload_time' });
    });

    it('persists template changes and exposes custom sorting controls', () => {
        mountHeader();

        cy.get('select[aria-label="Template"]').select('custom');

        cy.contains('Find min').should('be.visible');
        cy.contains('and display by').should('be.visible');
        cy.wrap(BBBvSummaryConfig).its('value.template').should('eq', 'custom');

        cy.contains('button', 'Find min').focus();
        cy.realPress('Space');
        cy.contains('Find max').should('be.visible');
        cy.wrap(BBBvSummaryConfig).its('value.sortDesc').should('eq', true);

        cy.get('select[aria-label="Sort by"]').select('ioe');
        cy.get('select[aria-label="Display by"]').select('file_size');

        cy.wrap(BBBvSummaryConfig).its('value.sortBy').should('eq', 'ioe');
        cy.wrap(BBBvSummaryConfig).its('value.displayBy').should('eq', 'file_size');
        cy.get('select[aria-label="Template"]').select('time');
        cy.get('select[aria-label="Sort by"]').should('not.exist');
        cy.get('select[aria-label="Display by"]').should('not.exist');
    });

    it('updates the software selection while keeping all software icons available', () => {
        BBBvSummaryConfig.value.softwareFilter = ['e', 'a', 'r', 'm'];
        mountHeader();
        cy.get('.checkbox-buttons--compact img').should('have.length', MS_Softwares.length);
        cy.get('.checkbox-buttons--compact img[src="/img/vibiter.ico"]').should('have.length', 1);
        cy.get('.checkbox-buttons--compact label').first().click();
        cy.wrap(BBBvSummaryConfig).its('value.softwareFilter').should('deep.equal', ['a', 'r', 'm']);
        cy.get('.checkbox-buttons--compact input[value=e]').should('not.be.checked').focus();
        cy.realPress('Space');
        cy.wrap(BBBvSummaryConfig).its('value.softwareFilter').should('deep.equal', ['a', 'r', 'm', 'e']);
        cy.get('.checkbox-buttons--compact input[value=v]').should('not.be.checked').closest('label').click();
        cy.wrap(BBBvSummaryConfig).its('value.softwareFilter').should('deep.equal', ['a', 'r', 'm', 'e', 'v']);
    });

    it('persists icon mode, new highlight settings, and zoom', () => {
        mountHeader();

        cy.get('select[aria-label="Icon"]').select('state');
        cy.wrap(BBBvSummaryConfig).its('value.showIcon').should('eq', 'state');
        cy.get('select[aria-label="Icon"]').select('');
        cy.wrap(BBBvSummaryConfig).its('value.showIcon').should('eq', '');

        cy.contains('uploaded').click();
        cy.wrap(BBBvSummaryConfig).its('value.newDateField').should('eq', 'end_time');

        cy.get('.el-input-number input').clear();
        cy.get('.el-input-number input').type('3');
        cy.get('.el-input-number input').blur();
        cy.wrap(BBBvSummaryConfig).its('value.newThresh').should('eq', 3);

        cy.get('[data-cy=zoomin]').click();
        cy.wrap(BBBvSummaryConfig).its('value.zoom').should('be.closeTo', 1.1, 0.001);
    });
});
