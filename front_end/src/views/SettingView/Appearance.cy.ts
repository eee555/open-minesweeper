import { defineComponent, h } from 'vue';

import Appearance from './Appearance.vue';

import SoftwareIcon from '@/components/widgets/SoftwareIcon.vue';
import i18n from '@/i18n';
import { local } from '@/store';
import { ViennaIconLegacy, ViennaIconNew } from '@/utils/assets';

describe('<Appearance /> local switches', () => {
    const originalLegacy = local.value.vienna_logo_legacy;
    const originalExperimental = local.value.experimental;
    const originalPreviewCellSize = local.value.videoPreviewCellSize;

    beforeEach(() => {
        local.value.vienna_logo_legacy = false;
        local.value.experimental = false;
        local.value.videoPreviewCellSize = 8;
    });

    afterEach(() => {
        local.value.vienna_logo_legacy = originalLegacy;
        local.value.experimental = originalExperimental;
        local.value.videoPreviewCellSize = originalPreviewCellSize;
    });

    it('persists both preferences and updates the RMV icon through labels and the keyboard', () => {
        cy.mount(defineComponent({
            expose: [],
            render: () => h('div', [h(Appearance), h(SoftwareIcon, { software: 'r', 'data-cy': 'rmv-icon-preview' })]),
        }), { global: { plugins: [i18n] } });
        cy.get('[data-cy=vienna-logo-switch] input').should('not.be.checked').and('have.attr', 'aria-label', 'RMV logo');
        cy.get('[data-cy=rmv-icon-preview]').should('have.attr', 'src', ViennaIconNew);
        cy.get('[data-cy=vienna-logo-switch]').click('left');
        cy.get('[data-cy=vienna-logo-switch] input').should('be.checked');
        cy.get('[data-cy=rmv-icon-preview]').should('have.attr', 'src', ViennaIconLegacy);
        cy.get('[data-cy=experimental-switch] input').should('not.be.checked').focus();
        cy.realPress('Space');
        cy.get('[data-cy=experimental-switch] input').should('be.checked');
        cy.window().its('localStorage').invoke('getItem', 'local').should((value: string | null) => {
            const settings = JSON.parse(value ?? '{}') as Record<string, unknown>;
            expect(settings).to.include({ vienna_logo_legacy: true, experimental: true });
        });
        cy.then(() => {
            local.value.vienna_logo_legacy = false;
            local.value.experimental = false;
        });
        cy.get('[data-cy=vienna-logo-switch] input').should('not.be.checked');
        cy.get('[data-cy=experimental-switch] input').should('not.be.checked');
        cy.get('[data-cy=rmv-icon-preview]').should('have.attr', 'src', ViennaIconNew);
    });

    it('persists the replay preview cell size in appearance settings', () => {
        cy.mount(Appearance, { global: { plugins: [i18n] } });
        cy.get('[data-cy=video-preview-cell-size]').should('have.value', '8').clear();
        cy.get('[data-cy=video-preview-cell-size]').type('12');
        cy.get('[data-cy=video-preview-cell-size]').blur();
        cy.window().its('localStorage').invoke('getItem', 'local').should((value: string | null) => {
            expect(JSON.parse(value ?? '{}') as Record<string, unknown>).to.have.property('videoPreviewCellSize', 12);
        });
    });
});
