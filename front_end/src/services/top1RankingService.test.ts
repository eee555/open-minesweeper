import { describe, expect, it } from 'vitest';

import { formatTop1Value, top1Columns, top1Value, top1VideoId } from './top1RankingService';
import type { TopRecords } from './topRankingService';

describe('top1 from shared top records', () => {
    it('uses the first result, converts level Stnb before summing and fills missing values', () => {
        const records: TopRecords = {
            'std:bt': { videos: [{ value: 0, video_id: 1 }, { value: 1000, video_id: 2 }] },
            'std:bb': { videos: [{ value: 1.234567, video_id: 3 }] },
            'std:bs': { videos: [{ value: 2, video_id: 4 }] },
            'std:is': { videos: [{ value: 3, video_id: 5 }] },
            'std:es': { videos: [{ value: 4, video_id: 6 }] },
        };
        expect(top1Columns.map((column) => column.field)).toEqual(['bt', 'bb', 'bs', 'it', 'ib', 'is', 'et', 'eb', 'es', 'sumt', 'sumb', 'sums']);
        expect(formatTop1Value(records, false, 'b', 't')).toBe('0.000');
        expect(formatTop1Value(records, false, 'b', 'b')).toBe('1.235');
        expect(top1Value(records, false, 'b', 'b')).toBe(1.234567);
        expect(top1Value(records, false, 'sum', 's')).toBe(2 * 36 + 3 * 162 + 4 * 435);
        expect(formatTop1Value(records, false, 'sum', 't')).toBe('1999.998');
        expect(formatTop1Value(records, true, 'sum', 't')).toBe('2999.997');
        expect(formatTop1Value(records, true, 'sum', 'b')).toBe('0.000');
        expect(top1VideoId(records, false, 'b', 't')).toBe(1);
        expect(top1VideoId(records, false, 'sum', 't')).toBeUndefined();
        expect(top1VideoId(records, true, 'b', 't')).toBeUndefined();
    });
});
