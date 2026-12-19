import { readFileSync } from 'node:fs';

import { EvfVideo } from 'ms-toollib';
import { describe, expect, it } from 'vitest';

import { extract_stat, get_software, load_video_file } from './fileIO';

import { parseReplay } from '@/components/VideoAnalyzer/replayParser';

describe('Vibiter replay support', () => {
    it.each([
        ['0.1.1_E_49.236_174_Anonymous.evf', 'Vibiter 0.1.1', 'e', 49236, 174],
        ['0.2.0_B_1.149_5_Anonymous.evf', 'Vibiter 0.2.0', 'b', 1148, 5],
        ['0.2.1_E_43.325_151_Anonymous.evf', 'Vibiter 0.2.1', 'e', 43324, 151],
        ['0.2.2_E_47.483_154_Anonymous.evf', 'Vibiter 0.2.2', 'e', 47483, 154],
    ] as const)('loads %s for uploads and the analyzer', (filename, version, level, timems, bv) => {
        const data = Uint8Array.from(readFileSync(new URL(`../../cypress/fixtures/${filename}`, import.meta.url))).buffer;
        const video = load_video_file(data, 'renamed.evf');
        const replay = parseReplay(data, 'renamed.evf', 'v');
        try {
            expect(video).toBeInstanceOf(EvfVideo);
            expect(get_software(video)).toBe('v');
            expect(video.software).toBe(version);
            expect(video.is_valid()).toBe(0);
            expect(extract_stat(video)).toMatchObject({ software: 'v', mode: '00', level, timems, bv });
            expect(replay).toBeInstanceOf(EvfVideo);
            expect(replay.software).toBe(version);
            expect(replay.rtime_ms).toBe(timems);
        } finally {
            video.free();
            replay.free();
        }
    });
});
