<template>
    <ElDialog
        model-value :title="t('local.title')" width="min(28rem, 90vw)" append-to-body
        :show-close="false" :close-on-click-modal="false" :close-on-press-escape="false"
        class="cache-migration-dialog" aria-busy="true"
    >
        <p class="text text-regular" role="status">
            {{ t('local.message') }}
        </p>
        <progress class="cache-migration-progress" :value="progress.completed" :max="progress.total" :aria-label="t('local.title')" />
        <output aria-live="polite">{{ progress.completed }} / {{ progress.total }}</output>
    </ElDialog>
</template>

<script setup lang="ts">
import { ElDialog } from 'element-plus';
import type { PropType } from 'vue';
import { useI18n } from 'vue-i18n';

import type { CacheMigrationProgress } from '@/services/database';

defineProps({ progress: { type: Object as PropType<CacheMigrationProgress>, required: true } });

const i18nMessages = {
    'zh-cn': { local: {
        title: '正在更新本地缓存',
        message: '更新完成后会自动继续。',
    } },
    en: { local: {
        title: 'Updating local cache',
        message: 'The page will continue when the update finishes.',
    } },
    es: { local: {
        title: 'Actualizando la caché local',
        message: 'La página continuará cuando finalice la actualización.',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.cache-migration-progress {
    display: block;
    width: 100%;
    margin: 12px 0 4px;
    accent-color: var(--ui-color-primary);
}
</style>
