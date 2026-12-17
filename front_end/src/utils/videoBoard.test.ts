import { describe, expect, it } from 'vitest';

import { CustomLevel } from './customlevel';
import { decodeBoardBitmap, decodeVideoBoard } from './videoBoard';

describe('replay board bitmap', () => {
    it('converts canonical Base64 transport data to bytes', () => {
        expect(decodeBoardBitmap('IQ==')).toEqual(Uint8Array.of(0x21));
        expect(decodeBoardBitmap('AQI=')).toEqual(Uint8Array.of(1, 2));
        for (const bitmap of ['bad', 'IQ', '*', 'IZ==']) expect(() => decodeBoardBitmap(bitmap)).toThrow();
    });

    it('decodes row-major LSB-first mines and computes opened-cell numbers', () => {
        expect(decodeVideoBoard('c2_3_2', Uint8Array.of(0x21))).toEqual([[16, 2, 1], [1, 2, 16]]);
        expect(decodeVideoBoard(new CustomLevel(1, 7, 2), Uint8Array.of(0x41))).toEqual([[16, 1, 0, 0, 0, 1, 16]]);
    });

    it('handles byte boundaries and every standard level', () => {
        const custom = decodeVideoBoard('c2_5_2', Uint8Array.of(1, 2));
        expect(custom?.[0][0]).toBe(16);
        expect(custom?.[1][4]).toBe(16);
        for (const [level, rows, columns, mines] of [['b', 8, 8, 10], ['i', 16, 16, 40], ['e', 16, 30, 99]] as const) {
            const bytes = new Uint8Array(rows * columns / 8);
            for (let index = 0; index < mines; index++) bytes[Math.floor(index / 8)] |= 1 << (index % 8);
            const board = decodeVideoBoard(level, bytes);
            expect(board).toHaveLength(rows);
            expect(board?.[0]).toHaveLength(columns);
            expect(board?.flat().filter((cell) => cell === 16)).toHaveLength(mines);
        }
    });

    it('omits invalid dimensions, bitmap lengths, mine counts and padding', () => {
        for (const [level, bitmap] of [['unknown', Uint8Array.of(0x21)], ['__proto__', Uint8Array.of(0x21)], ['c0_3_2', Uint8Array.of(0x21)], ['c2_3_2', new Uint8Array()], ['c2_3_2', Uint8Array.of(0x21, 0)], ['c2_3_1', Uint8Array.of(0x21)], ['c1_7_2', Uint8Array.of(0xc1)]] as const) {
            expect(decodeVideoBoard(level, bitmap)).toBeUndefined();
        }
    });
});
