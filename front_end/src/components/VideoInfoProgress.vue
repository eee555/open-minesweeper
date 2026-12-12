<template>
    <BaseProgressStrip class="video-info-progress" :active="progress.total > progress.completed" :value="progress.completed" :max="progress.total" :label="t('local.title')" />
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import BaseProgressStrip from './common/BaseProgressStrip.vue';

import { videoInfoDownloads } from '@/services/videoInfoService';

const progress = computed(() => {
    const items = new Map<string, boolean>();
    for (const task of videoInfoDownloads.value) {
        for (const [key, done] of task.items) items.set(key, (items.get(key) ?? true) && done);
    }
    return { total: items.size, completed: [...items.values()].filter(Boolean).length };
});

const i18nMessages = {
    'zh-cn': { local: {
        title: '录像信息下载进度',
    } },
    en: { local: {
        title: 'Video information download progress',
    } },
    es: { local: {
        title: 'Progreso de descarga de los datos de las repeticiones',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.video-info-progress.base-progress-strip {
    bottom: -2px;
    top: auto;
}
</style>
