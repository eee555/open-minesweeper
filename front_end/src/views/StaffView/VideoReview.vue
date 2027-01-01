<template>
    <section>
        <div class="review-toolbar">
            <BaseButton :aria-pressed="state === MS_State.Plain" :disabled="busy" data-cy="review-pending" @click="selectState(MS_State.Plain)">
                {{ t('local.pending') }}
            </BaseButton>
            <BaseButton :aria-pressed="state === MS_State.Frozen" :disabled="busy" data-cy="review-frozen" @click="selectState(MS_State.Frozen)">
                {{ t('local.frozen') }}
            </BaseButton>
            <BaseButton :loading="loading" :disabled="busy" data-cy="review-refresh" @click="load">
                {{ t('action.refresh') }}
            </BaseButton>
        </div>
        <p v-if="!isStaff" class="text-danger" role="alert">
            {{ t('local.forbidden') }}
        </p>
        <template v-else>
            <p v-if="failed" class="text-danger" role="alert">
                {{ t('local.loadFailed') }}
            </p>
            <VideoList :videos="videos" :columns="columns" :loading="loading" :extra-column-count="2" display-only>
                <template #extraHeaders>
                    <th scope="col">
                        {{ t('local.freezeReason') }}
                    </th>
                    <th scope="col" class="table-col-center">
                        {{ t('prop.action') }}
                    </th>
                </template>
                <template #extraCells="{ video }">
                    <td class="review-freeze-reason" @click.stop @keydown.stop>
                        {{ freezeReasons[video.id] || '—' }}
                    </td>
                    <td class="table-col-center" data-cy="review-actions" :data-video-id="video.id" @click.stop @keydown.stop>
                        <div class="review-actions">
                            <BaseButton text :disabled="busy || loading" data-cy="review-approve" @click="run('approve', video.id)">
                                {{ t('local.approve') }}
                            </BaseButton>
                            <BaseButton text :disabled="busy || loading" data-cy="review-freeze" @click="openFreeze(video)">
                                {{ video.state === MS_State.Frozen ? t('local.editReason') : t('local.freeze') }}
                            </BaseButton>
                        </div>
                    </td>
                </template>
            </VideoList>
            <BasePagination v-model:current-start="start" v-model:page-size="pageSize" :total="total" :disabled="busy || loading" data-cy="review-pagination" />
        </template>
        <ElDialog
            v-if="selected" v-model="dialogVisible" :title="`${selected.state === MS_State.Frozen ? t('local.editReason') : t('local.freeze')} #${selected.id}`"
            append-to-body width="min(480px, 90vw)" :close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy"
        >
            <form class="review-freeze-form" @submit.prevent="run('freeze', selected.id)">
                <label for="review-freeze-reason">{{ t('local.freezeReason') }}</label>
                <textarea id="review-freeze-reason" v-model="freezeReason" rows="5" :disabled="busy" data-cy="review-freeze-reason" />
                <BaseButton native-type="submit" type="danger" :loading="busy" :disabled="busy || !freezeReason.trim()" data-cy="review-save-freeze">
                    {{ t('button.save') }}
                </BaseButton>
            </form>
        </ElDialog>
    </section>
</template>

<script setup lang="ts">
import { ElDialog } from 'element-plus';
import { computed, onScopeDispose, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute, useRouter } from 'vue-router';

import BaseButton from '@/components/common/BaseButton.vue';
import BasePagination from '@/components/common/BasePagination.vue';
import { actionSuccessNotification, httpErrorNotification } from '@/components/Notifications';
import VideoList from '@/components/VideoList/App.vue';
import { videoColumnStore } from '@/components/VideoList/columnStore';
import { fetchVideoReviewPage, reviewVideo } from '@/services/videoReviewService';
import type { VideoReviewState } from '@/services/videoReviewService';
import { store } from '@/store';
import { MS_State } from '@/utils/ms_const';
import type { VideoAbstract } from '@/utils/videoabstract';

const route = useRoute();
const router = useRouter();
const state = computed<VideoReviewState>(() => (route.query.state === MS_State.Frozen ? MS_State.Frozen : MS_State.Plain));
const isStaff = computed(() => store.user.is_staff);
const { columns } = videoColumnStore('mixed-players');
const videos = ref<VideoAbstract[]>([]);
const freezeReasons = ref<Record<number, string>>({});
const total = ref(0);
const start = ref(1);
const pageSize = ref(25);
const loading = ref(false);
const failed = ref(false);
const busy = ref(false);
const selected = ref<VideoAbstract | null>(null);
const freezeReason = ref('');
const dialogVisible = computed({
    get: () => selected.value !== null,
    set: (value: boolean) => {
        if (!value && !busy.value) selected.value = null;
    },
});
let requestId = 0;

async function load(): Promise<void> {
    const request = ++requestId;
    if (!isStaff.value) {
        videos.value = []; total.value = 0; loading.value = false;
        freezeReasons.value = {};
        selected.value = null;
        return;
    }
    loading.value = true;
    failed.value = false;
    videos.value = [];
    freezeReasons.value = {};
    try {
        const page = await fetchVideoReviewPage(state.value, start.value, pageSize.value);
        if (request !== requestId) return;
        videos.value = page.videos;
        freezeReasons.value = page.freezeReasons;
        total.value = page.total;
        if (page.total > 0 && start.value > page.total) start.value = Math.floor((page.total - 1) / pageSize.value) * pageSize.value + 1;
    } catch (error) {
        if (request !== requestId) return;
        videos.value = [];
        failed.value = true;
        httpErrorNotification(error);
    } finally {
        if (request === requestId) loading.value = false;
    }
}

function selectState(value: VideoReviewState): void {
    void router.replace({ query: { ...route.query, state: value } });
}

function openFreeze(video: VideoAbstract): void {
    selected.value = video;
    freezeReason.value = freezeReasons.value[video.id] ?? '';
}

async function run(action: 'approve' | 'freeze', id: number): Promise<void> {
    if (busy.value || !isStaff.value || (action === 'freeze' && !freezeReason.value.trim())) return;
    busy.value = true;
    try {
        await reviewVideo(action, id, freezeReason.value.trim());
        selected.value = null;
        actionSuccessNotification();
        await load();
    } catch (error) {
        httpErrorNotification(error);
    } finally {
        busy.value = false;
    }
}

watch(state, () => {
    start.value = 1; selected.value = null;
});
watch([state, start, pageSize, isStaff], load, { immediate: true });
onScopeDispose(() => {
    requestId += 1;
});

const i18nMessages = {
    'zh-cn': { local: {
        pending: '待审核',
        frozen: '已冻结',
        approve: '审核通过',
        freeze: '冻结录像',
        editReason: '修改冻结原因',
        freezeReason: '冻结原因',
        forbidden: '仅管理员可审核录像。',
        loadFailed: '录像列表加载失败，请刷新重试。',
    } },
    en: { local: {
        pending: 'Pending',
        frozen: 'Frozen',
        approve: 'Approve',
        freeze: 'Freeze video',
        editReason: 'Edit freeze reason',
        freezeReason: 'Freeze reason',
        forbidden: 'Only staff can review videos.',
        loadFailed: 'Unable to load videos. Please refresh to retry.',
    } },
    es: { local: {
        pending: 'Pendientes',
        frozen: 'Congelados',
        approve: 'Aprobar',
        freeze: 'Congelar video',
        editReason: 'Editar motivo de congelación',
        freezeReason: 'Motivo de congelación',
        forbidden: 'Solo los administradores pueden revisar videos.',
        loadFailed: 'No se pudieron cargar los videos. Actualiza para reintentar.',
    } },
};

const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.review-toolbar {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    margin-bottom: 6px;
}

.review-freeze-form {
    display: grid;
    gap: 6px;
}

.review-actions {
    display: inline-flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 4px;
}

.review-freeze-reason {
    min-width: 12em;
    max-width: 32em;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    vertical-align: top;
}

.review-freeze-form textarea {
    width: 100%;
    box-sizing: border-box;
    color: var(--el-text-color-primary);
    background: var(--el-fill-color-blank);
    border: 1px solid var(--el-border-color);
    resize: vertical;
}

.review-freeze-form button {
    justify-self: start;
}
</style>
