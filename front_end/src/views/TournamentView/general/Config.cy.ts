import { ElMessageBox } from 'element-plus';
import type { ComponentProps } from 'vue-component-type-helpers';

import Config from './Config.vue';

import i18n from '@/i18n';
import type { GeneralColumn, GeneralConfig } from '@/utils/generalTournament';

const config: GeneralConfig = {
    name: { en: 'Custom tournament' },
    description: { en: 'Rules' },
    row_type: [],
    start_time: '2030-01-01T00:00:00.000Z',
    end_time: '2030-01-02T00:00:00.000Z',
    registration_mode: 'fixed',
    participant_duration: null,
    live_update: false,
    allow_arbiter: true,
};
const columns: GeneralColumn[] = [{ key: 'replay', label: 'Replay', type: 'video' }, { key: 'score', label: 'Score', type: 'number' }];

function mountConfig(props: Partial<ComponentProps<typeof Config>> = {}, saveConfig = cy.stub().as('saveConfig').resolves()) {
    cy.mount(Config, { props: { value: config, ...props, saveConfig }, global: { plugins: [i18n], stubs: { transition: false } } });
}

describe('<GeneralConfig />', () => {
    afterEach(() => {
        cy.then(() => {
            ElMessageBox.close();
        });
        cy.get('.el-message-box').should('not.exist');
    });

    it('disables Arbiter support by default for a new application', () => {
        mountConfig({ value: undefined });
        cy.get('[data-cy=allow-arbiter]').should('not.be.checked').and('not.be.disabled');
        cy.get('@saveConfig').should('not.have.been.called');
    });

    it('discloses each configuration section editing rule without hiding controls or saving', () => {
        mountConfig({ value: { ...config, row_type: columns } });
        cy.get('.general-config details.general-edit-rules').should('have.length', 4);
        for (const { id, summary, rule } of [
            { id: 'general-text-rules', summary: 'Name and description editing rules', rule: 'Approval freezes the text' },
            { id: 'general-schedule-rules', summary: 'Schedule and registration editing rules', rule: 'even if nobody has registered yet' },
            { id: 'general-access-rules', summary: 'Host data access rules', rule: 'does not publish replays or live results' },
            { id: 'general-arbiter-rules', summary: 'Arbiter and AVF editing rules', rule: 'AVF replays do not enter this tournament' },
        ]) {
            cy.get(`[data-cy=${id}]`).should('not.have.attr', 'open');
            cy.get(`[data-cy=${id}] > p`).first().should('not.be.visible');
            cy.contains(`[data-cy=${id}] > summary`, summary).click();
            cy.get(`[data-cy=${id}]`).should('have.attr', 'open');
            cy.get(`[data-cy=${id}]`).should('contain.text', rule);
            cy.get(`[data-cy=${id}] > p`).first().should('be.visible');
            cy.get(`[data-cy=${id}] > summary`).click();
            cy.get(`[data-cy=${id}] > p`).first().should('not.be.visible');
        }
        cy.get('[data-cy=localized-text]').each(($input) => {
            cy.wrap($input).should('be.visible');
        });
        cy.get('[data-cy=start-time] input').should('be.visible');
        cy.get('[data-cy=live-update]').should('be.visible');
        cy.get('[data-cy=allow-arbiter]').should('be.visible');
        cy.get('[data-cy=general-columns]').should('not.exist');
        cy.get('@saveConfig').should('not.have.been.called');
    });

    it('preserves languages present only in the saved description', () => {
        const value = { ...config, description: { en: 'Rules', 'fr-ca': 'Règles' } };
        mountConfig({ value });
        cy.get('.language-settings [data-cy=localized-text]').should('have.length', 4);
        cy.get('.language-settings [data-cy=text-preview]').should('be.visible');
        cy.get('.language-settings .el-date-editor').should('not.exist');
        cy.get('[data-cy=localized-text][data-language=fr-ca]').should('have.length', 2);
        cy.get('[data-cy=localized-text][data-field=description][data-language=fr-ca]').should('have.value', 'Règles');
        cy.get('[data-cy=preview-language]').select('fr-ca');
        cy.get('[data-cy=text-preview]').should('contain.text', 'Custom tournament').and('contain.text', 'Règles');
        cy.contains('button', /^Save$/).click();
        cy.get('@saveConfig').its('firstCall.args.0').should('deep.equal', value);
    });

    it('freezes metadata after approval while preserving language preview', () => {
        const value: GeneralConfig = { ...config, name: { en: ' Custom tournament ', es: '' }, description: { es: 'Reglas' }, start_time: '2030-01-01T00:00:00.123456Z', end_time: '2030-01-02T00:00:00.987654Z', registration_mode: 'window', participant_duration: 5400, row_type: columns, live_update: true };
        mountConfig({ value, applicationFrozen: true });
        cy.get('[data-cy=localized-text]').should('have.length', 4).each(($input) => {
            cy.wrap($input).should('be.disabled');
        });
        cy.get('[data-cy=default-language], [data-cy=add-language], [aria-label="Remove language es"]').should('have.length', 3).each(($input) => {
            cy.wrap($input).should('be.disabled');
        });
        cy.get('[data-cy=preview-language]').should('not.be.disabled').select('es');
        cy.get('[data-cy=text-preview]').should('contain.text', 'Custom tournament').and('contain.text', 'Reglas');
        cy.get('[data-cy=start-time] input, [data-cy=end-time] input, input[type=number]').should('have.length', 3).each(($input) => {
            cy.wrap($input).should('be.disabled');
        });
        cy.contains('label', 'Registration').find('select').should('be.disabled');
        cy.get('[data-cy=live-update]').should('be.checked').and('be.disabled');
        cy.get('[data-cy=allow-arbiter]').should('be.checked').and('be.disabled');
        cy.get('[data-cy=general-schedule-rules] > summary').click();
        cy.get('[data-cy=general-schedule-rules]').should('have.attr', 'open');
        cy.get('[data-cy=general-schedule-rules] > p').first().should('be.visible');
        cy.get('[data-cy=general-columns]').should('not.exist');
        cy.contains('button', /^Save$/).should('be.disabled');
        cy.get('[aria-invalid=true]').should('not.exist');
        cy.get('@saveConfig').should('not.have.been.called');
    });

    it('adds a language, previews fallback text and saves only the existing dictionary fields', () => {
        mountConfig();
        cy.get('[data-cy=default-language]').should('have.value', 'en');
        cy.get('[data-cy=localized-text]').should('have.length', 2);
        cy.get('[data-cy=add-language]').click();
        cy.get('[data-cy=language-candidate] .el-select__input').type('en-AU{enter}');
        cy.get('[data-cy=localized-text][data-field=name][data-language=en-au]').should('be.focused');
        cy.get('[data-cy=preview-language]').select('en-au');
        cy.get('[data-cy=text-preview]').should('contain.text', 'Custom tournament').and('contain.text', 'Rules');
        cy.get('[data-cy=localized-text][data-field=name][data-language=en-au]').type(' Regional name ');
        cy.get('[data-cy=text-preview] strong').should('have.text', 'Regional name');
        cy.contains('button', /^Save$/).click();
        cy.get('@saveConfig').should('have.been.calledOnce');
        cy.get('@saveConfig').its('firstCall.args.0').should('deep.equal', { ...config, name: { en: 'Custom tournament', 'en-au': 'Regional name' } });
    });

    it('orders the selected default first, validates both default fields and focuses the first error', () => {
        mountConfig({ value: { ...config, name: { en: 'Custom tournament', es: '' }, description: { en: 'Rules', es: '' } } });
        cy.get('[data-cy=default-language]').select('es');
        cy.get('[data-cy=localized-text][data-field=name]').first().should('have.attr', 'data-language', 'es');
        cy.get('[data-cy=enabled-languages] [data-language=es] button').should('not.exist');
        cy.contains('button', /^Save$/).click();
        cy.get('[data-cy=localized-text][data-field=name][data-language=es]').should('have.attr', 'aria-invalid', 'true').and('be.focused');
        cy.get('[data-cy=localized-text][data-field=description][data-language=es]').should('have.attr', 'aria-invalid', 'true');
        cy.get('@saveConfig').should('not.have.been.called');
        cy.get('[data-cy=localized-text][data-field=name][data-language=es]').type('Torneo');
        cy.get('[data-cy=localized-text][data-field=description][data-language=es]').type('Reglas');
        cy.contains('button', /^Save$/).click();
        cy.get('@saveConfig').should('have.been.calledOnce');
        cy.get('@saveConfig').its('firstCall.args.0').should('deep.equal', { ...config, name: { en: 'Custom tournament', es: 'Torneo' }, description: { en: 'Rules', es: 'Reglas' } });
    });

    it('confirms removal of a language with content and removes its name and description together', () => {
        mountConfig({ value: { ...config, name: { en: 'Custom tournament', es: 'Torneo' }, description: { en: 'Rules', es: 'Reglas' } } });
        cy.get('[data-cy=enabled-languages] [data-language=en] button').should('not.exist');
        cy.get('[data-cy=preview-language]').select('es');
        cy.get('[aria-label="Remove language es"]').click();
        cy.get('.el-message-box:visible .el-message-box__btns').contains('button', /^Cancel$/).click();
        cy.get('.el-message-box').should('not.exist');
        cy.get('[data-cy=localized-text][data-language=es]').should('have.length', 2);
        cy.get('[aria-label="Remove language es"]').click();
        cy.get('.el-message-box:visible .el-message-box__btns').contains('button', /^Confirm$/).click();
        cy.get('.el-message-box').should('not.exist');
        cy.get('[data-cy=localized-text][data-language=es]').should('not.exist');
        cy.get('[data-cy=preview-language]').should('have.value', 'en');
        cy.get('[data-cy=text-preview]').should('contain.text', 'Custom tournament').and('contain.text', 'Rules');
        cy.contains('button', /^Save$/).click();
        cy.get('@saveConfig').its('firstCall.args.0').should('deep.equal', config);
    });

    it('rejects invalid language codes without adding translation fields', () => {
        mountConfig();
        cy.get('[data-cy=add-language]').click();
        cy.get('[data-cy=language-candidate] .el-select__input').type('en_US{enter}');
        cy.contains('[role=alert]', 'Invalid language code').should('be.visible');
        cy.get('[data-cy=localized-text]').should('have.length', 2);
        cy.get('[data-cy=enabled-languages] [data-language=en_US]').should('not.exist');
    });

    it('saves local schedule times as UTC, enables live access and disables Arbiter support', () => {
        mountConfig();
        cy.get('[data-cy=start-time] input').should('have.value', '2030-01-01 08:00:00').clear();
        cy.get('[data-cy=start-time] input').type('2030-02-01 09:10:11{enter}');
        cy.get('[data-cy=end-time] input').should('have.value', '2030-01-02 08:00:00').clear();
        cy.get('[data-cy=end-time] input').type('2030-02-03 19:20:21{enter}');
        cy.get('input[type=number]').should('not.exist');
        cy.get('[data-cy=live-update]').should('not.be.checked').check();
        cy.get('[data-cy=allow-arbiter]').should('be.checked').uncheck();
        cy.contains('button', /^Save$/).click();
        cy.get('@saveConfig').should('have.been.calledOnce');
        cy.get('@saveConfig').its('firstCall.args.0').should('deep.equal', { ...config, start_time: '2030-02-01T01:10:11.000Z', end_time: '2030-02-03T11:20:21.000Z', live_update: true, allow_arbiter: false });
    });

    it('converts personal durations between minutes and seconds and clears them for fixed schedules', () => {
        mountConfig({ value: { ...config, registration_mode: 'window', participant_duration: 5400 } });
        cy.contains('label', 'Registration').find('select').should('have.value', 'window');
        cy.get('input[type=number]').should('have.value', '90').clear();
        cy.get('input[type=number]').type('75');
        cy.contains('button', /^Save$/).click();
        cy.get('@saveConfig').its('firstCall.args.0').should('deep.equal', { ...config, registration_mode: 'window', participant_duration: 4500 });
        cy.contains('label', 'Registration').find('select').select('fixed');
        cy.get('input[type=number]').should('not.exist');
        cy.contains('button', /^Save$/).click();
        cy.get('@saveConfig').should('have.been.calledTwice');
        cy.get('@saveConfig').its('secondCall.args.0').should('deep.equal', config);
    });

    it('offers a two-hour default when switching from a fixed schedule to a personal window', () => {
        mountConfig();
        cy.contains('label', 'Registration').find('select').select('window');
        cy.get('input[type=number]').should('have.value', '120');
        cy.contains('button', /^Save$/).click();
        cy.get('@saveConfig').its('firstCall.args.0').should('deep.equal', { ...config, registration_mode: 'window', participant_duration: 7200 });
    });

    it('rejects end times at or before the start and clears the error after correction', () => {
        mountConfig();
        for (const end of ['2030-01-01 08:00:00', '2030-01-01 07:59:59']) {
            cy.get('[data-cy=end-time] input').clear();
            cy.get('[data-cy=end-time] input').type(`${end}{enter}`);
            cy.contains('button', /^Save$/).click();
            cy.contains('[role=alert]', 'Check the names, rules and schedule.').should('be.visible');
            cy.get('@saveConfig').should('not.have.been.called');
        }
        cy.get('[data-cy=end-time] input').clear();
        cy.get('[data-cy=end-time] input').type('2030-01-01 08:00:01{enter}');
        cy.contains('button', /^Save$/).click();
        cy.get('[role=alert]').should('not.exist');
        cy.get('@saveConfig').its('firstCall.args.0').should('deep.equal', { ...config, end_time: '2030-01-01T00:00:01.000Z' });
    });

    it('requires both schedule dates after clearing a date picker', () => {
        mountConfig();
        cy.get('[data-cy=end-time] input').clear();
        cy.get('[data-cy=end-time] input').blur();
        cy.contains('button', /^Save$/).click();
        cy.contains('[role=alert]', 'Check the names, rules and schedule.').should('be.visible');
        cy.get('@saveConfig').should('not.have.been.called');
    });

    it('requires a personal duration in positive whole minutes before submitting', () => {
        mountConfig({ value: { ...config, registration_mode: 'window', participant_duration: 7200 } });
        cy.get('input[type=number]').clear();
        cy.contains('button', /^Save$/).click();
        cy.get('input[type=number]').should('match', ':invalid');
        cy.get('@saveConfig').should('not.have.been.called');
        for (const duration of ['0', '1.5']) {
            cy.get('input[type=number]').clear();
            cy.get('input[type=number]').type(duration);
            cy.contains('button', /^Save$/).click();
            cy.get('input[type=number]').should('match', ':invalid');
            cy.get('@saveConfig').should('not.have.been.called');
        }
        cy.get('input[type=number]').clear();
        cy.get('input[type=number]').type('1');
        cy.contains('button', /^Save$/).click();
        cy.get('@saveConfig').its('firstCall.args.0').should('have.property', 'participant_duration', 60);
    });

    it('reloads all non-language fields when a different saved configuration is supplied', () => {
        mountConfig();
        const value: GeneralConfig = { ...config, start_time: '2031-02-01T01:02:03.000Z', end_time: '2031-02-02T04:05:06.000Z', registration_mode: 'window', participant_duration: 3600, live_update: true, allow_arbiter: false, row_type: columns };
        cy.get<ComponentWrapper<typeof Config>>('@vue').then((wrapper) => wrapper.setProps({ value }));
        cy.get('[data-cy=start-time] input').should('have.value', '2031-02-01 09:02:03');
        cy.get('[data-cy=end-time] input').should('have.value', '2031-02-02 12:05:06');
        cy.contains('label', 'Registration').find('select').should('have.value', 'window');
        cy.get('input[type=number]').should('have.value', '60');
        cy.get('[data-cy=live-update]').should('be.checked');
        cy.get('[data-cy=allow-arbiter]').should('not.be.checked');
        cy.get('[data-cy=general-columns]').should('not.exist');
        cy.contains('button', /^Save$/).click();
        cy.get('@saveConfig').its('firstCall.args.0').should('deep.equal', value);
    });

    it('disables all editing during save and preserves edits for retry after a failure', () => {
        const pending = Promise.withResolvers<undefined>();
        const saveConfig = cy.stub().as('saveConfig');
        saveConfig.onFirstCall().returns(pending.promise);
        saveConfig.onSecondCall().resolves();
        mountConfig({ value: { ...config, registration_mode: 'window', participant_duration: 7200, row_type: columns } }, saveConfig);
        cy.get('[data-cy=live-update]').check();
        cy.contains('button', /^Save$/).click();
        cy.get('@saveConfig').should('have.been.calledOnce');
        cy.contains('button', /^Save$/).should('have.attr', 'aria-busy', 'true');
        cy.get('.general-config').find('input, textarea, select, button').each(($control) => {
            cy.wrap($control).should('be.disabled');
        });
        cy.then(() => {
            pending.reject(new Error('offline'));
        });
        cy.get('.el-notification .el-notification--error').should('be.visible');
        cy.closeElNotifications();
        cy.contains('button', /^Save$/).should('not.be.disabled').and('not.have.attr', 'aria-busy');
        cy.get('[data-cy=live-update]').should('be.checked').and('not.be.disabled');
        cy.contains('button', /^Save$/).click();
        cy.get('@saveConfig').should('have.been.calledTwice');
        cy.get('@saveConfig').its('secondCall.args.0').should('deep.equal', { ...config, registration_mode: 'window', participant_duration: 7200, live_update: true, row_type: columns });
        cy.contains('button', /^Save$/).should('not.be.disabled').and('not.have.attr', 'aria-busy');
    });

    it('disables every editing and save control when the whole configuration is read-only', () => {
        mountConfig({ value: { ...config, registration_mode: 'window', participant_duration: 7200, row_type: columns }, disabled: true });
        cy.get('.general-config').find('input, textarea, select, button').each(($control) => {
            cy.wrap($control).should('be.disabled');
        });
        for (const id of ['general-text-rules', 'general-schedule-rules', 'general-access-rules', 'general-arbiter-rules']) {
            cy.get(`[data-cy=${id}]`).should('not.have.attr', 'open');
            cy.get(`[data-cy=${id}] > summary`).click();
            cy.get(`[data-cy=${id}]`).should('have.attr', 'open');
            cy.get(`[data-cy=${id}] > p`).first().should('be.visible');
            cy.get(`[data-cy=${id}] > summary`).click();
            cy.get(`[data-cy=${id}]`).should('not.have.attr', 'open');
        }
        cy.get('@saveConfig').should('not.have.been.called');
    });
});
