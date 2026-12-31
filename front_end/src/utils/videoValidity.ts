import type { AnyVideo } from './fileIO';

export const videoReviewStatuses = {
    translated: { reason: 'Translated', type: 'danger', upload: 'never' },
    testChecksum: { reason: 'TestChecksum', type: 'danger', upload: 'never' },
    unfair: { reason: 'Unfair', type: 'danger', upload: 'never' },
    notCompleted: { reason: 'NotCompleted', type: 'danger', upload: 'never' },
    invalidEventTiming: { reason: 'InvalidEventTiming', type: 'danger', upload: 'never' },
    roboticMoves: { reason: 'RoboticMoves', type: 'warning', upload: 'manual' },
    medianHoldTooShort: { reason: 'MedianHoldTooShort', type: 'warning', upload: 'manual' },
    tooManyUltraShortClicks: { reason: 'TooManyUltraShortClicks', type: 'warning', upload: 'manual' },
    insufficientDetail: { reason: 'InsufficientDetail', type: 'warning', upload: 'manual' },
    insufficientTraceData: { reason: 'InsufficientTraceData', type: 'warning', upload: 'manual' },
    suspectLowEntropyTrace: { reason: 'SuspectLowEntropyTrace', type: 'warning', upload: 'manual' },
    suspectMedianHold: { reason: 'SuspectMedianHold', type: undefined, upload: 'auto' },
    suspectUltraShortClicks: { reason: 'SuspectUltraShortClicks', type: undefined, upload: 'auto' },
} as const;

export type VideoReviewStatus = keyof typeof videoReviewStatuses;
export const videoReviewStatusKeys = Object.keys(videoReviewStatuses) as VideoReviewStatus[];

const fieldIssues = {
    unknownSoftware: { reason: 'UnknownSoftware', upload: 'manual' },
    timeOutOfPeriod: { reason: 'TimeOutOfPeriod', upload: 'manual' },
    modeNotAllowed: { reason: 'ModeNotAllowed', upload: 'never' },
} as const;

const policies = [...Object.values(videoReviewStatuses), ...Object.values(fieldIssues)];

export function readVideoValidity(video: Pick<AnyVideo, 'is_valid_report'>): string[] {
    const report = video.is_valid_report();
    try {
        return report.details;
    } finally {
        report.free();
    }
}

export function videoReviewStatus(details: readonly string[]): VideoReviewStatus | undefined {
    return videoReviewStatusKeys.find((key) => details.includes(videoReviewStatuses[key].reason));
}

export function hasUnknownValidityReason(details: readonly string[]): boolean {
    return details.some((reason) => !policies.some((policy) => policy.reason === reason));
}

export function canUploadWithValidity(details: readonly string[], automatic = false): boolean {
    return details.every((reason) => {
        const policy = policies.find((candidate) => candidate.reason === reason);
        return policy?.upload === 'auto' || (!automatic && policy?.upload === 'manual');
    });
}

export function videoVersionIssue(details: readonly string[]): 'unknownSoftware' | 'timeOutOfPeriod' | undefined {
    if (details.includes(fieldIssues.unknownSoftware.reason)) return 'unknownSoftware';
    if (details.includes(fieldIssues.timeOutOfPeriod.reason)) return 'timeOutOfPeriod';
    return undefined;
}
