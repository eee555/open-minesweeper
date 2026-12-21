import { decodeBoardBitmap } from '@/utils/videoBoard';

const requiredVideoFields = ['board', 'version', 'cpath', 'epath', 'ebspw', 'etpw'] as const;

/** Preserve complete rows and convert legacy Base64 boards without fetching them again. */
export function migrateVideoInfoCacheRow(row: unknown): unknown {
    if (row === null || typeof row !== 'object' || !('data' in row)) return undefined;
    const { data } = row;
    if (data === null || typeof data !== 'object' || Array.isArray(data)) return undefined;
    if (!requiredVideoFields.every((field) => Object.hasOwn(data, field) && Reflect.get(data, field) !== undefined)) return undefined;
    const board: unknown = Reflect.get(data, 'board');
    if (board === null || board instanceof Uint8Array) return row;
    if (typeof board !== 'string') return undefined;
    try {
        return { ...row, data: { ...data, board: decodeBoardBitmap(board) } };
    } catch {
        return undefined;
    }
}
