import { readFileSync } from 'node:fs';

import { describe, expect, it } from 'vitest';

import { extract_stat, load_video_file } from './fileIO';

import { parseReplay } from '@/components/VideoAnalyzer/replayParser';

describe('Vibiter replay support', () => {
    it.each([
        ['0.1.1_E_49.236_174_Anonymous.evf', 'Vibiter 0.1.1', 'e', 49236, 174, 0],
        ['0.2.0_B_1.149_5_Anonymous.evf', 'Vibiter 0.2.0', 'b', 1148, 5, 0],
        ['0.2.1_E_43.325_151_Anonymous.evf', 'Vibiter 0.2.1', 'e', 43324, 151, 0],
        ['0.2.2_E_47.483_154_Anonymous.evf', 'Vibiter 0.2.2', 'e', 47483, 154, 0],
        ['0.3.0_B_3.551_14_Anonymous.evf', 'Vibiter 0.3.0', 'b', 3550, 14, 0],
        ['0.3.1_B_0.000_1_Anonymous.evf', 'Vibiter 0.3.1', 'b', 0, 1, 3],
        ['0.5.0_B_2.091_13_Anonymous.evf', 'Vibiter 0.5.0', 'b', 2091, 13, 0],
        ['0.5.1_I_14.376_67_Anonymous.evf', 'Vibiter 0.5.1', 'i', 14376, 67, 0],
    ] as const)('loads %s for uploads and the analyzer', (filename, version, level, timems, bv, reviewCode) => {
        const data = Uint8Array.from(readFileSync(new URL(`../../cypress/fixtures/${filename}`, import.meta.url))).buffer;
        const video = load_video_file(data, 'renamed.evf');
        const replay = parseReplay(data, 'renamed.evf', 'v');
        try {
            expect(video.software).toBe(version);
            expect(video.is_valid()).toBe(reviewCode);
            expect(extract_stat(video)).toMatchObject({ software: 'v', mode: '00', level, timems, bv });
            expect(replay.software).toBe(version);
            expect(replay.rtime_ms).toBe(timems);
            expect(replay.is_valid()).toBe(reviewCode);
        } finally {
            video.free();
            replay.free();
        }
    });
});

describe('Legacy replay review', () => {
    it.each([
        ['Exp_FL_35.09_3BV=132_3BVs=3.76_Pu Tian Yi(Hu Bei).avf', 0],
        ['Lin_Jin_Fan_Exp_60.623bv207.mvf', 3],
        ['3819-Time-1616-NF-9469-32-20151031.rmv', 0],
    ] as const)('preserves the review result for %s', (filename, reviewCode) => {
        const data = Uint8Array.from(readFileSync(new URL(`../../cypress/fixtures/${filename}`, import.meta.url))).buffer;
        const video = load_video_file(data, filename);
        try {
            expect(video.is_completed).toBe(true);
            expect(video.is_valid()).toBe(reviewCode);
        } finally {
            video.free();
        }
    });
});
