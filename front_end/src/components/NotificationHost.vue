<template>
    <div class="notification-host" hidden />
</template>

<script setup lang="ts">
import { ElMessage, ElNotification } from 'element-plus';
import { onMounted, onUnmounted } from 'vue';
import { useI18n } from 'vue-i18n';

import { setNotificationHandler } from '@/services/notification';
import type { NotificationPayload } from '@/services/notification';
import { local } from '@/store/local';

const { t } = useI18n();

function show(payload: NotificationPayload): void {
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

onMounted(() => {
    setNotificationHandler(show);
});
onUnmounted(() => {
    setNotificationHandler(undefined);
});
</script>
