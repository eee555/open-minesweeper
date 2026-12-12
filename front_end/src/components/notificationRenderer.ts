import { ElMessage, ElNotification } from 'element-plus';

import i18n from '@/i18n';
import type { NotificationPayload } from '@/services/notification';
import { local } from '@/store/local';

const { t } = i18n.global;

export function renderNotification(payload: NotificationPayload): void {
    const title = payload.titleKey === undefined || payload.titleKey === '' ? payload.title : t(payload.titleKey);
    const message = payload.messageKey === undefined || payload.messageKey === '' ? payload.message : t(payload.messageKey);
    if (payload.kind === 'message') {
        const content = message ?? title ?? '';
        const options = payload.offset === undefined ? { message: content } : { message: content, offset: payload.offset };
        if (payload.type === 'error') ElMessage.error(options);
        else if (payload.type === 'success') ElMessage.success(options);
        else if (payload.type === 'warning') ElMessage.warning(options);
        else ElMessage.info(options);
        return;
    }
    ElNotification({
        title: title,
        message: message,
        type: payload.type,
        duration: payload.duration ?? local.value.notification_duration,
    });
}
