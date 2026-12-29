import Results from './Results.vue';

import $axios from '@/http';
import i18n from '@/i18n';
import { toISODateTimeString } from '@/utils/datetime';
import { GeneralParticipant } from '@/utils/generalParticipant';
import type { GeneralColumn } from '@/utils/generalTournament';
import { hashRouter, installHashHistoryCleanup } from '@cy/support/hashHistory';

describe('<GeneralResults />', () => {
    installHashHistoryCleanup();

    it('renders video links and plain text, sorts dates, and leaves missing cells last', () => {
        cy.mockPlayerNameFallback();
        cy.intercept('GET', '**/api/video/infobulk*', { body: [] });
        const earlier = '2026-01-01T00:00:00Z';
        const later = '2026-02-01T00:00:00Z';
        const columns: GeneralColumn[] = [{ key: 'replay', label: 'Replay', type: 'video' }, { key: 'date', label: 'Date', type: 'date' }, { key: 'note', label: 'Note', type: 'string' }];
        const rows = [
            new GeneralParticipant({ id: 1, display_name: 'Later', rank: 1, row_data: { replay: { id: 456, text: 'Best replay' }, date: later, note: '<b>Plain text</b>' } }),
            new GeneralParticipant({ id: 2, display_name: 'Earlier', rank: 2, row_data: { date: earlier, note: '' } }),
            new GeneralParticipant({ id: 3, display_name: 'Missing', rank: 3 }),
        ];
        cy.mount(Results, { props: { rows, columns }, global: { plugins: [i18n, hashRouter()], config: { globalProperties: { $axios } } } });
        cy.get('tbody').extractTableData().should('deep.equal', [
            ['1', 'Later', '0', 'Best replay', toISODateTimeString(new Date(later)), '<b>Plain text</b>'],
            ['2', 'Earlier', '0', '--', toISODateTimeString(new Date(earlier)), ''],
            ['3', 'Missing', '0', '--', '--', '--'],
        ]);
        cy.contains('a', 'Best replay').should('have.attr', 'href', '#/video/456');
        cy.get('tbody b').should('not.exist');
        cy.get('[aria-label="Sort Date"]').click();
        cy.get('tbody').extractTableData().should((data) => {
            expect(data.map((row) => row[1])).to.deep.equal(['Earlier', 'Later', 'Missing']);
        });
    });

    it('displays native cells and external names, filters booleans and keeps nulls last in both sort directions', () => {
        cy.mockPlayerNameFallback();
        const columns: GeneralColumn[] = [{ key: 'qualified', label: 'Qualified', type: 'boolean' }, { key: 'value', label: 'Value', type: 'number' }];
        const rows = [
            new GeneralParticipant({ id: 1, user_id: 101, rank: 2, rank_score: 1, row_data: { qualified: false, value: { value: 0, text: 'Zero' } } }),
            new GeneralParticipant({ id: 2, display_name: 'External', rank: 1, rank_score: 2, row_data: { qualified: true, value: { value: 5, text: 'Five' } } }),
            new GeneralParticipant({ id: 3, display_name: 'Unsubmitted', row_data: {} }),
        ];
        cy.mount(Results, { props: { rows, columns, weight: 101 }, global: { plugins: [i18n, hashRouter()], config: { globalProperties: { $axios } } } });
        cy.wait('@playerNameFallbackUserInfoBulk');
        cy.get('tbody').extractTableData().should('deep.equal', [
            ['1', 'External', '2', 'True', 'Five', '68'],
            ['2', 'User#101', '1', 'False', 'Zero', '34'],
            ['--', 'Unsubmitted', '0', '--', '--', '0'],
        ]);
        cy.get('select[aria-label="Filter Qualified"]').select('false');
        cy.get('tbody').extractTableData().should('deep.equal', [['2', 'User#101', '1', 'False', 'Zero', '34']]);
        cy.get('select').select('');
        cy.get('[aria-label="Sort Value"]').click();
        cy.get('tbody').extractTableData().should((data) => {
            expect(data.map((row) => row[1])).to.deep.equal(['User#101', 'External', 'Unsubmitted']);
        });
        cy.get('[aria-label="Sort Value"]').click();
        cy.get('tbody').extractTableData().should((data) => {
            expect(data.map((row) => row[1])).to.deep.equal(['External', 'User#101', 'Unsubmitted']);
        });
    });
});
