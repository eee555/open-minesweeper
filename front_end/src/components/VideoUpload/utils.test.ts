import { readFileSync } from 'node:fs';

import { afterEach, describe, expect, it, vi } from 'vitest';

import { isUploadableEntry, prepareUploadEntry, uploadEntry, uploadStatusType } from './utils';
import type { UploadEntry, UploadStatus } from './utils';

import { MS_State } from '@/utils/ms_const';
import { readVideoValidity } from '@/utils/videoValidity';

const { upload, rankingRefresh } = vi.hoisted(() => ({ upload: vi.fn(), rankingRefresh: vi.fn(() => false) }));
vi.mock('@/services/videoUploadService', () => ({ uploadVideoFile: upload }));
vi.mock('@/components/Notifications', () => ({ isRankingRefreshError: rankingRefresh }));
vi.mock('@/utils/videoValidity', async (importOriginal) => {
    const actual = await importOriginal<{ readVideoValidity: typeof readVideoValidity }>();
    return { ...actual, readVideoValidity: vi.fn(actual.readVideoValidity) };
});

function fixture(name = 'Exp_FL_35.09_3BV=132_3BVs=3.76_Pu Tian Yi(Hu Bei).avf'): File {
    return new File([Uint8Array.from(readFileSync(new URL(`../../../cypress/fixtures/${name}`, import.meta.url))).buffer], name);
}

function entry(status: UploadStatus = 'pass', details: string[] = []): UploadEntry {
    return { file: new File(['video'], 'video.evf'), hash: 'video', status, details };
}

afterEach(() => {
    vi.restoreAllMocks();
    vi.mocked(readVideoValidity).mockReset();
    upload.mockReset();
    rankingRefresh.mockReset().mockReturnValue(false);
});

describe('upload entry validity', () => {
    it.each([
        ['Exp_FL_35.09_3BV=132_3BVs=3.76_Pu Tian Yi(Hu Bei).avf', 'pass', 'Arbiter 0.52.3'],
        ['0.3.1_B_0.000_1_Anonymous.evf', 'insufficientTraceData', 'Vibiter 0.3.1'],
        ['Lin_Jin_Fan_Exp_60.623bv207.mvf', 'insufficientDetail', 'Minesweeper Clone 0.97 beta'],
        ['c_10_39.832_24_0.477_Pu Tian Yi(Hu Bei)_fail.evf', 'notCompleted', '元3.3.1'],
    ] as const)('uses the report and software version for %s', async (name, status, version) => {
        const result = await prepareUploadEntry(fixture(name));
        expect(result.status).toBe(status);
        expect(result.stat?.version).toBe(version);
        expect(result.details).toBeDefined();
    });

    it('prioritizes the short median hold from the AOS sample over its native primary reason', async () => {
        const result = await prepareUploadEntry(fixture('b_0_4.514_10_2.215_AOS.evf'));
        expect(result.stat?.version).toBe('元3.3.4');
        expect(result.details).toEqual(['TooManyUltraShortClicks', 'MedianHoldTooShort']);
        expect(result.status).toBe('medianHoldTooShort');
        expect(uploadStatusType(result.status)).toBe('warning');
        expect(isUploadableEntry(result)).toBe(true);
        expect(isUploadableEntry(result, true)).toBe(false);
    });

    it('uses NotCompleted from the report even for an otherwise completed fixture', async () => {
        vi.mocked(readVideoValidity).mockReturnValueOnce(['NotCompleted']);
        const result = await prepareUploadEntry(fixture());
        expect(result.status).toBe('notCompleted');
        expect(isUploadableEntry(result)).toBe(false);
    });

    it('allows manual upload but skips automatic upload for version issues', async () => {
        vi.mocked(readVideoValidity).mockReturnValueOnce(['UnknownSoftware', 'TimeOutOfPeriod']);
        const result = await prepareUploadEntry(fixture());
        expect(result.status).toBe('pass');
        expect(isUploadableEntry(result)).toBe(true);
        expect(isUploadableEntry(result, true)).toBe(false);
    });

    it('blocks an unsupported mode even when the visible status is a warning', async () => {
        vi.mocked(readVideoValidity).mockReturnValueOnce(['RoboticMoves', 'ModeNotAllowed']);
        const result = await prepareUploadEntry(fixture());
        expect(result.status).toBe('roboticMoves');
        expect(isUploadableEntry(result)).toBe(false);
        await uploadEntry(result);
        expect(upload).not.toHaveBeenCalled();
    });

    it('keeps an unsupported custom board blocked even with a manual-review reason', async () => {
        vi.mocked(readVideoValidity).mockReturnValueOnce(['SuspectMedianHold']);
        const result = await prepareUploadEntry(fixture('4376-Custom-FL-30x24-860.360-357-226m-20220522.avf'));
        expect(result.status).toBe('custom');
        expect(isUploadableEntry(result)).toBe(false);
        expect(isUploadableEntry(result, true)).toBe(false);
    });

    it.each([
        ['translated', false, false, 'danger'],
        ['testChecksum', false, false, 'danger'],
        ['unfair', false, false, 'danger'],
        ['notCompleted', false, false, 'danger'],
        ['invalidEventTiming', false, false, 'danger'],
        ['roboticMoves', true, false, 'warning'],
        ['medianHoldTooShort', true, false, 'warning'],
        ['tooManyUltraShortClicks', true, false, 'warning'],
        ['insufficientDetail', true, false, 'warning'],
        ['insufficientTraceData', true, false, 'warning'],
        ['suspectLowEntropyTrace', true, false, 'warning'],
        ['suspectMedianHold', true, true, undefined],
        ['suspectUltraShortClicks', true, true, undefined],
    ] as const)('keeps status %s consistent with its upload permission and style', (status, manual, automatic, type) => {
        expect(isUploadableEntry(entry(status))).toBe(manual);
        expect(isUploadableEntry(entry(status), true)).toBe(automatic);
        expect(uploadStatusType(status)).toBe(type);
    });

    it('treats a new unknown reason as a parse failure instead of uploading', async () => {
        vi.mocked(readVideoValidity).mockReturnValueOnce(['FutureReason']);
        const result = await prepareUploadEntry(fixture());
        expect(result.status).toBe('parse');
        expect(isUploadableEntry(result, true)).toBe(false);
    });
});

describe('manual upload of review warnings', () => {
    it('submits the AOS warning manually and respects an unchanged backend frozen response', async () => {
        const result = await prepareUploadEntry(fixture('b_0_4.514_10_2.215_AOS.evf'));
        upload.mockResolvedValueOnce({ type: 'success', id: 18, state: MS_State.Frozen });
        await uploadEntry(result);
        expect(upload).toHaveBeenCalledWith(result.file);
        expect(result.stat?.id).toBe(18);
        expect(result.stat?.state).toBe(MS_State.Frozen);
        expect(result.status).toBe('awaitingManualApproval');
        expect(uploadStatusType(result.status)).toBe('danger');
        expect(isUploadableEntry(result)).toBe(false);
        expect(isUploadableEntry(result, true)).toBe(false);
    });

    it('submits a manual-only warning and preserves the backend state', async () => {
        const result = await prepareUploadEntry(fixture('0.3.1_B_0.000_1_Anonymous.evf'));
        upload.mockResolvedValueOnce({ type: 'success', id: 17, state: MS_State.Plain });
        await uploadEntry(result);
        expect(upload).toHaveBeenCalledWith(result.file);
        expect(result.status).toBe('needApprove');
        expect(uploadStatusType(result.status)).toBe('warning');
        expect(result.stat?.id).toBe(17);
    });

    it('maps the unchanged backend incomplete error to the detailed status', async () => {
        const result = await prepareUploadEntry(fixture());
        upload.mockResolvedValueOnce({ type: 'error', status: 'incomplete' });
        await uploadEntry(result);
        expect(result.status).toBe('notCompleted');
    });

    it('restores a detailed status after a retryable ranking refresh failure', async () => {
        const result = await prepareUploadEntry(fixture('0.3.1_B_0.000_1_Anonymous.evf'));
        const error = new Error('Ranking refresh');
        rankingRefresh.mockReturnValueOnce(true);
        upload.mockRejectedValueOnce(error);
        await expect(uploadEntry(result)).rejects.toBe(error);
        expect(result.status).toBe('insufficientTraceData');
    });
});
