import ResultEntry from './ResultEntry.vue';

import $axios from '@/http';
import i18n from '@/i18n';
import { local, store } from '@/store';
import { pinia } from '@/store/create';
import { GeneralParticipant } from '@/utils/generalParticipant';
import type { GeneralColumn, GeneralResultInput } from '@/utils/generalTournament';
import { TournamentState, TournamentSubclass } from '@/utils/ms_const';
import { Tournament, TournamentParticipant } from '@/utils/tournaments';
import type { TournamentInfo } from '@/utils/tournaments';
import { hashRouter, installHashHistoryCleanup } from '@cy/support/hashHistory';

const info: TournamentInfo = {
    id: 42,
    host_id: 99,
    subclass: TournamentSubclass.General,
    state: TournamentState.Normal,
    weight: 100,
    start_time: '2000-01-01T00:00:00Z',
    end_time: '2000-01-02T00:00:00Z',
    data: { name: { en: 'Custom' }, description: { en: 'Rules' }, row_type: [], registration_mode: 'fixed', participant_duration: null },
};
const columns: GeneralColumn[] = [{ key: 'note', label: 'Note', type: 'string' }, { key: 'flag', label: 'Qualified', type: 'boolean' }];
const saved = () => new GeneralParticipant({ id: 1, user_id: 0, display_name: 'A', rank: 2, rank_score: 5, row_data: { note: 'Saved', flag: false } });
function mountEditor(rowType: GeneralColumn[] = columns, results: GeneralParticipant[] = [saved()], blocked = false, tournamentInfo: TournamentInfo = info, saveColumns = cy.stub().as('saveColumns').resolves()) {
    const tournament = new Tournament({ ...tournamentInfo, data: { name: { en: 'Custom' }, description: { en: 'Rules' }, registration_mode: 'fixed', participant_duration: null, row_type: rowType } });
    cy.mount(ResultEntry, {
        props: { tournament, participants: results.length ? results : ['A', 'B', 'C'].map((name, index) => new TournamentParticipant({ id: index + 1, display_name: name })), results, blocked, refresh: cy.stub().as('refresh').resolves(), saveColumns, onTask: cy.stub().as('task') },
        global: { plugins: [pinia, i18n, hashRouter()], config: { globalProperties: { $axios } } },
    });
}
function importResults(rowType: GeneralColumn[], results: GeneralResultInput[]) {
    cy.get('[data-cy=general-results-file]').selectFile({ contents: Cypress.Buffer.from(JSON.stringify({ tournament_id: 42, row_type: rowType, results })), fileName: 'results.json', mimeType: 'application/json' }, { force: true });
}
function confirmDialog(selector: string) {
    cy.contains(`${selector} button`, 'Confirm').click();
    cy.shouldBeAbsentOrHidden(selector);
}
function editText(selector: string, value: string) {
    cy.get(selector).clear();
    cy.get(selector).type(value);
}

describe('<GeneralResultEntry />', () => {
    installHashHistoryCleanup();
    let originalDark = false;
    beforeEach(() => {
        originalDark = local.value.darkmode;
        cy.mockPlayerNameFallback();
        store.login({ id: 99, username: 'host', realname: 'Host' });
    });
    afterEach(() => {
        local.value.darkmode = originalDark;
        cy.document().then((document) => document.documentElement.classList.toggle('dark', originalDark));
        store.logout();
    });

    it('combines column attributes and result cells in one draft while keeping identities and points read-only', () => {
        mountEditor();
        cy.get('[data-cy=general-results-editor] > table > thead').extractTableData().should((rows) => {
            expect(rows).to.have.length(4);
            expect(rows[0]).to.deep.equal(['Key', 'rank', 'user_id / display_name', 'rank_score', 'note', 'flag', '--']);
            expect(rows[1]).to.deep.equal(['Column label', 'Rank', 'Real Name', 'Raw score', 'Note', 'Qualified', 'Points']);
            expect(rows[2]).to.deep.equal(['Type', 'Number', 'Player', 'Number', 'String', 'Boolean', 'Number']);
        });
        cy.get('[data-cy=general-results-editor] tbody').extractTableData().should('deep.equal', [['1', '2', 'A', '5', 'Saved', 'False', '100']]);
        cy.get('[data-cy=general-results-editor] tbody td').eq(1).find('button').should('not.exist');
        cy.get('[data-cy=general-results-editor] tbody td').last().find('button').should('not.exist');
        cy.get('[data-cy=general-results-editor] input, [data-cy=general-results-editor] select').should('not.exist');
        cy.get('[data-cy=general-results-save]').should('have.length', 1).and('be.disabled');
        cy.get('[data-cy=general-columns-save]').should('not.exist');
    });

    it('edits a result only after dialog confirmation and saves no unchanged column definitions', () => {
        cy.intercept('POST', '**/api/tournament/general/results', { body: {} }).as('save');
        mountEditor();
        cy.get('[aria-label="Edit raw score 1"]').click();
        editText('[data-cy=cell-value]', '7');
        cy.contains('[data-cy=general-cell-dialog] button', 'Cancel').click();
        cy.shouldBeAbsentOrHidden('[data-cy=general-cell-dialog]');
        cy.get('[data-cy=general-results-save]').should('be.disabled');
        cy.get('[aria-label="Edit raw score 1"]').click();
        editText('[data-cy=cell-value]', '7');
        confirmDialog('[data-cy=general-cell-dialog]');
        cy.get('@save.all').should('have.length', 0);
        cy.get('[data-cy=general-results-save]').click();
        cy.wait('@save').its('request.body').should('include', { tournament_id: 42, user_id: null, display_name: 'A', rank: 2, rank_score: 7 });
        cy.get('@saveColumns').should('not.have.been.called');
    });

    it('requires imported column definitions, keeps a valid draft on invalid import and shares the JSON toggle', () => {
        mountEditor();
        cy.get('[data-cy=general-results-file]').selectFile({ contents: Cypress.Buffer.from(JSON.stringify({ tournament_id: 42, results: [] })), fileName: 'old.json', mimeType: 'application/json' }, { force: true });
        cy.get('[role=alert]').should('contain.text', 'Invalid JSON');
        cy.get('[data-cy=general-results-editor] tbody').extractTableData().should('deep.equal', [['1', '2', 'A', '5', 'Saved', 'False', '100']]);
        importResults(columns, [{ user_id: null, display_name: 'A', rank: 1, rank_score: 0, row_data: { note: 'Draft', flag: false } }]);
        cy.get('[role=alert]').should('not.exist');
        cy.get('[data-cy=general-results-view]').click();
        cy.get('[data-cy=general-results-draft] code').should(($code) => {
            const document: unknown = JSON.parse($code.text());
            expect(document).to.deep.equal({ tournament_id: 42, row_type: columns, results: [{ user_id: null, display_name: 'A', rank: 1, rank_score: 0, row_data: { note: 'Draft', flag: false } }] });
        });
        cy.get('[data-cy=general-saved-results] code').should('contain.text', 'Saved');
        cy.get('[data-cy=general-result-panes] table').should('not.exist');
    });

    it('does not post equivalent imported columns even if their object properties have a different order', () => {
        cy.intercept('POST', '**/api/tournament/general/results', { body: {} }).as('save');
        mountEditor();
        const reorderedProperties = columns.map((column) => ({ type: column.type, label: column.label, key: column.key }));
        importResults(reorderedProperties, [{ user_id: null, display_name: 'A', rank: 1, rank_score: 0, row_data: {} }]);
        cy.get('[data-cy=general-results-save]').click();
        cy.wait('@save');
        cy.get('@saveColumns').should('not.have.been.called');
    });

    it('saves changed columns before any rows and keeps the draft after column moderation fails', () => {
        const calls: string[] = [];
        const saveColumns = cy.stub().as('saveColumns');
        saveColumns.onFirstCall().callsFake(() => Promise.reject(new Error('moderation rejected')));
        saveColumns.onSecondCall().callsFake(() => {
            calls.push('columns'); return Promise.resolve();
        });
        cy.intercept('POST', '**/api/tournament/general/results', (request) => {
            calls.push('row'); request.reply({ body: {} });
        }).as('save');
        mountEditor([], [], false, info, saveColumns);
        importResults([{ key: 'note', label: 'New label', type: 'string' }], [{ user_id: null, display_name: 'A', rank: 1, rank_score: 1, row_data: { note: 'Draft' } }]);
        cy.get('[data-cy=general-results-save]').click();
        cy.get('.el-notification--error').should('be.visible');
        cy.get('@save.all').should('have.length', 0);
        cy.closeElNotifications();
        cy.get('[data-cy=general-results-editor] tbody').extractTableData().should('deep.equal', [['1', '1', 'A', '1', 'Draft', '100']]);
        cy.get('[data-cy=general-results-save]').click();
        cy.wait('@save');
        cy.then(() => expect(calls).to.deep.equal(['columns', 'row']));
    });

    it('retries only failed and remaining rows without repeating successful column or row saves', () => {
        cy.intercept('POST', '**/api/tournament/general/results', { statusCode: 500, body: { detail: 'Temporary failure' } }).as('failedSave');
        cy.intercept({ method: 'POST', url: '**/api/tournament/general/results', times: 1 }, { body: {} }).as('firstSave');
        mountEditor([], []);
        importResults([{ key: 'note', label: 'Note', type: 'string' }], ['A', 'B', 'C'].map((name) => ({ user_id: null, display_name: name, rank: 1, rank_score: 1, row_data: {} })));
        cy.get('[data-cy=general-results-save]').click();
        cy.wait('@firstSave').its('request.body.display_name').should('eq', 'A');
        cy.wait('@failedSave').should(({ request, response }) => {
            expect(request.body).to.include({ display_name: 'B' });
            expect(response?.statusCode).to.equal(500);
        });
        cy.get('@refresh').should('have.been.calledOnce');
        cy.get('.el-notification--error').should('be.visible');
        cy.closeElNotifications();
        cy.intercept('POST', '**/api/tournament/general/results', { body: {} }).as('retriedSave');
        cy.get('[data-cy=general-results-save]').should('be.enabled').click();
        cy.wait('@retriedSave').its('request.body.display_name').should('eq', 'B');
        cy.wait('@retriedSave').its('request.body.display_name').should('eq', 'C');
        cy.get('@refresh').should('have.been.calledTwice');
        cy.get('[data-cy=general-results-save]').should('be.disabled');
        cy.get('@saveColumns').should('have.been.calledOnce');
        cy.get('@firstSave.all').should('have.length', 1);
        cy.get('@failedSave.all').should('have.length', 1);
        cy.get('@retriedSave.all').should('have.length', 2);
    });

    it('moves renamed keys and deletes column data in the draft before sending it', () => {
        cy.intercept('POST', '**/api/tournament/general/results', { body: {} }).as('save');
        mountEditor();
        cy.get('[aria-label="Edit Key 1"]').click();
        editText('[data-cy=column-key]', 'memo');
        confirmDialog('[data-cy=general-column-dialog]');
        cy.get('[aria-label="Delete Qualified"]').click();
        cy.get('[data-cy=general-results-view]').click();
        cy.get('[data-cy=general-results-draft] code').should(($code) => {
            const document = JSON.parse($code.text()) as { results: GeneralResultInput[] };
            expect(document.results[0].row_data).to.deep.equal({ memo: 'Saved' });
        });
        cy.get('[data-cy=general-saved-results] code').should('contain.text', '"flag": false');
        cy.get('[data-cy=general-results-save]').click();
        cy.wait('@save').its('request.body.row_data').should('deep.equal', { memo: 'Saved' });
        cy.get('@saveColumns').should('have.been.calledOnceWithExactly', [{ key: 'memo', label: 'Note', type: 'string' }]);
    });

    it('preserves values after a type change and blocks saving until incompatible cells are corrected', () => {
        cy.intercept('POST', '**/api/tournament/general/results', { body: {} }).as('save');
        mountEditor();
        cy.get('[aria-label="Edit Type 1"]').click();
        cy.get('[data-cy=column-type]').select('number');
        confirmDialog('[data-cy=general-column-dialog]');
        cy.get('[data-cy=general-results-save]').click();
        cy.get('[role=alert]').should('contain.text', 'Check the column definitions and cell values');
        cy.get('@saveColumns').should('not.have.been.called');
        cy.get('[data-cy=general-results-view]').click();
        cy.get('[data-cy=general-results-draft] code').should('contain.text', '"note": "Saved"');
        cy.get('[data-cy=general-results-view]').click();
        cy.get('[aria-label="Edit Note 1"]').click();
        cy.get('[data-cy=cell-empty]').uncheck();
        editText('[data-cy=cell-value]', '12.5');
        editText('[data-cy=cell-text]', '12.500');
        confirmDialog('[data-cy=general-cell-dialog]');
        cy.get('[data-cy=general-results-save]').click();
        cy.wait('@save').its('request.body.row_data.note').should('deep.equal', { value: 12.5, text: '12.500' });
    });

    it('allows adding, moving and deleting columns through dialogs before approval', () => {
        cy.intercept('POST', '**/api/tournament/general/results', { body: {} }).as('save');
        mountEditor([], [], false, { ...info, state: TournamentState.Pending });
        cy.get('[data-cy=general-column-add]').click();
        editText('[data-cy=column-key]', 'first');
        editText('[data-cy=column-label]', 'First');
        confirmDialog('[data-cy=general-column-dialog]');
        cy.get('[data-cy=general-column-add]').click();
        editText('[data-cy=column-key]', 'second');
        editText('[data-cy=column-label]', 'Second');
        confirmDialog('[data-cy=general-column-dialog]');
        cy.get('[aria-label="Move left"]').last().click();
        cy.get('[aria-label="Delete First"]').click();
        cy.get('[data-cy=general-results-save]').click();
        cy.get('@saveColumns').should('have.been.calledOnceWithExactly', [{ key: 'second', label: 'Second', type: 'string' }]);
        cy.get('@save.all').should('have.length', 0);
    });

    it('keeps both JSON panes on the page theme and does not lose the draft when toggling views', () => {
        mountEditor();
        cy.get('[data-cy=general-results-view]').click();
        for (const { dark, background } of [{ dark: false, background: 'rgb(255, 255, 255)' }, { dark: true, background: 'rgb(20, 20, 20)' }]) {
            cy.document().then((document) => {
                document.documentElement.classList.toggle('dark', dark); local.value.darkmode = dark;
            });
            cy.get('[data-cy=general-result-panes] .result-json').should('have.length', 2).each(($pane) => {
                cy.wrap($pane).should('have.css', 'background-color', background);
                cy.wrap($pane).find('code.hljs').should('have.css', 'background-color', background);
            });
        }
        cy.get('[data-cy=general-results-view]').click();
        cy.get('[data-cy=general-results-editor] tbody').extractTableData().should('deep.equal', [['1', '2', 'A', '5', 'Saved', 'False', '100']]);
    });

    it('reloads saved results for award confirmation instead of awarding the unsaved draft', () => {
        cy.intercept('GET', '**/api/tournament/general/results?*', { body: [{ id: 1, user_id: 0, display_name: 'A', rank: 1, rank_score: 7, row_data: {} }] }).as('results');
        cy.intercept('POST', '**/api/tournament/general/award', { statusCode: 202, body: { id: 'award-task', status: 'READY' } }).as('award');
        mountEditor([], [new GeneralParticipant({ id: 1, display_name: 'A', rank: 1, rank_score: 1 })]);
        cy.contains('button', /^Award$/).click();
        cy.wait('@results');
        cy.get('.el-dialog tbody').extractTableData().should('deep.equal', [['1', 'A', '7', '100']]);
        cy.contains('.el-dialog button', 'Confirm').click();
        cy.wait('@award').its('request.body').should('deep.equal', { tournament_id: 42 });
        cy.get('@task').should('have.been.calledOnceWithExactly', { id: 'award-task', status: 'READY' });
    });

    for (const awarded of [false, true]) {
        it(awarded ? 'keeps awarded results read-only' : 'blocks edits and saving while awards are pending', () => {
            mountEditor(columns, [saved()], !awarded, { ...info, state: awarded ? TournamentState.Awarded : TournamentState.Normal });
            cy.get('[data-cy=general-results-import]').should('not.exist');
            if (awarded) {
                cy.get('[data-cy=general-results-editor]').should('not.exist');
                cy.get('[data-cy=general-results-save]').should('not.exist');
            } else {
                cy.get('[data-cy=general-results-editor] button').each(($button) => {
                    cy.wrap($button).should('be.disabled');
                });
                cy.get('[data-cy=general-results-save]').should('be.disabled');
            }
            cy.get('[data-cy=general-results-view]').should('be.enabled');
        });
    }
});
