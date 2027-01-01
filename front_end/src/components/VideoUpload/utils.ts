import { isRankingRefreshError } from '@/components/Notifications';
import { uploadVideoFile } from '@/services/videoUploadService';
import { sleep } from '@/utils';
import { extract_stat, fileHash, load_video_file } from '@/utils/fileIO';
import { MS_State } from '@/utils/ms_const';
import { getFileExtension } from '@/utils/strings';
import type { VideoAbstract } from '@/utils/videoabstract';
import { canUploadWithValidity, hasUnknownValidityReason, readVideoValidity, videoReviewStatus, videoReviewStatuses, videoReviewStatusKeys } from '@/utils/videoValidity';

export const UploadStatus = ['parse', 'pass', 'filename', 'filesize', 'fileext', 'custom', ...videoReviewStatusKeys, 'awaitingManualApproval', 'identifier', 'needApprove', 'censorship', 'collision', 'identity', 'quota', 'upload', 'process', 'success'] as const;
export type UploadStatus = typeof UploadStatus[number];

export interface UploadEntry {
    hash: string;
    file: File;
    status: UploadStatus;
    stat?: VideoAbstract; // for display
    details?: string[];
}

export interface ParserProgress {
    total: number;
    parsed: number;
}

export interface UploadProgress {
    total: number;
    uploaded: number;
    failed: number;
}

export function fileCollide(e1: UploadEntry, e2: UploadEntry): boolean {
    return e1.hash === e2.hash && getFileExtension(e1.file.name) === getFileExtension(e2.file.name);
}

export function isUploadableEntry(entry: UploadEntry, automatic = false): boolean {
    const uploadableStatuses: UploadStatus[] = ['pass', 'needApprove', ...videoReviewStatusKeys];
    if (!uploadableStatuses.includes(entry.status) || (automatic && entry.status === 'needApprove')) return false;
    if (entry.stat && typeof entry.stat.level !== 'string' && !entry.stat.level.isSupported) return false;
    if (entry.status in videoReviewStatuses) {
        const policy = videoReviewStatuses[entry.status as keyof typeof videoReviewStatuses];
        if (policy.upload === 'never' || (automatic && policy.upload === 'manual')) return false;
    }
    return canUploadWithValidity(entry.details ?? [], automatic);
}

export function uploadStatusType(status: UploadStatus): 'danger' | 'warning' | undefined {
    if (status in videoReviewStatuses) return videoReviewStatuses[status as keyof typeof videoReviewStatuses].type;
    if (status === 'awaitingManualApproval') return 'danger';
    if (status === 'needApprove') return 'warning';
    return undefined;
}

const stateToUploadStatus = {
    [MS_State.Official]: 'success',
    [MS_State.Identifier]: 'identifier',
    [MS_State.Plain]: 'needApprove',
    [MS_State.Frozen]: 'awaitingManualApproval',
} as const;

export async function prepareUploadEntry(file: File): Promise<UploadEntry> {
    const buffer = await file.arrayBuffer();
    const hash = await fileHash(buffer);
    let status: UploadStatus = 'pass';
    if (file.size > 5 * 1024 * 1024) status = 'filesize';
    else if (file.name.length >= 100) status = 'filename';
    else if (!['avf', 'evf', 'rmv', 'mvf'].includes(getFileExtension(file.name))) status = 'fileext';
    if (status !== 'pass') {
        return { hash, file, status };
    }

    let video: ReturnType<typeof load_video_file> | undefined;
    try {
        video = load_video_file(buffer, file.name);
        const stat = extract_stat(video);
        stat.version = video.software;
        const details = readVideoValidity(video);
        status = hasUnknownValidityReason(details) ? 'parse' : videoReviewStatus(details) ?? 'pass';
        if (status !== 'parse' && uploadStatusType(status) !== 'danger' && typeof stat.level !== 'string' && !stat.level.isSupported) status = 'custom';

        try {
            video.analyse_for_features(['pluck']);
            video.current_time = 1e8;
            stat.pluck = video.pluck;
        } catch {
            // pLuck stays unavailable when a replay cannot be analysed for features.
        }
        return { hash, file, status, stat, details };
    } catch {
        return { hash, file, status: 'parse' };
    } finally {
        video?.free();
    }
}

export async function uploadEntry(entry: UploadEntry, delayMs = 0): Promise<UploadEntry> {
    if (!isUploadableEntry(entry)) {
        return entry;
    }
    const previousStatus = entry.status;
    entry.status = 'process';
    if (entry.stat === undefined) {
        entry.status = 'upload';
        return entry;
    }
    if (delayMs > 0) await sleep(delayMs);
    try {
        const result = await uploadVideoFile(entry.file);
        if (result.type === 'success') {
            entry.stat.id = result.id;
            entry.stat.state = result.state;
            entry.stat.upload_time = new Date(Date.now());
            entry.status = stateToUploadStatus[result.state];
        } else {
            entry.status = result.status === 'incomplete' ? 'notCompleted' : result.status;
        }
    } catch (error) {
        entry.status = isRankingRefreshError(error) ? previousStatus : 'upload';
        throw error;
    }
    return entry;
}
