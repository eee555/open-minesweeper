import { defineComponent, h, shallowRef } from 'vue';

import CacheMigrationProgress from './CacheMigrationProgress.vue';

import i18n from '@/i18n';
import type { CacheMigrationProgress as Progress } from '@/services/database';

describe('local cache migration progress', () => {
    it('shows progress only during migration, blocks dismissal and disappears on completion or failure', () => {
        const progress = shallowRef<Progress | null>(null);
        cy.mount(defineComponent({ expose: [], render: () => (progress.value === null ? null : h(CacheMigrationProgress, { progress: progress.value })) }), { global: { plugins: [i18n] } });
        cy.get('.cache-migration-dialog').should('not.exist');
        cy.then(() => {
            progress.value = { completed: 0, total: 10 };
        });
        cy.get('.cache-migration-dialog').should('be.visible').and('contain.text', 'Updating local cache');
        cy.get('.cache-migration-dialog progress').should('have.attr', 'value', '0').and('have.attr', 'max', '10');
        cy.get('.cache-migration-dialog .el-dialog__headerbtn').should('not.exist');
        cy.realPress('Escape');
        cy.get('.cache-migration-dialog').should('be.visible');
        cy.get('.el-overlay').click('topLeft');
        cy.get('.cache-migration-dialog').should('be.visible');
        cy.then(() => {
            progress.value = { completed: 6, total: 10 };
        });
        cy.get('.cache-migration-dialog progress').should('have.attr', 'value', '6');
        cy.get('.cache-migration-dialog output').should('have.text', '6 / 10');
        cy.then(() => {
            progress.value = null;
        });
        cy.get('.cache-migration-dialog').should('not.exist');
    });

    it('shows a migration that started before the application mounted', () => {
        cy.mount(CacheMigrationProgress, { props: { progress: { completed: 4, total: 10 } }, global: { plugins: [i18n] } });
        cy.get('.cache-migration-dialog').should('be.visible');
        cy.get('.cache-migration-dialog output').should('have.text', '4 / 10');
    });
});
