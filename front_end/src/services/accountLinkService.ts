import { promiseTimeout } from '@vueuse/core';

import $axios from '@/http';
import { AccountLinks } from '@/utils/accountlinks';
import type { AccountLinkPlatform, AccountLinkQueueResponse, AccountLinksResponse, MSGamesImportResult, MSGamesImportSummary, MSGamesSyncResult, MSGamesVideo } from '@/utils/accountlinks';
import type { DjangoTaskResultStatus } from '@/utils/common/structInterface';

type AccountLinkUpdateErrorMessageCategory = 'cooldown' | 'empty' | 'indexerror' | 'pageempty' | 'requestexception' | 'timeout' | 'unknown';

const accountLinkUpdateErrorCategories = new Set<string>([
    'cooldown',
    'empty',
    'indexerror',
    'pageempty',
    'requestexception',
    'timeout',
]);

interface AccountLinkUpdateSuccessResponse {
    type: 'success';
}

interface AccountLinkUpdateErrorResponse {
    type: 'error';
    object?: string;
    category?: string;
}

export type AccountLinkUpdateResponse = AccountLinkUpdateSuccessResponse | AccountLinkUpdateErrorResponse;

export async function fetchAccountLinks(userId: number): Promise<AccountLinks> {
    const { data } = await $axios.get<AccountLinksResponse>(`/api/accountlink/${userId}`);
    return new AccountLinks(data);
}

export async function addAccountLink(platform: AccountLinkPlatform, identifier: string): Promise<AccountLinkQueueResponse> {
    const { data } = await $axios.post<AccountLinkQueueResponse>('/api/accountlink/create/', {
        platform,
        identifier,
    });
    return data;
}

// 管理员代纪念账号刷新资料时指定目标用户；不指定则由后端按登录用户处理。
export async function updateAccountLink(platform: AccountLinkPlatform, targetUserId?: number): Promise<AccountLinkUpdateResponse> {
    const body: Record<string, string | number> = { platform };
    if (targetUserId !== undefined) body.user_id = targetUserId;
    const { data } = await $axios.post<AccountLinkUpdateResponse>('/api/accountlink/update/', body);
    return data;
}

export function getAccountLinkUpdateErrorMessageKey(category?: string): string {
    return `accountlink.updateError.${getAccountLinkUpdateErrorMessageCategory(category)}`;
}

function getAccountLinkUpdateErrorMessageCategory(category?: string): AccountLinkUpdateErrorMessageCategory {
    if (category !== undefined && accountLinkUpdateErrorCategories.has(category)) {
        return category as AccountLinkUpdateErrorMessageCategory;
    }
    return 'unknown';
}

export async function fetchMSGamesVideos(msgamesId: number): Promise<MSGamesVideo[]> {
    const { data } = await $axios.get<MSGamesVideo[]>('/api/accountlink/msgames/videos', {
        params: { msgames_id: msgamesId },
    });
    return data;
}

export async function fetchMSGamesImportSummary(msgamesId: number): Promise<MSGamesImportSummary> {
    const { data } = await $axios.get<MSGamesImportSummary>('/api/accountlink/msgames/summary', {
        params: { msgames_id: msgamesId },
    });
    return data;
}

interface AccountLinkTaskErrorResponse {
    type: 'error';
    object: string;
    category: string;
}

export interface AccountLinkTask<T> {
    id: string;
    status: DjangoTaskResultStatus;
    return_value: T | AccountLinkTaskErrorResponse | null;
}

export class AccountLinkTaskError extends Error {
    public readonly object: string;
    public readonly category: string;

    public constructor(object: string, category: string) {
        super(`${object}/${category}`);
        this.object = object;
        this.category = category;
    }
}

function isTaskError(value: object): value is AccountLinkTaskErrorResponse {
    return 'type' in value && value.type === 'error' && 'object' in value && typeof value.object === 'string' && 'category' in value && typeof value.category === 'string';
}

export async function waitAccountLinkTask<T extends object>(task: AccountLinkTask<T>, path: string, signal?: AbortSignal): Promise<T> {
    while (task.status === 'READY' || task.status === 'RUNNING') {
        await promiseTimeout(2000);
        signal?.throwIfAborted();
        const { data } = await $axios.get<AccountLinkTask<T>>(`${path}/${task.id}`, { signal });
        task = data;
    }
    if (task.status === 'FAILED') throw new AccountLinkTaskError('import', 'task_failed');
    if (task.status !== 'SUCCESSFUL' || task.return_value === null) throw new AccountLinkTaskError('import', 'response');
    if (isTaskError(task.return_value)) throw new AccountLinkTaskError(task.return_value.object, task.return_value.category);
    return task.return_value;
}

export async function syncMSGamesVideos(msgamesId: number, signal?: AbortSignal): Promise<MSGamesSyncResult> {
    const { data } = await $axios.post<AccountLinkTask<MSGamesSyncResult>>(`/api/accountlink/msgames/${msgamesId}/sync`, undefined, { signal });
    return waitAccountLinkTask(data, '/api/accountlink/msgames/tasks', signal);
}

export async function importMSGamesVideo(videoId: number, signal?: AbortSignal): Promise<MSGamesImportResult> {
    const { data } = await $axios.post<MSGamesImportResult>(`/api/accountlink/msgames/videos/${videoId}/import`, undefined, { signal });
    return data;
}
