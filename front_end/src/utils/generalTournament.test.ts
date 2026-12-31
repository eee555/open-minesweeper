import { describe, expect, it } from 'vitest';

import { generalPoints, parseGeneralResults, validateGeneralColumns, validGeneralCell } from './generalTournament';
import type { GeneralColumn, GeneralResultsFile } from './generalTournament';

const columns: GeneralColumn[] = [
    { key: 'flag', label: 'Qualified', type: 'boolean' }, { key: 'score', label: 'Score', type: 'number' },
    { key: 'note', label: 'Note', type: 'string' }, { key: 'replay', label: 'Replay', type: 'video' }, { key: 'date', label: 'Date', type: 'date' },
];
const row = { user_id: 7, rank: 1, rank_score: 0, row_data: { flag: false, score: { value: 0, text: '' }, note: ' null ', replay: null, date: '2026-12-27T00:00:00Z' } };
const file = (results: unknown[], tournament_id = 42, row_type: unknown = columns) => JSON.stringify({ tournament_id, row_type, results });

describe('general result files', () => {
    it('preserves native cells, whitespace, zero, false and missing cells', () => {
        const result: GeneralResultsFile = parseGeneralResults(file([row]), 42);
        expect(result).toEqual({ tournament_id: 42, row_type: columns, results: [row] });
        expect(parseGeneralResults(file([{ ...row, row_data: {} }]), 42).results[0].row_data).toEqual({});
    });
    it('validates cells against the column definitions in the file', () => {
        const row_type: GeneralColumn[] = [{ key: 'flag', label: 'Text instead', type: 'string' }];
        const result = { ...row, row_data: { flag: ' false ' } };
        expect(parseGeneralResults(file([result], 42, row_type), 42)).toEqual({ tournament_id: 42, row_type, results: [result] });
        expect(() => parseGeneralResults(file([{ ...row, row_data: { flag: false } }], 42, row_type), 42)).toThrow('general.invalid_cell');
        expect(() => parseGeneralResults(file([{ ...row, row_data: { score: null } }], 42, row_type), 42)).toThrow('general.invalid_cell');
    });
    it('allows empty definitions only when no cells need them', () => {
        expect(parseGeneralResults(file([], 42, []), 42)).toEqual({ tournament_id: 42, row_type: [], results: [] });
        expect(parseGeneralResults(file([{ ...row, row_data: {} }], 42, []), 42).results[0].row_data).toEqual({});
        expect(() => parseGeneralResults(file([row], 42, []), 42)).toThrow('general.invalid_cell');
    });
    it.each([
        null, [], {}, { tournament_id: 42, results: [] }, { tournament_id: 42, row_type: columns },
        { tournament_id: '42', row_type: columns, results: [] }, { tournament_id: 42, row_type: columns, results: {} },
        { tournament_id: 42, row_type: columns, results: [], extra: null },
    ].map((document) => [document]))('rejects legacy or malformed documents %j', (document) => {
        expect(() => parseGeneralResults(JSON.stringify(document), 42)).toThrow();
    });
    it('rejects invalid JSON', () => {
        expect(() => parseGeneralResults('{', 42)).toThrow(SyntaxError);
    });
    it('uses explicit identities and rejects duplicate or unexpected fields', () => {
        expect(parseGeneralResults(file([{ ...row, user_id: null, display_name: 'Alice' }, { ...row, user_id: null, display_name: 'alice' }]), 42).results).toHaveLength(2);
        for (const results of [[row, row], [{ ...row, user_id: null, display_name: 'Alice' }, { ...row, user_id: null, display_name: 'Alice' }], [{ ...row, user_id: 0 }], [{ ...row, user_id: null, display_name: ' Alice' }], [{ ...row, user_id: '7' }], [{ ...row, display_name: 'Alice' }], [{ ...row, start_time: '2026-01-01' }]]) {
            expect(() => parseGeneralResults(file(results), 42)).toThrow();
        }
        expect(() => parseGeneralResults(file([row], 43), 42)).toThrow();
    });
    it.each([undefined, null, -1, 65536, 1.5, '2', true])('rejects invalid raw score %s', (rank_score) => {
        expect(() => parseGeneralResults(file([{ ...row, rank_score }]), 42)).toThrow();
    });
    it.each([undefined, null, 0, -1, 65536, 1.5, '2', true])('rejects invalid rank %s', (rank) => {
        expect(() => parseGeneralResults(file([{ ...row, rank }]), 42)).toThrow('general.invalid_score');
    });
    it.each([null, [], false, 'cells'].map((row_data) => [row_data]))('rejects malformed row data %j', (row_data) => {
        expect(() => parseGeneralResults(file([{ ...row, row_data }]), 42)).toThrow('general.invalid_score');
    });
    it('rejects malformed compound cells and extra fields', () => {
        for (const score of [0, { value: 0 }, { value: 0, text: '', extra: null }, { value: '0', text: '' }, { value: 0, text: false }]) {
            expect(() => parseGeneralResults(file([{ ...row, row_data: { score } }]), 42)).toThrow('general.invalid_cell');
        }
    });
    it('checks timezone, finite values, compound structure and unicode code points', () => {
        expect(validGeneralCell('2026-01-01T10:00:00', 'date')).toBe(false);
        expect(validGeneralCell({ value: Infinity, text: 'Infinity' }, 'number')).toBe(false);
        expect(validGeneralCell({ id: 5, text: '𠮷'.repeat(40) }, 'video')).toBe(true);
        expect(validGeneralCell({ id: 5, text: '𠮷'.repeat(41) }, 'video')).toBe(false);
        expect(validGeneralCell({ value: -1.5, text: 'negative' }, 'number')).toBe(true);
        expect(validGeneralCell(0, 'boolean')).toBe(false);
    });
    it('ceil-normalizes shares independently, including external shares', () => {
        expect(generalPoints(1, 1, 10)).toBe(1);
        expect(generalPoints(101, 1, 3)).toBe(34);
        expect(generalPoints(0, 1, 3)).toBe(0);
        expect(generalPoints(100, 0, 0)).toBe(0);
        expect(generalPoints(200, 1, 3) - generalPoints(300, 1, 3)).toBe(-33);
    });
    it('preserves valid keys that coincide with JavaScript prototype property names', () => {
        const prototypeColumns: GeneralColumn[] = ['__proto__', 'constructor', 'toString'].map((key) => ({ key, label: key, type: 'number' }));
        validateGeneralColumns(prototypeColumns);
        const row_data = Object.fromEntries(prototypeColumns.map(({ key }) => [key, { value: 0, text: 'zero' }]));
        const result = parseGeneralResults(file([{ ...row, row_data }], 42, prototypeColumns), 42);
        for (const { key } of prototypeColumns) {
            expect(Object.hasOwn(result.results[0].row_data, key)).toBe(true);
            expect(result.results[0].row_data[key]).toEqual({ value: 0, text: 'zero' });
        }
        expect(Object.getPrototypeOf(result.results[0].row_data)).toBe(Object.prototype);
        expect(parseGeneralResults(JSON.stringify(result), 42)).toEqual(result);
        expect(() => parseGeneralResults(file([{ ...row, row_data }], 42, []), 42)).toThrow('general.invalid_cell');
    });
});

describe('general column definitions', () => {
    it('accepts empty definitions, all cell types and the current limits', () => {
        const maximum: unknown = Array.from({ length: 20 }, (_, index) => ({ key: `${index}`.padEnd(32, '_'), label: '𠮷'.repeat(20), type: 'number' }));
        expect(() => {
            validateGeneralColumns([]);
        }).not.toThrow();
        expect(() => {
            validateGeneralColumns(columns);
        }).not.toThrow();
        validateGeneralColumns(maximum);
        expect(maximum[0].key).toHaveLength(32);
        expect(maximum).toHaveLength(20);
    });
    it.each([
        undefined, null, false, 1, 'columns', {}, { length: 0 },
        [null], [[]], [false], ['column'], [{}],
        [{ label: 'Flag', type: 'boolean' }], [{ key: 'flag', type: 'boolean' }], [{ key: 'flag', label: 'Flag' }],
        [{ key: 'flag', label: 'Flag', type: 'boolean', extra: null }],
        [{ key: 'flag', label: 'Flag', extra: 'boolean' }],
        [{ key: 1, label: 'Flag', type: 'boolean' }], [{ key: null, label: 'Flag', type: 'boolean' }],
        [{ key: 'flag', label: 1, type: 'boolean' }], [{ key: 'flag', label: null, type: 'boolean' }],
        [{ key: 'flag', label: ['Flag'], type: 'boolean' }],
        [{ key: 'flag', label: 'Flag', type: null }], [{ key: 'flag', label: 'Flag', type: 1 }],
        [{ key: 'flag', label: 'Flag', type: ['boolean'] }], [{ key: 'flag', label: 'Flag', type: 'unknown' }],
        [{ key: '', label: 'Flag', type: 'boolean' }], [{ key: 'a'.repeat(33), label: 'Flag', type: 'boolean' }],
        [{ key: 'invalid-key', label: 'Flag', type: 'boolean' }], [{ key: 'flag', label: '', type: 'boolean' }],
        [{ key: 'flag', label: '𠮷'.repeat(21), type: 'boolean' }],
        [columns[0], columns[0]],
        Array.from({ length: 21 }, (_, index) => ({ key: `key${index}`, label: 'Flag', type: 'boolean' })),
    ].map((row_type) => [row_type]))('safely rejects malformed definitions %j in validation and JSON imports', (row_type) => {
        expect(() => {
            validateGeneralColumns(row_type);
        }).toThrow('general.invalid_columns');
        expect(() => parseGeneralResults(JSON.stringify({ tournament_id: 42, row_type, results: [] }), 42)).toThrow('general.invalid_columns');
    });
    it.each(['tournament_id', 'results', 'user_id', 'display_name', 'start_time', 'end_time', 'token', 'rank', 'rank_score', 'row_data'])('rejects the reserved key %s', (key) => {
        const row_type = [{ key, label: 'Reserved', type: 'number' }];
        expect(() => {
            validateGeneralColumns(row_type);
        }).toThrow('general.invalid_columns');
        expect(() => parseGeneralResults(file([], 42, row_type), 42)).toThrow('general.invalid_columns');
    });
});
