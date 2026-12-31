import CellDialog from './CellDialog.vue';

import i18n from '@/i18n';
import type { GeneralCell, GeneralCellType } from '@/utils/generalTournament';

function mountCell(type: GeneralCellType | 'rank' | 'rank_score', value: GeneralCell | number) {
    cy.mount(CellDialog, { props: { title: 'Result', type, value, onSave: cy.stub().as('save'), onClose: cy.stub().as('close') }, global: { plugins: [i18n] } });
}
function enterValue(selector: string, value: string) {
    cy.get(selector).clear();
    cy.get(selector).type(value);
}

describe('<GeneralCellDialog />', () => {
    it('edits strings without trimming whitespace and rejects overlong cell text', () => {
        mountCell('string', 'Original');
        enterValue('[data-cy=cell-value]', 'x'.repeat(41));
        cy.contains('button', 'Confirm').click();
        cy.get('[role=alert]').should('contain.text', 'Check the cell value');
        cy.get('@save').should('not.have.been.called');
        enterValue('[data-cy=cell-value]', ' edited ');
        cy.contains('button', 'Confirm').click();
        cy.get('@save').should('have.been.calledOnceWithExactly', ' edited ');
    });

    it('keeps false distinct from null and can explicitly clear a boolean cell', () => {
        mountCell('boolean', false);
        cy.get('[data-cy=cell-value]').should('not.be.checked');
        cy.contains('button', 'Confirm').click();
        cy.get('@save').should('have.been.calledWithExactly', false);
        cy.get('[data-cy=cell-empty]').check();
        cy.get('[data-cy=cell-value]').should('be.disabled');
        cy.contains('button', 'Confirm').click();
        cy.get('@save').should('have.been.calledWithExactly', null);
    });

    for (const type of ['video', 'number'] as const) {
        it(`edits the ${type} value and display text together`, () => {
            mountCell(type, null);
            cy.get('[data-cy=cell-empty]').should('be.checked').uncheck();
            enterValue('[data-cy=cell-value]', type === 'video' ? '123' : '12.5');
            enterValue('[data-cy=cell-text]', 'Shown text');
            cy.contains('button', 'Confirm').click();
            cy.get('@save').should('have.been.calledOnceWithExactly', type === 'video' ? { id: 123, text: 'Shown text' } : { value: 12.5, text: 'Shown text' });
        });
    }

    it('preserves the instant represented by a date and uses the project datetime picker', () => {
        mountCell('date', '2026-01-02T03:04:05.000Z');
        cy.get('[data-cy=cell-date] .el-date-editor').should('be.visible');
        cy.contains('button', 'Confirm').click();
        cy.get('@save').should('have.been.calledOnceWithExactly', '2026-01-02T03:04:05.000Z');
    });

    for (const type of ['rank', 'rank_score'] as const) {
        it(`edits ${type} without exposing a null option`, () => {
            mountCell(type, 1);
            cy.get('[data-cy=cell-empty]').should('not.exist');
            enterValue('[data-cy=cell-value]', type === 'rank' ? '2' : '0');
            cy.contains('button', 'Confirm').click();
            cy.get('@save').should('have.been.calledOnceWithExactly', type === 'rank' ? 2 : 0);
        });
    }
});
