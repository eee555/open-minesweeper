import $axios from '@/http';
import { waitAccountLinkTask } from '@/services/accountLinkService';
import type { AccountLinkTask } from '@/services/accountLinkService';

interface ZhihuRefreshResult {
    status: 'UPDATED';
    update_time: string;
}

export async function refreshZhihuProfile(id: string, signal?: AbortSignal): Promise<ZhihuRefreshResult> {
    const { data } = await $axios.post<AccountLinkTask<ZhihuRefreshResult>>(`/api/accountlink/zhihu/${id}/refresh`, undefined, { signal });
    return waitAccountLinkTask(data, '/api/accountlink/zhihu/tasks', signal);
}
