<template>
    <div class="layout-row" style="margin-bottom: 5px;">
        <span class="text-regular">
            <VideoStateIcon v-if="state" :state="state" />
            &nbsp;
            <SoftwareIcon v-if="software" :software="software" />
            &nbsp;
            {{ levelLabel }}
            &nbsp;
            {{ resolvedVideo.mode ? t(`mode.code${resolvedVideo.mode}`) : '—' }}
        </span>
    </div>
    <div v-if="descriptionItems.length > 0" class="description-layout" style="width: 32em; max-width: 100%;">
        <dl class="descriptions descriptions-bordered descriptions-small video-abstract-description-grid">
            <div v-for="entry in descriptionItems" :key="entry.id" class="description-item" :class="`description-width-${entry.width}`">
                <dt>{{ videoColumnLabel(entry.column) }}</dt>
                <dd>
                    <template v-if="isFixedColumn(entry.column)">
                        <VideoListCell v-if="fixedAvailable(entry.column.type)" :video="statistics" :choice="entry.column.type" />
                        <span v-else>—</span>
                    </template>
                    <ExpressionValue v-else :result="expressionResults.get(entry.id) ?? invalidValue" />
                </dd>
            </div>
        </dl>
    </div>
    <Teleport v-if="board !== undefined" :to="boardTarget ?? 'body'" :disabled="boardTarget == null">
        <div class="video-board-preview" :class="{ 'video-board-preview--inline': boardTarget == null }" :style="{ aspectRatio: `${board[0].length} / ${board.length}`, width: boardCellSize === undefined ? '100%' : `${board[0].length * boardCellSize}px` }" role="img" :aria-label="t('local.board')" data-cy="video-board-preview">
            <MinesweeperBoard class="video-board-preview__board" :board="board" :size="boardCellSize ?? 'auto'" />
        </div>
    </Teleport>
    <span v-if="loading" class="text-secondary">{{ t('local.loading') }}</span>
    <span v-else-if="failed" class="text-secondary">{{ t('local.unavailable') }}</span>
</template>

<script setup lang="ts">
import '@/styles/descriptions.css';
import '@/styles/layout.css';
import type { PropType } from 'vue';
import { computed, defineAsyncComponent, ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import SoftwareIcon from './SoftwareIcon.vue';
import VideoStateIcon from './VideoStateIcon.vue';

import { evaluateVideoColumn, isFixedColumn, prepareVideoColumn, videoColumnLabel } from '@/components/VideoList/columns';
import type { FixedColumnType, VideoColumnResult } from '@/components/VideoList/columns';
import { videoDescriptionStore } from '@/components/VideoList/columnStore';
import ExpressionValue from '@/components/VideoList/ExpressionValue.vue';
import VideoListCell from '@/components/VideoList/VideoListCell.vue';
import { fetchVideoInfo, videoDisplayFields } from '@/services/videoInfoService';
import type { VideoDisplayFields } from '@/services/videoInfoService';
import { CustomLevel } from '@/utils/customlevel';
import { isStandardLevel, MS_Softwares, MS_State } from '@/utils/ms_const';
import { VideoAbstract } from '@/utils/videoabstract';
import type { VideoAbstractData } from '@/utils/videoabstract';
import { decodeVideoBoard } from '@/utils/videoBoard';
import { createVideoExpressionContext } from '@/utils/videoExpression';

const props = defineProps({
    id: { type: Number as PropType<number | null>, default: undefined },
    boardTarget: { type: Object as PropType<HTMLElement | null>, default: undefined },
    boardCellSize: { type: Number, default: undefined },
    video: {
        type: Object as PropType<VideoAbstract | Partial<VideoAbstractData> | null>,
        default: undefined,
    },
});

const loadedFields = shallowRef<VideoDisplayFields>();
const MinesweeperBoard = defineAsyncComponent(async () => {
    const [, boardModule] = await Promise.all([import('@putianyi888/vue3-minesweeper-board/style.css'), import('@putianyi888/vue3-minesweeper-board')]);
    return boardModule.MinesweeperBoard;
});
const loading = ref(false);
const failed = ref(false);
const resolvedVideo = computed(() => {
    if (props.video instanceof VideoAbstract) {
        if (loadedFields.value === undefined) return props.video;
        return new VideoAbstract({
            ...loadedFields.value,
            bv: loadedFields.value.bv ?? NaN,
            upload_time: props.video.upload_time,
            state: props.video.state,
            player_id: props.video.player_id,
            ongoing_tournament: props.video.ongoing_tournament,
        });
    }
    return { ...loadedFields.value, ...props.video, bv: props.video?.bv ?? loadedFields.value?.bv ?? NaN };
});

watch(() => [props.id ?? props.video?.id, props.video] as const, ([id, video], _, onCleanup) => {
    let active = true;
    onCleanup(() => {
        active = false;
    });
    loadedFields.value = undefined;
    loading.value = false;
    failed.value = false;
    if (id == null || id <= 0 || (video instanceof VideoAbstract && video.board !== undefined)) return;
    loading.value = true;
    void fetchVideoInfo(id).then((row) => {
        if (active) loadedFields.value = videoDisplayFields(row);
    }).catch(() => {
        if (active) failed.value = true;
    }).finally(() => {
        if (active) loading.value = false;
    });
}, { immediate: true });

const state = computed(() => Object.values(MS_State).find((value) => value === resolvedVideo.value.state));
const software = computed(() => MS_Softwares.find((value) => value === resolvedVideo.value.software));
const statistics = computed(() => (resolvedVideo.value instanceof VideoAbstract
    ? resolvedVideo.value
    : new VideoAbstract({
        ...resolvedVideo.value,
        level: resolvedVideo.value.level ?? '',
        mode: resolvedVideo.value.mode ?? '00',
        software: resolvedVideo.value.software ?? '',
        timems: resolvedVideo.value.timems ?? NaN,
        bv: resolvedVideo.value.bv,
    })));
const board = computed(() => {
    const video = statistics.value;
    return video.board == null ? undefined : decodeVideoBoard(video.level, video.board);
});

const { columns: descriptionColumns } = videoDescriptionStore;
const descriptionItems = computed(() => descriptionColumns.value.map((column) => ({ ...prepareVideoColumn(column), width: column.width })));
const expressionResults = computed(() => {
    const source = resolvedVideo.value;
    const context = createVideoExpressionContext(statistics.value, source instanceof VideoAbstract ? undefined : source);
    return new Map(descriptionItems.value.filter((entry) => !isFixedColumn(entry.column)).map((entry) => [entry.id, evaluateVideoColumn(entry, context, true)]));
});
const invalidValue: VideoColumnResult = { text: 'NaN', sortValue: NaN, error: '' };
function fixedAvailable(type: FixedColumnType): boolean {
    const source = resolvedVideo.value;
    const value = type === 'player' ? source.player_id ?? ('player' in source ? source.player : undefined) : source[type];
    return value !== null && value !== undefined && value !== '';
}

const levelLabel = computed(() => {
    const { level } = statistics.value;
    if (state.value === MS_State.Local && !isStandardLevel(level)) return '—';
    if (level instanceof CustomLevel) {
        return t('level.c', {
            column: level.column,
            mine: level.mine,
            row: level.row,
        });
    }
    return isStandardLevel(level) ? t(`level.${level}`) : '—';
});

const i18nMessages = {
    'zh-cn': { local: {
        board: '雷图预览',
        loading: '正在获取录像信息…',
        unavailable: '录像信息暂不可用',
    } },
    en: { local: {
        board: 'Board preview',
        loading: 'Loading video information…',
        unavailable: 'Video information is unavailable',
    } },
    es: { local: {
        board: 'Vista previa del tablero',
        loading: 'Cargando información del video…',
        unavailable: 'La información del video no está disponible',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.video-board-preview {
    width: 100%;
}
.video-board-preview--inline {
    margin-top: 5px;
}
.video-board-preview__board {
    pointer-events: none;
}
.video-abstract-description-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
}
.description-width-2 {
    grid-column: span 2;
}
.description-width-3 {
    grid-column: span 3;
}
.description-item dd {
    white-space: pre-wrap;
}
@container descriptions (width < 20rem) {
    .video-abstract-description-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .description-width-3 {
        grid-column: span 2;
    }
}
@container descriptions (width < 12rem) {
    .video-abstract-description-grid {
        grid-template-columns: minmax(0, 1fr);
    }
    .description-width-2,
    .description-width-3 {
        grid-column: span 1;
    }
}
</style>
