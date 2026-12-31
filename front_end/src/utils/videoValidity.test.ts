import { describe, expect, it } from 'vitest';

import { canUploadWithValidity, hasUnknownValidityReason, videoReviewStatus, videoVersionIssue } from './videoValidity';

describe('video validity policy', () => {
    it.each(['Translated', 'TestChecksum', 'Unfair', 'NotCompleted', 'InvalidEventTiming', 'ModeNotAllowed'])('blocks manual and automatic upload for %s', (reason) => {
        expect(canUploadWithValidity([reason])).toBe(false);
        expect(canUploadWithValidity([reason], true)).toBe(false);
    });

    it.each(['UnknownSoftware', 'TimeOutOfPeriod', 'RoboticMoves', 'MedianHoldTooShort', 'TooManyUltraShortClicks', 'InsufficientDetail', 'InsufficientTraceData', 'SuspectLowEntropyTrace'])('requires manual upload for %s', (reason) => {
        expect(canUploadWithValidity([reason])).toBe(true);
        expect(canUploadWithValidity([reason], true)).toBe(false);
    });

    it.each(['SuspectMedianHold', 'SuspectUltraShortClicks'])('keeps automatic upload enabled for %s', (reason) => {
        expect(canUploadWithValidity([reason])).toBe(true);
        expect(canUploadWithValidity([reason], true)).toBe(true);
    });

    it('allows clean reports and recognizes all sixteen current reasons', () => {
        expect(canUploadWithValidity([], true)).toBe(true);
        expect(hasUnknownValidityReason([
            'UnknownSoftware', 'TimeOutOfPeriod', 'Translated', 'TestChecksum', 'Unfair', 'ModeNotAllowed', 'InsufficientDetail', 'NotCompleted',
            'RoboticMoves', 'MedianHoldTooShort', 'TooManyUltraShortClicks', 'SuspectUltraShortClicks', 'SuspectMedianHold', 'SuspectLowEntropyTrace', 'InsufficientTraceData', 'InvalidEventTiming',
        ])).toBe(false);
    });

    it('uses the requested display priority instead of the native details order', () => {
        expect(videoReviewStatus(['InsufficientDetail', 'TooManyUltraShortClicks', 'RoboticMoves', 'InvalidEventTiming', 'NotCompleted', 'Unfair', 'TestChecksum', 'Translated'])).toBe('translated');
        expect(videoReviewStatus(['InvalidEventTiming', 'NotCompleted'])).toBe('notCompleted');
        expect(videoReviewStatus(['SuspectUltraShortClicks', 'SuspectMedianHold', 'SuspectLowEntropyTrace'])).toBe('suspectLowEntropyTrace');
        expect(videoReviewStatus(['SuspectUltraShortClicks', 'SuspectMedianHold'])).toBe('suspectMedianHold');
        expect(videoReviewStatus(['UnknownSoftware', 'TimeOutOfPeriod', 'ModeNotAllowed'])).toBeUndefined();
    });

    it('checks every reason even when another reason supplies the visible status', () => {
        expect(videoReviewStatus(['RoboticMoves', 'ModeNotAllowed'])).toBe('roboticMoves');
        expect(canUploadWithValidity(['RoboticMoves', 'ModeNotAllowed'])).toBe(false);
        expect(canUploadWithValidity(['TimeOutOfPeriod', 'SuspectMedianHold'], true)).toBe(false);
        expect(canUploadWithValidity(['SuspectMedianHold', 'SuspectUltraShortClicks'], true)).toBe(true);
    });

    it('prioritizes an unknown version over an expired version without changing the status', () => {
        expect(videoVersionIssue([])).toBeUndefined();
        expect(videoVersionIssue(['TimeOutOfPeriod'])).toBe('timeOutOfPeriod');
        expect(videoVersionIssue(['TimeOutOfPeriod', 'UnknownSoftware'])).toBe('unknownSoftware');
    });

    it('does not silently upload reports with future unrecognized reasons', () => {
        expect(hasUnknownValidityReason(['FutureReason'])).toBe(true);
        expect(canUploadWithValidity(['FutureReason'])).toBe(false);
        expect(canUploadWithValidity(['FutureReason'], true)).toBe(false);
    });
});
