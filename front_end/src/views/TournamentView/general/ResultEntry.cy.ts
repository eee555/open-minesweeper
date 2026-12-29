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

const columns: GeneralColumn[] = [{ key: 'replay', label: 'Replay', type: 'video' }, { key: 'score', label: 'Score', type: 'number' }];
function withColumns(rowType: GeneralColumn[]): TournamentInfo {
    return { ...info, data: { name: { en: 'Custom' }, description: { en: 'Rules' }, row_type: rowType, registration_mode: 'fixed', participant_duration: null } };
}

function mountResultEntry(tournamentInfo: TournamentInfo = info, results: GeneralParticipant[] = [], blocked = false, saveColumns = cy.stub().as('saveColumns').resolves()) {
    cy.mount(ResultEntry, {
        props: { tournament: new Tournament(tournamentInfo), participants: ['A', 'B', 'C'].map((displayName, index) => new TournamentParticipant({ id: index + 1, display_name: displayName })), results, blocked, refresh: cy.stub().as('refresh').resolves(), saveColumns, onTask: cy.stub().as('task') },
        global: { plugins: [pinia, i18n, hashRouter()], config: { globalProperties: { $axios } } },
    });
}

describe('<GeneralResultEntry />', () => {
    installHashHistoryCleanup();

    let originalDarkMode = false;
    let originalPageDarkMode = false;
    beforeEach(() => {
        originalDarkMode = local.value.darkmode;
        cy.document().then((document) => {
            originalPageDarkMode = document.documentElement.classList.contains('dark');
        });
        cy.mockPlayerNameFallback();
        store.login({ id: 99, username: 'host', realname: 'Host' });
    });
    afterEach(() => {
        local.value.darkmode = originalDarkMode;
        cy.document().then((document) => {
            document.documentElement.classList.toggle('dark', originalPageDarkMode);
        });
        store.logout();
    });

    it('edits columns before approval and saves only custom columns, not the fixed result columns', () => {
        mountResultEntry({ ...withColumns(columns), state: TournamentState.Pending });
        cy.get('[data-cy=general-columns] > table > tbody').extractTableData().should((rows) => {
            expect(rows).to.have.length(6);
            expect(rows.slice(0, 3)).to.deep.equal([
                ['rank', 'Rank', 'Number', ''],
                ['user_id / display_name', 'Real Name', 'Player', ''],
                ['rank_score', 'Raw score', 'Number', ''],
            ]);
            expect(rows.at(-1)).to.deep.equal(['--', 'Points', 'Number', '']);
        });
        cy.get('[data-cy=fixed-column]').should('have.length', 4).find('input, textarea, select, button').should('not.exist');
        cy.get('[data-cy=general-column-rules] > summary').click();
        cy.get('[data-cy=general-column-rules]').should('contain.text', 'does not convert, migrate or clear saved results');
        cy.get('[data-cy=general-columns-save]').click();
        cy.get('@saveColumns').should('have.been.calledOnceWithExactly', columns);
        cy.get('[data-cy=general-results-file]').should('not.exist');
        cy.get('@task').should('not.have.been.called');
    });

    it('adds, edits, reorders and deletes columns without mutating the saved definition', () => {
        mountResultEntry(withColumns(columns));
        cy.get('[data-cy=general-columns] > table > thead').extractTableData().should('deep.equal', [['Key', 'Column label', 'Type', 'Action']]);
        cy.get('[aria-label="Key 1"]').should('have.value', 'replay');
        cy.get('[aria-label="Column label 2"]').should('have.value', 'Score');
        cy.get('select[aria-label="Type 1"]').should('have.value', 'video');
        cy.get('select[aria-label="Type 2"]').should('have.value', 'number');
        cy.get('[aria-label="Move up"]').first().should('be.disabled');
        cy.get('[aria-label="Move down"]').last().should('be.disabled');
        cy.contains('button', 'Add column').click();
        cy.get('[aria-label="Key 3"]').invoke('val').should('match', /^[a-f0-9]{8}$/);
        cy.get('[aria-label="Key 3"]').clear();
        cy.get('[aria-label="Key 3"]').type('qualified');
        cy.get('[aria-label="Column label 3"]').type('Qualified');
        cy.get('[data-cy=custom-column]').last().find('select').should('have.value', 'string').select('boolean');
        cy.get('[aria-label="Move up"]').eq(2).click();
        cy.get('[aria-label="Key 2"]').should('have.value', 'qualified');
        cy.get('[aria-label="Move down"]').first().click();
        cy.get('[aria-label="Key 1"]').should('have.value', 'qualified');
        cy.get('[aria-label=Delete]').last().should('have.attr', 'title', 'Delete').click();
        cy.get('[data-cy=custom-column]').should('have.length', 2);
        cy.then(() => {
            expect(columns).to.deep.equal([{ key: 'replay', label: 'Replay', type: 'video' }, { key: 'score', label: 'Score', type: 'number' }]);
        });
        cy.get('@saveColumns').should('not.have.been.called');
        cy.get('[data-cy=general-columns-save]').click();
        cy.get('@saveColumns').should('have.been.calledOnceWithExactly', [{ key: 'qualified', label: 'Qualified', type: 'boolean' }, columns[0]]);
    });

    it('blocks saving duplicate column keys and missing labels until they are corrected', () => {
        mountResultEntry(withColumns(columns));
        cy.get('[aria-label="Key 2"]').clear();
        cy.get('[aria-label="Key 2"]').type('replay');
        cy.get('[data-cy=general-columns-save]').click();
        cy.contains('[role=alert]', 'Check the column definitions.').should('be.visible');
        cy.get('@saveColumns').should('not.have.been.called');
        cy.get('[aria-label="Key 2"]').clear();
        cy.get('[aria-label="Key 2"]').type('score');
        cy.get('[aria-label="Column label 2"]').clear();
        cy.get('[data-cy=general-columns-save]').click();
        cy.contains('[role=alert]', 'Check the column definitions.').should('be.visible');
        cy.get('@saveColumns').should('not.have.been.called');
        cy.get('[aria-label="Column label 2"]').type('Score');
        cy.get('[data-cy=general-columns-save]').click();
        cy.get('[role=alert]').should('not.exist');
        cy.get('@saveColumns').should('have.been.calledOnceWithExactly', columns);
    });

    it('limits columns to twenty and allows adding again after a deletion', () => {
        const rowType: GeneralColumn[] = Array.from({ length: 20 }, (_, index) => ({ key: `column_${index}`, label: `Column ${index}`, type: 'string' }));
        mountResultEntry(withColumns(rowType));
        cy.get('[data-cy=custom-column]').should('have.length', 20);
        cy.get('[data-cy=fixed-column]').should('have.length', 4);
        cy.contains('button', 'Add column').should('be.disabled');
        cy.get('[aria-label=Delete]').last().click();
        cy.get('[data-cy=custom-column]').should('have.length', 19);
        cy.contains('button', 'Add column').should('not.be.disabled').click();
        cy.get('[data-cy=custom-column]').should('have.length', 20);
        cy.contains('button', 'Add column').should('be.disabled');
    });

    it('reloads the column draft when refreshed tournament data replaces the saved definition', () => {
        mountResultEntry(withColumns(columns));
        cy.get('[aria-label="Column label 1"]').clear();
        cy.get('[aria-label="Column label 1"]').type('Unsaved label');
        cy.get<ComponentWrapper<typeof ResultEntry>>('@vue').then((wrapper) => wrapper.setProps({ tournament: new Tournament(withColumns([])) }));
        cy.get('[data-cy=custom-column]').should('not.exist');
        cy.get('[data-cy=fixed-column]').should('have.length', 4);
        cy.get('@saveColumns').should('not.have.been.called');
    });

    it('preserves the import on column save failure, blocks conflicting operations, and clears it only after success', () => {
        const pending = Promise.withResolvers<undefined>();
        const saveColumns = cy.stub().as('saveColumns');
        saveColumns.onFirstCall().returns(pending.promise);
        saveColumns.onSecondCall().resolves();
        mountResultEntry(info, [], false, saveColumns);
        const results: GeneralResultInput[] = [{ user_id: null, display_name: 'A', rank: 1, rank_score: 1, row_data: {} }];
        cy.get('[data-cy=general-results-file]').selectFile({ contents: Cypress.Buffer.from(JSON.stringify({ tournament_id: 42, results })), fileName: 'results.json', mimeType: 'application/json' }, { force: true });
        cy.get('[data-cy=general-results-view]').click();
        cy.contains('button', 'Add column').click();
        cy.get('[aria-label="Column label 1"]').type('New column');
        cy.get('[data-cy=general-columns-save]').click();
        cy.get('[data-cy=general-column-editor]').find('input, select, button').each(($control) => {
            cy.wrap($control).should('be.disabled');
        });
        cy.contains('button', 'Save imported results').should('be.disabled');
        cy.contains('button', /^Award$/).should('be.disabled');
        cy.then(() => {
            pending.reject(new Error('offline'));
        });
        cy.get('.el-notification .el-notification--error').should('be.visible');
        cy.closeElNotifications();
        cy.get('[data-cy=general-import-preview]').should('be.visible');
        cy.get('[aria-label="Column label 1"]').should('have.value', 'New column');
        cy.get('[data-cy=general-columns-save]').should('not.be.disabled').click();
        cy.get('@saveColumns').should('have.been.calledTwice');
        cy.get('[data-cy=general-import-preview]').should('not.exist');
        cy.get('[data-cy=general-results-view]').should('contain.text', 'JSON');
    });

    it('discloses result editing and award boundaries without saving or starting a task', () => {
        mountResultEntry();
        for (const { id, summary, rule } of [
            { id: 'general-result-rules', summary: 'Result entry and saving rules', rule: 'after approval and before awards' },
            { id: 'general-award-rules', summary: 'Award and freeze rules', rule: 'only after the whole tournament ends' },
        ]) {
            cy.get(`[data-cy=${id}]`).should('not.have.attr', 'open');
            cy.get(`[data-cy=${id}] > p`).first().should('not.be.visible');
            cy.contains(`[data-cy=${id}] > summary`, summary).click();
            cy.get(`[data-cy=${id}]`).should('have.attr', 'open');
            cy.get(`[data-cy=${id}]`).should('contain.text', rule);
            cy.get(`[data-cy=${id}] > p`).first().should('be.visible');
            cy.get(`[data-cy=${id}] > summary`).click();
        }
        cy.get('[data-cy=general-results-toolbar]').should('be.visible');
        cy.get('[data-cy=general-saved-results]').should('be.visible');
        cy.get('@refresh').should('not.have.been.called');
        cy.get('@task').should('not.have.been.called');
    });

    it('opens the JSON picker from the button next to the template download', () => {
        mountResultEntry();
        cy.get('[data-cy=general-results-file]').should('have.attr', 'accept', '.json,application/json');
        cy.get('[data-cy=general-results-file]').should('not.be.visible').then(($input) => {
            cy.stub($input[0] as HTMLInputElement, 'click').as('pickResults');
        });
        cy.get('[data-cy=general-results-import]').should('be.visible').prev('button').should('contain.text', 'Download JSON template');
        cy.get('[data-cy=general-results-import] .pi-file-import').should('be.visible');
        cy.get('[data-cy=general-results-import]').click();
        cy.get('@pickResults').should('have.been.calledOnce');
    });

    it('places the view toggle on the left, the actions on the right, and the two result panes side by side', () => {
        cy.viewport(1280, 900);
        mountResultEntry();
        const results: GeneralResultInput[] = [{ user_id: null, display_name: 'A', rank: 1, rank_score: 1, row_data: {} }];
        cy.get('[data-cy=general-results-file]').selectFile({ contents: Cypress.Buffer.from(JSON.stringify({ tournament_id: 42, results })), fileName: 'results.json', mimeType: 'application/json' }, { force: true });
        cy.get('[data-cy=general-results-toolbar]').should(($toolbar) => {
            const toolbar = $toolbar[0].getBoundingClientRect();
            const toggle = $toolbar.find('[data-cy=general-results-view]')[0].getBoundingClientRect();
            const actions = $toolbar.find('[data-cy=general-results-actions]')[0].getBoundingClientRect();
            expect(toggle.left).to.be.closeTo(toolbar.left, 1);
            expect(actions.right).to.be.closeTo(toolbar.right, 1);
            expect(toggle.top).to.be.closeTo(actions.top, 1);
            expect(toggle.right).to.be.at.most(actions.left);
            expect($toolbar.find('[data-cy=general-results-actions] button')).to.have.length(4);
        });
        cy.get('[data-cy=general-result-panes]').should(($panes) => {
            const preview = $panes.find('[data-cy=general-import-preview]')[0].getBoundingClientRect();
            const saved = $panes.find('[data-cy=general-saved-results]')[0].getBoundingClientRect();
            expect(preview.right).to.be.at.most(saved.left);
            expect(preview.top).to.be.closeTo(saved.top, 1);
        });
        cy.viewport(640, 900);
        cy.get('[data-cy=general-result-panes]').should(($panes) => {
            const preview = $panes.find('[data-cy=general-import-preview]')[0].getBoundingClientRect();
            const saved = $panes.find('[data-cy=general-saved-results]')[0].getBoundingClientRect();
            expect(preview.bottom).to.be.at.most(saved.top);
            expect(preview.left).to.be.closeTo(saved.left, 1);
        });
    });

    it('matches the page colors in both JSON panes when switching between light and dark themes', () => {
        mountResultEntry();
        const results: GeneralResultInput[] = [{ user_id: null, display_name: 'A', rank: 1, rank_score: 0, row_data: {} }];
        cy.get('[data-cy=general-results-file]').selectFile({ contents: Cypress.Buffer.from(JSON.stringify({ tournament_id: 42, results })), fileName: 'results.json', mimeType: 'application/json' }, { force: true });
        cy.get('[data-cy=general-results-view]').click();
        for (const { dark, background, color, border, secondary } of [
            { dark: false, background: 'rgb(255, 255, 255)', color: 'rgb(96, 98, 102)', border: 'rgb(220, 223, 230)', secondary: 'rgb(144, 147, 153)' },
            { dark: true, background: 'rgb(20, 20, 20)', color: 'rgb(207, 211, 220)', border: 'rgb(76, 77, 79)', secondary: 'rgb(163, 166, 173)' },
            { dark: false, background: 'rgb(255, 255, 255)', color: 'rgb(96, 98, 102)', border: 'rgb(220, 223, 230)', secondary: 'rgb(144, 147, 153)' },
        ]) {
            cy.document().then((document) => {
                document.documentElement.classList.toggle('dark', dark);
                local.value.darkmode = dark;
            });
            cy.get('[data-cy=general-result-panes] .result-json').should('have.length', 2).each(($json) => {
                cy.wrap($json).should('have.css', 'background-color', background).and('have.css', 'color', color).and('have.css', 'border-top-color', border);
                cy.wrap($json).find('code.hljs').should('have.css', 'background-color', background).and('have.css', 'color', color);
                cy.wrap($json).find('.v-code-block--code-copy-button').should('have.css', 'color', secondary);
            });
        }
    });

    it('toggles both panes without saving, preserves the view when replacing a file, and clears invalid imports', () => {
        const savedRow = { user_id: null, display_name: 'A', rank: 1, rank_score: 8, row_data: { qualified: true, total: { value: 12.5, text: '12.500' }, note: 'Saved note' } };
        const savedResults = [new GeneralParticipant({ ...savedRow, user_id: 0, id: 8 }), new GeneralParticipant({ user_id: 101, id: 9 })];
        cy.intercept('POST', '**/api/tournament/general/results', { body: {} }).as('save');
        mountResultEntry({ ...info,
            data: {
                name: { en: 'Custom' },
                description: { en: 'Rules' },
                registration_mode: 'fixed',
                participant_duration: null,
                row_type: [{ key: 'qualified', label: 'Qualified', type: 'boolean' }, { key: 'total', label: 'Total', type: 'number' }, { key: 'note', label: 'Note', type: 'string' }],
            } }, savedResults);
        const results: GeneralResultInput[] = [{ user_id: null, display_name: 'A', rank: 1, rank_score: 0, row_data: { qualified: false, total: { value: 0, text: '0.000' }, note: null } }];
        const source = JSON.stringify({ tournament_id: 42, results }, null, 2);
        cy.get('[data-cy=general-results-file]').selectFile({ contents: Cypress.Buffer.from(source), fileName: 'results.json', mimeType: 'application/json' }, { force: true });
        cy.contains('h4', 'Import preview').should('be.visible');
        cy.get('[data-cy=general-import-preview] tbody').extractTableData().should('deep.equal', [['1', 'A', '0', 'False', '0.000', '--']]);
        cy.get('[data-cy=general-saved-results] tbody').extractTableData().should('deep.equal', [
            ['1', 'A', '8', 'True', '12.500', 'Saved note', '100'], ['--', 'User#101', '0', '--', '--', '--', '0'],
        ]);
        cy.get('[data-cy=general-saved-results] a[href="#/player/101"]').should('be.visible');
        cy.get('[data-cy=general-results-view]').should('contain.text', 'Table').click();
        cy.get('[data-cy=general-results-view]').should('contain.text', 'JSON').and('have.attr', 'aria-pressed', 'true');
        cy.get('[data-cy=general-import-preview] code').should(($code) => {
            const parsed: unknown = JSON.parse($code.text());
            expect(parsed).to.deep.equal({ tournament_id: 42, results });
        });
        cy.get('[data-cy=general-saved-results] code').should(($code) => {
            const parsed: unknown = JSON.parse($code.text());
            expect(parsed).to.deep.equal({ tournament_id: 42, results: [savedRow, { user_id: 101, rank: null, rank_score: 0, row_data: {} }] });
        });
        cy.get('[data-cy=general-result-panes] table').should('not.exist');
        cy.get('[data-cy=general-results-view]').click();
        cy.get('[data-cy=general-results-view]').should('contain.text', 'Table').and('have.attr', 'aria-pressed', 'false');
        cy.get('[data-cy=general-import-preview] tbody').extractTableData().should('deep.equal', [['1', 'A', '0', 'False', '0.000', '--']]);
        cy.get('[data-cy=general-saved-results] table').should('be.visible');
        cy.get('[data-cy=general-results-view]').click();
        const replacement = { tournament_id: 42, results: [{ ...results[0], display_name: 'B', rank_score: 7 }] };
        cy.get('[data-cy=general-results-file]').selectFile({ contents: Cypress.Buffer.from(JSON.stringify(replacement)), fileName: 'replacement.json', mimeType: 'application/json' }, { force: true });
        cy.get('[data-cy=general-import-preview] code').should(($code) => {
            const parsed: unknown = JSON.parse($code.text());
            expect(parsed).to.deep.equal(replacement);
        });
        cy.get('[data-cy=general-results-view]').should('contain.text', 'JSON');
        cy.get('[data-cy=general-saved-results] code').should('contain.text', 'Saved note');
        cy.get('[data-cy=general-results-file]').selectFile({ contents: Cypress.Buffer.from('{'), fileName: 'invalid.json', mimeType: 'application/json' }, { force: true });
        cy.get('[role=alert]').should('contain.text', 'Invalid JSON');
        cy.get('[data-cy=general-import-preview]').should('not.exist');
        cy.get('[data-cy=general-saved-results] code').should('contain.text', 'Saved note');
        cy.contains('button', 'Save imported results').should('not.exist');
        cy.get('@save.all').should('have.length', 0);
    });

    it('saves only on request, pauses on a failed row and resumes without resending successful rows', () => {
        let failed = false;
        cy.intercept<GeneralResultInput>('POST', '**/api/tournament/general/results', (request) => {
            if (request.body.display_name === 'B' && !failed) {
                failed = true;
                request.reply({ statusCode: 500, body: { detail: 'Temporary failure' } });
                return;
            }
            request.reply({ body: { ...request.body, id: 1, user_id: 0 } });
        }).as('save');
        mountResultEntry();
        const results: GeneralResultInput[] = ['A', 'B', 'C'].map((displayName, index) => ({ user_id: null, display_name: displayName, rank: index + 1, rank_score: 1, row_data: {} }));
        cy.get('[data-cy=general-results-file]').selectFile({ contents: Cypress.Buffer.from(JSON.stringify({ tournament_id: 42, results })), fileName: 'results.json', mimeType: 'application/json' }, { force: true });
        cy.get('@save.all').should('have.length', 0);
        cy.contains('button', 'Save imported results').find('.pi-upload').should('be.visible');
        cy.contains('button', 'Save imported results').click();
        cy.wait('@save').its('request.body.display_name').should('eq', 'A');
        cy.wait('@save').its('request.body.display_name').should('eq', 'B');
        cy.closeElNotifications();
        cy.contains('button', 'Save imported results').should('not.be.disabled');
        cy.get('@save.all').should('have.length', 2);
        cy.contains('button', 'Save imported results').should('not.be.disabled').click();
        cy.wait('@save').its('request.body.display_name').should('eq', 'B');
        cy.wait('@save').its('request.body.display_name').should('eq', 'C');
        cy.get('@save.all').should('have.length', 4);
        cy.get('@refresh').should('have.been.calledTwice');
    });

    it('reloads saved results for award confirmation and submits only the tournament ID', () => {
        cy.intercept('GET', '**/api/tournament/general/results?*', { body: [{ id: 1, user_id: 0, display_name: 'A', rank: 1, rank_score: 7, row_data: {} }] }).as('results');
        cy.intercept('POST', '**/api/tournament/general/award', { statusCode: 202, body: { id: 'award-task', status: 'READY' } }).as('award');
        mountResultEntry(info, [new GeneralParticipant({ id: 1, display_name: 'A', rank: 1, rank_score: 1 })]);
        cy.contains('button', /^Award$/).should('have.class', 'base-button--danger').click();
        cy.wait('@results');
        cy.get('.el-dialog tbody').extractTableData().should('deep.equal', [['1', 'A', '7', '100']]);
        cy.contains('.el-dialog button', 'Confirm').should('have.class', 'base-button--danger').click();
        cy.wait('@award').its('request.body').should('deep.equal', { tournament_id: 42 });
        cy.get('@task').should('have.been.calledOnceWithExactly', { id: 'award-task', status: 'READY' });
    });

    it('blocks result changes while the tournament task is pending', () => {
        mountResultEntry(info, [], true);
        cy.get('[data-cy=general-column-editor]').find('input, select, button').each(($control) => {
            cy.wrap($control).should('be.disabled');
        });
        cy.contains('button', 'Download JSON template').should('be.disabled');
        cy.get('[data-cy=general-results-import]').should('not.exist');
        cy.contains('button', /^Award$/).should('be.disabled');
        cy.get('[data-cy=general-results-view]').should('not.be.disabled');
    });

    it('keeps awarded results read-only while allowing the saved JSON to be viewed', () => {
        mountResultEntry({ ...info, state: TournamentState.Awarded }, [new GeneralParticipant({ id: 1, display_name: 'A', rank: 1, rank_score: 7 })]);
        cy.get('[data-cy=general-column-editor]').should('not.exist');
        cy.get('[data-cy=general-saved-results] tbody').extractTableData().should('deep.equal', [['1', 'A', '7', '100']]);
        cy.get('[data-cy=general-results-actions] button').should('not.exist');
        cy.get('[data-cy=general-results-file]').should('not.exist');
        cy.get('[data-cy=general-results-view]').click();
        cy.get('[data-cy=general-saved-results] code').should('contain.text', '"rank_score": 7');
    });
});
