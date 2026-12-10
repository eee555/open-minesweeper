<template>
    <ElTabPane :label="t('home.latestScore')" lazy name="newest">
        <VideoList v-model:sort-order="sortOrder" :videos="queue" :columns="columns" :loading="loading" :progress-value="progress.completed" :progress-total="progress.total" sortable paginator />
    </ElTabPane>
</template>

<script setup lang='ts'>
import { ElTabPane } from 'element-plus';
import { onMounted, onUnmounted, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import VideoList from '@/components/VideoList/App.vue';
import { videoColumnStore } from '@/components/VideoList/columnStore';
import type { VideoInfoProgress } from '@/services/videoInfoService';
import { LatestVideoList } from '@/services/videoService';
import type { VideoAbstract } from '@/utils/videoabstract';

const props = defineProps({
    isActive: { type: Boolean, default: true },
});

const { t } = useI18n();

const queue = ref<VideoAbstract[]>([]);
const sortOrder = ref(0);
const { columns } = videoColumnStore('mixed-players');

const loading = ref(false);
const progress = ref<VideoInfoProgress>({ completed: 0, total: 0 });
const coolingDown = ref(false);
const loaded = ref(false);
const latestVideos = new LatestVideoList();
let cooldownTimer: ReturnType<typeof setTimeout> | undefined;

async function ensureLoaded() {
    if (props.isActive && !loaded.value) await refresh();
}

onMounted(ensureLoaded);
watch(() => props.isActive, ensureLoaded);
onUnmounted(() => {
    clearTimeout(cooldownTimer);
});

async function refresh() {
    if (loading.value || coolingDown.value) return;
    loaded.value = true;
    const preserveRows = queue.value.length > 0;
    loading.value = true;
    progress.value = { completed: 0, total: 0 };
    coolingDown.value = true;
    clearTimeout(cooldownTimer);
    cooldownTimer = setTimeout(() => {
        coolingDown.value = false;
    }, 5000);
    try {
        queue.value = await latestVideos.refresh({
            onBatch: (videos) => {
                if (!preserveRows) queue.value = videos;
            },
            onProgress: (value) => {
                progress.value = value;
            },
        });
    } catch (error) {
        clearTimeout(cooldownTimer);
        coolingDown.value = false;
        throw error;
    } finally {
        loading.value = false;
    }
}

defineExpose({ refresh, loading, coolingDown });
</script>
