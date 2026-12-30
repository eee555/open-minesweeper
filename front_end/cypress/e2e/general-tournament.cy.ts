export {};

const HOST = {
    id: 2,
    username: 'generalHost',
    email: 'generalHost@email.com',
    password: 'generalHostPassword',
    realname: '自定义比赛主办方',
} as const;

describe('General tournament', () => {
    before(() => {
        cy.flushDatabase();
        cy.registerUser(HOST);
    });

    beforeEach(() => {
        cy.mockPlayerNameFallback();
    });

    it('saves host JSON results, awards normalized points and publishes the submitted standings', () => {
        let tournamentId = 0;
        cy.dangerzonePost<{ id: number }>('create_general_tournament', { host_id: HOST.id, start_time: '2000-01-01T00:00:00Z', end_time: '2026-01-01T00:00:00Z' }).then(({ body }) => {
            tournamentId = body.id;
        });
        cy.login(HOST.username, HOST.password);
        cy.intercept('GET', '**/api/tournament/participants*').as('generalParticipants');
        cy.intercept('POST', '**/api/tournament/general/participant/supplement').as('generalManualParticipant');
        cy.intercept('POST', '**/api/tournament/general/results').as('generalSave');
        cy.intercept('POST', '**/api/tournament/general/columns').as('generalColumns');
        cy.intercept('POST', '**/api/tournament/general/award').as('generalAward');
        cy.intercept('GET', '**/api/tournament/general/results*').as('generalResults');
        cy.then(() => cy.visit(`/#/tournament/${tournamentId}`));
        cy.wait('@generalParticipants');
        cy.contains('[data-cy=general-host-tabs] [role=tab]', '手动添加参赛者').click();
        cy.get('[data-cy=general-manual-participant]').within(() => {
            cy.get('[data-cy=user-id]').type(String(HOST.id));
            cy.get('[data-cy=start-time] input').type('2025-01-01 10:00:00{enter}');
            cy.get('[data-cy=end-time] input').type('2025-01-01 12:00:00{enter}');
            cy.get('[data-cy=token]').type('TEST1');
            cy.contains('button', '手动添加参赛者').click();
        });
        cy.wait('@generalManualParticipant').its('response.statusCode').should('eq', 200);
        cy.get('[data-cy=general-manual-participant]').within(() => {
            cy.get('[data-cy=external]').check();
            cy.get('[data-cy=display-name]').type('站外选手');
            cy.contains('button', '手动添加参赛者').should('be.enabled').click();
        });
        cy.wait('@generalManualParticipant').its('response.statusCode').should('eq', 200);
        cy.get('[data-cy=general-registered] tbody').extractTableData().should('have.length', 2);
        cy.contains('[data-cy=general-host-tabs] [role=tab]', '结果展示').click();
        cy.get('[data-cy=general-column-editor]').should('be.visible');
        cy.get('[aria-label="列标题 1"]').clear();
        cy.get('[aria-label="列标题 1"]').type('成绩');
        cy.get('[data-cy=general-columns-save]').click();
        cy.wait('@generalColumns').its('response.statusCode').should('eq', 200);
        cy.closeElNotifications();
        cy.then(() => {
            const data = { tournament_id: tournamentId,
                results: [
                    { user_id: HOST.id, rank: 1, rank_score: 1, row_data: { result: { value: 1, text: '已完成' } } },
                    { user_id: null, display_name: '站外选手', rank: 2, rank_score: 2, row_data: { result: { value: 2, text: '外部成绩' } } },
                ] };
            cy.get('[data-cy=general-results-file]').selectFile({ contents: Cypress.Buffer.from(JSON.stringify(data)), fileName: 'results.json', mimeType: 'application/json' }, { force: true });
        });
        cy.get('[data-cy=general-results-view]').should('contain.text', '表格').click();
        cy.get('[data-cy=general-result-panes] code').should('have.length', 2);
        cy.get('[data-cy=general-results-view]').should('contain.text', 'JSON').click();
        cy.get('@generalSave.all').should('have.length', 0);
        cy.contains('button', '保存导入成绩').click();
        cy.wait(['@generalSave', '@generalSave']);
        cy.get('[data-cy=general-saved-results] tbody').extractTableData().should('deep.equal', [
            ['1', `用户#${HOST.id}`, '1', '已完成', '34'], ['2', '站外选手', '2', '外部成绩', '68'],
        ]);
        cy.contains('button', /^颁奖$/).click();
        cy.contains('.el-dialog button', '确认').click();
        cy.wait('@generalAward').its('response.statusCode').should('eq', 202);
        cy.then(() => cy.dangerzonePost('finish_general_tournament', { id: tournamentId }));
        cy.reload();
        cy.wait('@generalResults');
        cy.get('[data-cy=all-participants-tabs] tbody').extractTableData().should('deep.equal', [
            ['1', `用户#${HOST.id}`, '1', '已完成'], ['2', '站外选手', '2', '外部成绩'],
        ]);
        cy.visit('/#/ranking/tournament/overall?sort=general_total');
        cy.get('.ranking-table tbody').extractTableData().should((rows) => {
            expect(rows).to.have.length(1); expect(rows[0][rows[0].length - 1]).to.equal('34');
        });
    });
});
