import type { AxiosResponse } from 'axios';
import { isAxiosError } from 'axios';

import { isTournamentBusyError } from '@/utils/tournamentErrors';

export type NotificationKind = 'notification' | 'message';
export type NotificationType = 'error' | 'success' | 'warning' | 'info';

export interface NotificationPayload {
    kind?: NotificationKind;
    type: NotificationType;
    title?: string;
    titleKey?: string;
    message?: string;
    messageKey?: string;
    duration?: number;
    offset?: number;
}

export type NotificationHandler = (payload: NotificationPayload) => void;

let handler: NotificationHandler | undefined;
const pending: NotificationPayload[] = [];

export function setNotificationHandler(next: NotificationHandler | undefined): void {
    handler = next;
    const current = next;
    if (!current) return;
    const queued = pending.splice(0, pending.length);
    for (const payload of queued) current(payload);
}

export function notify(payload: NotificationPayload): void {
    if (handler) {
        handler(payload);
    } else {
        pending.push(payload);
    }
}

export function notifyError(options: Omit<NotificationPayload, 'type'>): void {
    notify({ ...options, type: 'error' });
}

export function notifySuccess(options: Omit<NotificationPayload, 'type'>): void {
    notify({ ...options, type: 'success' });
}

const notificationMessageKey: Record<number, string> = {
    200: 'response.OK',
    400: 'response.BadRequest',
    403: 'response.Forbidden',
    404: 'response.NotFound',
    413: 'response.PayloadTooLarge',
    415: 'response.UnsupportedMediaType',
    429: 'response.TooManyRequests',
    500: 'response.InternalServerError',
};

export function isRankingRefreshError(error: unknown): boolean {
    return isAxiosError<{ object?: string; category?: string }>(error) && error.response?.status === 503 && error.response.data?.object === 'top' && error.response.data?.category === 'refreshing';
}

export function unknownErrorNotification(error: unknown): void {
    notifyError({ titleKey: 'msg.unknownError', message: String(error) });
}

export function httpErrorNotification(error: unknown): void {
    if (isTournamentBusyError(error)) {
        notifyError({ titleKey: 'msg.actionFail', messageKey: 'tournament.busy' });
        return;
    }
    if (isRankingRefreshError(error)) {
        notifyError({ titleKey: 'msg.actionFail', messageKey: 'ranking.refreshBusy' });
        return;
    }
    const status = isAxiosError(error) ? error.response?.status : undefined;
    if (status !== undefined && status in notificationMessageKey) {
        notifyError({ titleKey: 'msg.actionFail', messageKey: notificationMessageKey[status] });
    } else {
        unknownErrorNotification(error);
    }
}

export function successNotification(response: AxiosResponse): void {
    if (response.status === 200) {
        notifySuccess({ titleKey: 'msg.actionSuccess' });
    } else {
        unknownErrorNotification(response);
    }
}
