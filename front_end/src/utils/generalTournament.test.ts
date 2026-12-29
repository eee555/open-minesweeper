import { describe, expect, it } from 'vitest';

import { generalPoints, parseGeneralResults, validateGeneralColumns, validGeneralCell } from './generalTournament';
import type { GeneralColumn } from './generalTournament';

const columns: GeneralColumn[] = [
    { key: 'flag', label: 'Qualified', type: 'boolean' }, { key: 'score', label: 'Score', type: 'number' },
    { key: 'note', label: 'Note', type: 'string' }, { key: 'replay', label: 'Replay', type: 'video' }, { key: 'date', label: 'Date', type: 'date' },
];
const row = { user_id: 7, rank: 1, rank_score: 0, row_data: { flag: false, score: { value: 0, text: '' }, note: ' null ', replay: null, date: '2026-12-27T00:00:00Z' } };
const file = (results: unknown[], tournament_id = 42) => JSON.stringify({ tournament_id, results });

describe('general result files', () => {
    it('preserves native cells, whitespace, zero, false and missing cells', () => {
        expect(parseGeneralResults(file([row]), 42, columns)).toEqual([row]);
        expect(parseGeneralResults(file([{ ...row, row_data: {} }]), 42, columns)[0].row_data).toEqual({});
    });
    it('uses explicit identities and rejects duplicate or unexpected fields', () => {
        expect(parseGeneralResults(file([{ ...row, user_id: null, display_name: 'Alice' }, { ...row, user_id: null, display_name: 'alice' }]), 42, columns)).toHaveLength(2);
        for (const results of [[row, row], [{ ...row, user_id: 0 }], [{ ...row, user_id: null, display_name: ' Alice' }], [{ ...row, user_id: '7' }], [{ ...row, start_time: '2026-01-01' }]]) {
            expect(() => parseGeneralResults(file(results), 42, columns)).toThrow();
        }
        expect(() => parseGeneralResults(file([row], 43), 42, columns)).toThrow();
    });
    it.each([undefined, null, -1, 65536, 1.5, '2', true])('rejects invalid raw score %s', (rank_score) => {
        expect(() => parseGeneralResults(file([{ ...row, rank_score }]), 42, columns)).toThrow();
    });
    it('checks timezone, finite values, compound structure and unicode code points', () => {
        expect(validGeneralCell('2026-01-01T10:00:00', 'date')).toBe(false);
        expect(validGeneralCell({ value: Infinity, text: 'Infinity' }, 'number')).toBe(false);
        expect(validGeneralCell({ id: 5, text: '𠮷'.repeat(40) }, 'video')).toBe(true);
        expect(validGeneralCell({ id: 5, text: '𠮷'.repeat(41) }, 'video')).toBe(false);
        expect(validGeneralCell({ value: -1.5, text: 'negative' }, 'number')).toBe(true);
        expect(validGeneralCell(0, 'boolean')).toBe(false);
        expect(() => {
            validateGeneralColumns([{ key: 'value', label: '𠮷'.repeat(20), type: 'number' }]);
        }).not.toThrow();
        expect(() => {
            validateGeneralColumns([{ key: 'rank', label: 'Reserved', type: 'number' }]);
        }).toThrow();
        expect(() => {
            validateGeneralColumns([columns[0], columns[0]]);
        }).toThrow();
    });
    it('ceil-normalizes shares independently, including external shares', () => {
        expect(generalPoints(1, 1, 10)).toBe(1);
        expect(generalPoints(101, 1, 3)).toBe(34);
        expect(generalPoints(0, 1, 3)).toBe(0);
        expect(generalPoints(100, 0, 0)).toBe(0);
        expect(generalPoints(200, 1, 3) - generalPoints(300, 1, 3)).toBe(-33);
    });
    it('preserves valid keys that coincide with JavaScript prototype property names', () => {
        const prototypeColumns: GeneralColumn[] = [{ key: '__proto__', label: 'Prototype', type: 'number' }];
        validateGeneralColumns(prototypeColumns);
        const json = '{"tournament_id":42,"results":[{"user_id":7,"rank":1,"rank_score":1,"row_data":{"__proto__":{"value":0,"text":"zero"}}}]}';
        const result = parseGeneralResults(json, 42, prototypeColumns);
        expect(Object.hasOwn(result[0].row_data, '__proto__')).toBe(true);
        expect(parseGeneralResults(JSON.stringify({ tournament_id: 42, results: result }), 42, prototypeColumns)[0].row_data.__proto__).toEqual({ value: 0, text: 'zero' });
    });
});
