export const generalCellTypes = ['video', 'boolean', 'date', 'string', 'number'] as const;
export type GeneralCellType = typeof generalCellTypes[number];
export interface GeneralColumn { key: string; label: string; type: GeneralCellType }
export interface GeneralTournamentData {
    name: Record<string, string>;
    description: Record<string, string>;
    row_type: GeneralColumn[];
    registration_mode: 'fixed' | 'window';
    participant_duration: number | null;
}
export interface GeneralConfig extends Omit<GeneralTournamentData, 'row_type'> {
    start_time: string;
    end_time: string;
    live_update: boolean;
    allow_arbiter: boolean;
}
export type GeneralCell = null | boolean | string | { id: number; text: string } | { value: number; text: string };
export type GeneralIdentity = { user_id: number; display_name?: never } | { user_id: null; display_name: string };
export type GeneralResultInput = GeneralIdentity & { rank: number; rank_score: number; row_data: Record<string, GeneralCell> };
export interface GeneralResultsFile {
    tournament_id: number;
    row_type: GeneralColumn[];
    results: GeneralResultInput[];
}
export interface GeneralResult {
    id: number;
    user_id: number;
    display_name: string;
    rank: number | null;
    rank_score: number;
    row_data: Record<string, unknown>;
}
const reservedKeys = new Set(['tournament_id', 'results', 'user_id', 'display_name', 'start_time', 'end_time', 'token', 'rank', 'rank_score', 'row_data']);
const object = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);
const length = (value: string) => Array.from(value).length;
const integer = (value: unknown, min: number, max: number): value is number => typeof value === 'number' && Number.isSafeInteger(value) && value >= min && value <= max;

export function validGeneralCell(value: unknown, type: GeneralCellType): value is GeneralCell {
    if (value === null) return true;
    if (type === 'boolean') return typeof value === 'boolean';
    if (type === 'string') return typeof value === 'string' && length(value) <= 40;
    if (type === 'date') return typeof value === 'string' && (/(?:Z|[+-]\d{2}:\d{2})$/i).test(value) && Number.isFinite(Date.parse(value));
    if (!object(value) || typeof value.text !== 'string' || length(value.text) > 40 || Object.keys(value).length !== 2) return false;
    if (type === 'video') return integer(value.id, 1, Number.MAX_SAFE_INTEGER);
    return typeof value.value === 'number' && Number.isFinite(value.value);
}

export function validateGeneralColumns(columns: unknown): asserts columns is GeneralColumn[] {
    const keys = new Set<string>();
    if (!Array.isArray(columns) || columns.length > 20) throw new Error('general.invalid_columns');
    for (const column of columns as unknown[]) {
        if (!object(column) || Object.keys(column).length !== 3 || Object.keys(column).some((key) => !['key', 'label', 'type'].includes(key)) || typeof column.key !== 'string' || typeof column.label !== 'string' || typeof column.type !== 'string') throw new Error('general.invalid_columns');
        if (!(/^[A-Za-z0-9_]{1,32}$/).test(column.key) || keys.has(column.key) || reservedKeys.has(column.key) || length(column.label) < 1 || length(column.label) > 20 || !generalCellTypes.some((type) => type === column.type)) throw new Error('general.invalid_columns');
        keys.add(column.key);
    }
}

export function parseGeneralResults(text: string, tournamentId: number): GeneralResultsFile {
    const input: unknown = JSON.parse(text);
    if (!object(input) || typeof input.tournament_id !== 'number' || input.tournament_id !== tournamentId || !Array.isArray(input.results) || Object.keys(input).some((key) => !['tournament_id', 'row_type', 'results'].includes(key))) throw new Error('general.invalid_file');
    validateGeneralColumns(input.row_type);
    const seen = new Set<string>();
    const columnMap = new Map(input.row_type.map((column) => [column.key, column.type]));
    const results = input.results.map((item: unknown) => {
        if (!object(item) || !integer(item.rank, 1, 65535) || !integer(item.rank_score, 0, 65535) || !object(item.row_data)) throw new Error('general.invalid_score');
        if (Object.keys(item).some((key) => !['user_id', 'display_name', 'rank', 'rank_score', 'row_data'].includes(key))) throw new Error('general.invalid_file');
        let identity: GeneralIdentity;
        if (item.user_id === null) {
            if (typeof item.display_name !== 'string' || item.display_name.length === 0 || item.display_name !== item.display_name.trim() || length(item.display_name) > 100) throw new Error('general.invalid_display_name');
            identity = { user_id: null, display_name: item.display_name };
        } else {
            if (!integer(item.user_id, 1, Number.MAX_SAFE_INTEGER) || item.display_name !== undefined) throw new Error('general.invalid_identity');
            identity = { user_id: item.user_id };
        }
        const key = JSON.stringify(identity);
        if (seen.has(key)) throw new Error('general.duplicate');
        seen.add(key);
        const cells: [string, GeneralCell][] = [];
        for (const [cellKey, value] of Object.entries(item.row_data)) {
            const type = columnMap.get(cellKey);
            if (!type || !validGeneralCell(value, type)) throw new Error('general.invalid_cell');
            cells.push([cellKey, value]);
        }
        return { ...identity, rank: item.rank, rank_score: item.rank_score, row_data: Object.fromEntries(cells) };
    });
    return { tournament_id: input.tournament_id, row_type: input.row_type, results };
}

export function generalPoints(weight: number, raw: number, total: number): number {
    return total === 0 ? 0 : Math.ceil(weight * raw / total);
}
