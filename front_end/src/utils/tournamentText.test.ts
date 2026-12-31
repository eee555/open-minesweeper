import { describe, expect, it } from 'vitest';

import { normalizeTournamentLanguage, resolveTournamentTranslation, serializeTournamentTranslations, tournamentLanguageLabel, validateTournamentText } from './tournamentText';

describe('tournament text editing', () => {
    it('normalizes new language codes to the project lowercase style', () => {
        expect(normalizeTournamentLanguage('  en-AU ')).toBe('en-au');
        expect(normalizeTournamentLanguage('ZH-cn')).toBe('zh-cn');
        expect(normalizeTournamentLanguage('PT-br')).toBe('pt-br');
        for (const language of ['', 'en_US', 'not a code']) expect(() => normalizeTournamentLanguage(language)).toThrow('tournament.invalid_language');
        expect(tournamentLanguageLabel('es')).toBe('Español');
        expect(tournamentLanguageLabel('en_US')).toBe('en_US');
    });

    it('previews exact translations, language variants and the current editor default', () => {
        const values = { en: ' Default ', es: 'Español', 'pt-br': 'Brasil', fr: ' ' };
        expect(resolveTournamentTranslation(values, 'ES', 'en')).toBe('Español');
        expect(resolveTournamentTranslation(values, 'pt-pt', 'en')).toBe('Brasil');
        expect(resolveTournamentTranslation(values, 'fr', 'en')).toBe('Default');
        expect(resolveTournamentTranslation(values, 'de', 'es')).toBe('Español');
        expect(resolveTournamentTranslation({}, 'en', 'en')).toBe('');
    });

    it('keeps the existing dictionary payload and omits empty translations', () => {
        expect(serializeTournamentTranslations({ en: ' Name ', es: '', fr: '  ' })).toEqual({ en: 'Name' });
        expect(serializeTournamentTranslations({ en: 'Name', es: ' Nombre ' })).toEqual({ en: 'Name', es: 'Nombre' });
    });

    it('requires both default-language fields without requiring every optional translation', () => {
        expect(validateTournamentText({ en: 'Name', es: '' }, { en: 'Rules' }, 'en')).toEqual({});
        expect(validateTournamentText({ en: 'Name' }, { en: 'Rules' }, 'es')).toEqual({ 'name:es': 'required', 'description:es': 'required' });
        expect(validateTournamentText({ en: ' ' }, { en: 'Rules' }, 'en')).toEqual({ 'name:en': 'required' });
    });

    it('uses the existing code-point limits for default and translated fields', () => {
        expect(validateTournamentText({ en: '𠮷'.repeat(100) }, { en: '𠮷'.repeat(10000) }, 'en')).toEqual({});
        expect(validateTournamentText({ en: 'a'.repeat(101), es: '𠮷'.repeat(101) }, { en: 'Rules', es: 'a'.repeat(10001) }, 'en')).toEqual({
            'name:en': 'tooLong', 'name:es': 'tooLong', 'description:es': 'tooLong',
        });
    });
});
