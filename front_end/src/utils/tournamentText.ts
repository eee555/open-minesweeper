import { offlineLanguages } from '@/i18n/language';

export const tournamentTextLanguages = [
    ...offlineLanguages,
    { lang: 'zh', text: '中文' }, { lang: 'zh-tw', text: '繁體中文' },
    { lang: 'ja', text: '日本語' }, { lang: 'ko', text: '한국어' },
    { lang: 'fr', text: 'Français' }, { lang: 'de', text: 'Deutsch' },
    { lang: 'pl', text: 'Polski' }, { lang: 'pt-br', text: 'Português (Brasil)' },
];
export const tournamentTextLimits = { name: 100, description: 10000 } as const;
export type TournamentTextField = keyof typeof tournamentTextLimits;
export type TournamentTextErrors = Record<string, 'required' | 'tooLong'>;

export function normalizeTournamentLanguage(value: string): string {
    try {
        return Intl.getCanonicalLocales(value.trim())[0].toLowerCase();
    } catch {
        throw new Error('tournament.invalid_language');
    }
}

export function tournamentLanguageLabel(code: string): string {
    const known = tournamentTextLanguages.find((language) => language.lang === code.toLowerCase());
    if (known) return known.text;
    try {
        return new Intl.DisplayNames([code], { type: 'language', fallback: 'code' }).of(code) ?? code;
    } catch {
        return code;
    }
}

export function resolveTournamentTranslation(values: Record<string, string>, language: string, defaultLanguage: string): string {
    const entries = Object.entries(values);
    const exact = entries.find(([code]) => code.toLowerCase() === language.toLowerCase())?.[1].trim();
    if (exact !== undefined && exact !== '') return exact;
    const [primary] = language.toLowerCase().split('-');
    const related = entries.find(([code, value]) => code.toLowerCase().split('-')[0] === primary && value.trim() !== '')?.[1].trim();
    return related ?? values[defaultLanguage]?.trim() ?? '';
}

export function validateTournamentText(name: Record<string, string>, description: Record<string, string>, defaultLanguage: string): TournamentTextErrors {
    const errors: TournamentTextErrors = {};
    for (const field of ['name', 'description'] as const) {
        const values = field === 'name' ? name : description;
        if (!values[defaultLanguage]?.trim()) errors[`${field}:${defaultLanguage}`] = 'required';
        for (const [language, text] of Object.entries(values)) {
            if (Array.from(text.trim()).length > tournamentTextLimits[field]) errors[`${field}:${language}`] = 'tooLong';
        }
    }
    return errors;
}

export function serializeTournamentTranslations(values: Record<string, string>): Record<string, string> {
    return Object.fromEntries(Object.entries(values).map(([language, text]): [string, string] => [language, text.trim()]).filter(([, text]) => text !== ''));
}
