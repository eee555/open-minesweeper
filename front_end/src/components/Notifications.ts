import { notifyError, notifySuccess } from '@/services/notification';

export { httpErrorNotification, isRankingRefreshError, successNotification, unknownErrorNotification } from '@/services/notification';

export function baseErrorNotification(title: string, message: string): void {
    notifyError({ title: title, message: message });
}

export function actionSuccessNotification(): void {
    notifySuccess({ titleKey: 'msg.actionSuccess' });
}

export function generalErrorNotification(object: string, category: string): void {
    notifyError({ titleKey: `errorMsg.${object}.title`, messageKey: `errorMsg.${object}.${category}` });
}
