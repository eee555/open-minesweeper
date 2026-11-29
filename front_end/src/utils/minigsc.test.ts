import { describe, expect, it } from 'vitest';

import { meetsMiniGSCBV, MiniGSCBVMin, MiniGSCParticipant } from './minigsc';
import { MiniGSCDefaults, MS_Mode } from './ms_const';
import { VideoAbstract } from './videoabstract';
import type { VideoAbstractData } from './videoabstract';

function replay(init: Partial<VideoAbstractData> = {}) {
    return new VideoAbstract({ level: 'b', mode: MS_Mode.Standard, timems: 10000, bv: 10, software: 'e', ...init });
}

describe('MiniGSC score eligibility', () => {
    it.each(['b', 'i', 'e'] as const)('applies the %s BV minimum', (level) => {
        const bv = MiniGSCBVMin[level];
        expect(meetsMiniGSCBV(replay({ level, bv: bv - 1 }))).toBe(false);
        expect(meetsMiniGSCBV(replay({ level, bv }))).toBe(true);
    });
});

describe('MiniGSCParticipant', () => {
    it('fills default scores when no videos are present', () => {
        const participant = new MiniGSCParticipant();

        expect(participant.b1).toBe(MiniGSCDefaults.bt);
        expect(participant.i1).toBe(MiniGSCDefaults.it);
        expect(participant.e1).toBe(MiniGSCDefaults.et);
        expect(participant.sum).toBe(10 * MiniGSCDefaults.bt + 5 * MiniGSCDefaults.it + 3 * MiniGSCDefaults.et);
    });

    it('rejects partial score arrays instead of padding them', () => {
        expect(() => new MiniGSCParticipant({ bt_videos: [[1, 1000]] })).toThrow(/10 entries/);
        expect(() => new MiniGSCParticipant({ it_videos: [] })).not.toThrow();
    });

    it('derives all 18 scores and sums from video records', () => {
        const bt_videos = Array.from({ length: 10 }, (_, index): [number, number] => [index + 1, 1000 + index]);
        const it_videos = Array.from({ length: 5 }, (_, index): [number, number] => [index + 100, 2000 + index]);
        const et_videos = Array.from({ length: 3 }, (_, index): [number, number] => [index + 200, 3000 + index]);
        const participant = new MiniGSCParticipant({ bt_videos, it_videos, et_videos });

        expect(participant.b1).toBe(1000);
        expect(participant.b10).toBe(1009);
        expect(participant.i5).toBe(2004);
        expect(participant.e3).toBe(3002);
        expect(participant.bsum).toBe(bt_videos.reduce((total, [, time]) => total + time, 0));
        expect(participant.isum).toBe(it_videos.reduce((total, [, time]) => total + time, 0));
        expect(participant.esum).toBe(et_videos.reduce((total, [, time]) => total + time, 0));
        expect(participant.sum).toBe(participant.bsum + participant.isum + participant.esum);
    });
});
