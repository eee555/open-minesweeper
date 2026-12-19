import { CustomLevel } from './customlevel';

const standardBoards: Record<string, readonly [number, number, number]> = { b: [8, 8, 10], i: [16, 16, 40], e: [16, 30, 99] };

/** Decode the JSON representation once before publishing or caching replay data. */
export function decodeBoardBitmap(bitmap: string): Uint8Array {
    const bytes = atob(bitmap);
    if (btoa(bytes) !== bitmap) throw new Error('Invalid video board bitmap.');
    return Uint8Array.from(bytes, (char) => char.charCodeAt(0));
}

/** Decode the replay's row-major, LSB-first bitmap to the renderer's opened cells. */
export function decodeVideoBoard(level: string | CustomLevel, bitmap: Uint8Array): number[][] | undefined {
    const custom = level instanceof CustomLevel ? level : CustomLevel.fromCode(level);
    const dimensions: readonly [number, number, number] | undefined = custom === undefined
        ? Object.hasOwn(standardBoards, String(level)) ? standardBoards[String(level)] : undefined
        : [custom.row, custom.column, custom.mine];
    if (dimensions === undefined) return undefined;
    const [rows, columns, mines] = dimensions;
    const cells = rows * columns;
    if (![rows, columns, mines, cells].every(Number.isSafeInteger) || rows < 1 || columns < 1 || mines < 0 || mines > cells) return undefined;
    if (bitmap.length !== Math.ceil(cells / 8) || (cells % 8 !== 0 && bitmap[bitmap.length - 1] >> (cells % 8) !== 0)) return undefined;
    const board = Array.from({ length: rows }, () => Array<number>(columns).fill(0));
    let mineCount = 0;
    for (let index = 0; index < cells; index++) {
        if ((bitmap[Math.floor(index / 8)] & (1 << (index % 8))) === 0) continue;
        board[Math.floor(index / columns)][index % columns] = 16;
        mineCount++;
    }
    if (mineCount !== mines) return undefined;
    for (let row = 0; row < rows; row++) {
        for (let column = 0; column < columns; column++) {
            if (board[row][column] !== 16) continue;
            for (let r = Math.max(0, row - 1); r <= Math.min(rows - 1, row + 1); r++) {
                for (let c = Math.max(0, column - 1); c <= Math.min(columns - 1, column + 1); c++) {
                    if (board[r][c] !== 16) board[r][c]++;
                }
            }
        }
    }
    return board;
}
