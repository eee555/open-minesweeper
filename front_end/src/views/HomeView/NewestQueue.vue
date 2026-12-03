<template>
    <ElTabPane v-loading="loadingStatus == QueueRefreshStatus.Refreshing" class="bottom_tabs" lazy name="newest">
        <template #label>
            {{ t('home.latestScore') }}&nbsp;
            <span v-if="loadingStatus == QueueRefreshStatus.CoolingDown" class="text-success">
                <BaseIconTick />
            </span>
            <BaseTextButton
                v-else-if="isActive" underline="never"
                :disabled="loadingStatus != QueueRefreshStatus.Available" :aria-label="t('action.getVideoModel')"
                style="vertical-align: baseline;" @keydown.stop @click="refresh"
            >
                <BaseIconRefresh />
            </BaseTextButton>
        </template>
        <VideoList v-model:sort-order="sortOrder" :videos="queue" :columns="columns" sortable paginator />
    </ElTabPane>
</template>

<script setup lang='ts'>
import { ElTabPane, vLoading } from 'element-plus';
import { onMounted, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { QueueRefreshStatus } from './utils';

import BaseTextButton from '@/components/common/BaseTextButton.vue';
import { BaseIconRefresh, BaseIconTick } from '@/components/common/icon';
import VideoList from '@/components/VideoList/App.vue';
import { videoColumnStore } from '@/components/VideoList/columnStore';
import { LatestVideoList } from '@/services/videoService';
import type { VideoAbstract } from '@/utils/videoabstract';

defineProps({
    isActive: { type: Boolean },
});

const { t } = useI18n();

const queue = ref<VideoAbstract[]>([]);
const sortOrder = ref(0);
const { columns } = videoColumnStore('mixed-players');

const loadingStatus = ref(QueueRefreshStatus.Refreshing);
const latestVideos = new LatestVideoList();
let refreshing = false;

onMounted(refresh);

async function refresh() {
    if (refreshing) return;
    refreshing = true;
    let cooldownElapsed = false;
    let succeeded = false;
    loadingStatus.value = QueueRefreshStatus.Refreshing;
    setTimeout(() => {
        cooldownElapsed = true;
        if (!refreshing) loadingStatus.value = QueueRefreshStatus.Available;
    }, 5000);
    try {
        queue.value = await latestVideos.refresh();
        succeeded = true;
    } finally {
        refreshing = false;
        loadingStatus.value = succeeded && !cooldownElapsed ? QueueRefreshStatus.CoolingDown : QueueRefreshStatus.Available;
    }
}
</script>
