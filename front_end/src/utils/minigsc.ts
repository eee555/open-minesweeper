import { isStandardLevel, MiniGSCDefaults, MS_Mode, MS_State } from './ms_const';
import { TournamentParticipant } from './tournaments';
import type { VideoAbstract } from './videoabstract';

export const MiniGSCBVMin = { b: 10, i: 30, e: 100 } as const;
export const MiniGSCCounts = { b: 10, i: 5, e: 3 } as const;
export type MiniGSCLevel = keyof typeof MiniGSCCounts;
const MiniGSCScoreDefaults = { b: MiniGSCDefaults.bt, i: MiniGSCDefaults.it, e: MiniGSCDefaults.et } as const;
type ScorePair = [number, number];

export function isMiniGSCSupportedVideo(video: VideoAbstract): boolean {
    return isStandardLevel(video.level) && video.mode === MS_Mode.Standard;
}

export function meetsMiniGSCBV(video: VideoAbstract): boolean {
    return isStandardLevel(video.level) && video.bv >= MiniGSCBVMin[video.level];
}

export function isValidMiniGSCVideo(video: VideoAbstract): boolean {
    return isStandardLevel(video.level) && video.state === MS_State.Official && isMiniGSCSupportedVideo(video) && meetsMiniGSCBV(video);
}

function normalizeLevel(level: VideoAbstract['level']): MiniGSCLevel {
    if (level === 'b' || level === 'i' || level === 'e') return level;
    throw new Error(`Unsupported MiniGSC level: ${String(level)}`);
}

export function miniGSCScoreProp(level: MiniGSCLevel, index: number): string {
    return `${level}${index + 1}`;
}

function normalizeScores(videos: ScorePair[] | undefined, count: number, defaultScore: number): ScorePair[] {
    if (!videos || videos.length === 0) return Array.from({ length: count }, (): ScorePair => [0, defaultScore]);
    if (videos.length !== count) throw new Error(`MiniGSC scores must have ${count} entries, got ${videos.length}`);
    return videos;
}

function fillScores(scores: ScorePair[], level: MiniGSCLevel): ScorePair[] {
    const count = MiniGSCCounts[level];
    const defaultScore = MiniGSCScoreDefaults[level];
    return [
        ...scores.slice(0, count),
        ...Array.from({ length: count - Math.min(scores.length, count) }, (): ScorePair => [0, defaultScore]),
    ];
}

export class MiniGSCParticipant extends TournamentParticipant {
    public bt_videos: ScorePair[] = [];
    public it_videos: ScorePair[] = [];
    public et_videos: ScorePair[] = [];
    public b1 = 0;
    public b2 = 0;
    public b3 = 0;
    public b4 = 0;
    public b5 = 0;
    public b6 = 0;
    public b7 = 0;
    public b8 = 0;
    public b9 = 0;
    public b10 = 0;
    public i1 = 0;
    public i2 = 0;
    public i3 = 0;
    public i4 = 0;
    public i5 = 0;
    public e1 = 0;
    public e2 = 0;
    public e3 = 0;

    public constructor(init: Partial<MiniGSCParticipant> = {}) {
        super(init);
        Object.assign(this, init);
        this.bt_videos = normalizeScores(this.bt_videos, MiniGSCCounts.b, MiniGSCDefaults.bt);
        this.it_videos = normalizeScores(this.it_videos, MiniGSCCounts.i, MiniGSCDefaults.it);
        this.et_videos = normalizeScores(this.et_videos, MiniGSCCounts.e, MiniGSCDefaults.et);
        this.applyScores();
    }

    public get bsum(): number {
        return this.bt_videos.reduce((total, [, time]) => total + time, 0);
    }

    public get isum(): number {
        return this.it_videos.reduce((total, [, time]) => total + time, 0);
    }

    public get esum(): number {
        return this.et_videos.reduce((total, [, time]) => total + time, 0);
    }

    public get sum(): number {
        return this.bsum + this.isum + this.esum;
    }

    public override get videos(): VideoAbstract[] | undefined {
        return super.videos;
    }

    public override set videos(videos: VideoAbstract[] | undefined) {
        super.videos = videos;
        this.recalculateScores();
    }

    public override addVideo(video: VideoAbstract): void {
        super.addVideo(video);
        this.recalculateScores();
    }

    public videosOf(level: MiniGSCLevel): ScorePair[] {
        if (level === 'b') return this.bt_videos;
        if (level === 'i') return this.it_videos;
        return this.et_videos;
    }

    public score(level: MiniGSCLevel, index: number): number {
        return this.videosOf(level)[index]?.[1] ?? MiniGSCScoreDefaults[level];
    }

    public levelSum(level: MiniGSCLevel): number {
        if (level === 'b') return this.bsum;
        if (level === 'i') return this.isum;
        return this.esum;
    }

    private applyScores(): void {
        this.b1 = this.score('b', 0);
        this.b2 = this.score('b', 1);
        this.b3 = this.score('b', 2);
        this.b4 = this.score('b', 3);
        this.b5 = this.score('b', 4);
        this.b6 = this.score('b', 5);
        this.b7 = this.score('b', 6);
        this.b8 = this.score('b', 7);
        this.b9 = this.score('b', 8);
        this.b10 = this.score('b', 9);
        this.i1 = this.score('i', 0);
        this.i2 = this.score('i', 1);
        this.i3 = this.score('i', 2);
        this.i4 = this.score('i', 3);
        this.i5 = this.score('i', 4);
        this.e1 = this.score('e', 0);
        this.e2 = this.score('e', 1);
        this.e3 = this.score('e', 2);
    }

    private recalculateScores(): void {
        const scores: Record<MiniGSCLevel, ScorePair[]> = { b: [], i: [], e: [] };
        for (const video of this.videos ?? []) {
            if (!isValidMiniGSCVideo(video)) continue;
            const level = normalizeLevel(video.level);
            if (video.timems >= MiniGSCScoreDefaults[level]) continue;
            scores[level].push([video.id, video.timems]);
        }
        for (const level of ['b', 'i', 'e'] as const) {
            scores[level] = fillScores(scores[level].sort((first, second) => first[1] - second[1]), level);
        }
        this.bt_videos = scores.b;
        this.it_videos = scores.i;
        this.et_videos = scores.e;
        this.applyScores();
    }
}
