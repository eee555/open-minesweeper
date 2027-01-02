<template>
    <Tippy v-if="id != null && id > 0" ref="tooltip" tag="a" :href="`#/video/${id}`" class="link video-preview-link" :duration="0" :arrow="false" theme="video-preview" :append-to="appendToBody" :popper-options="popperOptions" sticky :on-show="showSummary" :on-mount="scheduleLayout" :on-hide="hideSummary" :on-destroy="hideSummary" @click="handleClick" @auxclick.stop>
        <SoftwareIcon v-if="showSoftware && resolvedSoftware" :software="resolvedSoftware" class="video-preview-software" />
        <slot />
        <div v-if="summaryVisible" hidden>
            <div ref="boardContent" class="card card-small video-preview-board" />
        </div>
        <template #content>
            <div v-if="summaryVisible" ref="summaryContent" class="card card-small video-preview-data">
                <VideoAbstractDisplay :id="id" :video="suppliedVideo" :board-target="boardContent" :board-cell-size="cellSize" />
            </div>
        </template>
    </Tippy>
    <span v-else class="video-preview-placeholder">--</span>
</template>

<script setup lang="ts">
import '@/styles/link.css';
import '@/styles/cards.css';
import type { PropType } from 'vue';
import { computed, ref, shallowRef, useTemplateRef, watch } from 'vue';
import { Tippy } from 'vue-tippy';
import type { TippyComponent } from 'vue-tippy';

import { useVideoPreviewLayout } from './useVideoPreviewLayout';
import { activateVideoPreview, releaseVideoPreview } from './videoPreviewVisibility';

import SoftwareIcon from '@/components/widgets/SoftwareIcon.vue';
import VideoAbstractDisplay from '@/components/widgets/VideoAbstractDisplay.vue';
import { fetchVideoInfo } from '@/services/videoInfoService';
import { preview } from '@/utils/common/PlayerDialog';
import type { MS_Software } from '@/utils/ms_const';
import type { VideoAbstract } from '@/utils/videoabstract';

const props = defineProps({
    id: { type: Number as PropType<number | null>, default: 0 },
    software: { type: String as PropType<MS_Software>, default: undefined },
    video: { type: Object as PropType<VideoAbstract>, default: undefined },
    showSoftware: { type: Boolean, default: true },
    showTooltip: { type: Boolean, default: true },
});

const loadedSoftware = shallowRef<MS_Software>();
const appendToBody = () => document.body;
const tooltip = useTemplateRef<TippyComponent>('tooltip');
const summaryVisible = ref(false);
const summaryContent = useTemplateRef<HTMLElement>('summaryContent');
const boardContent = useTemplateRef<HTMLElement>('boardContent');
const { cellSize, popperOptions, scheduleLayout, hideBoard } = useVideoPreviewLayout(tooltip, summaryContent, boardContent);
const suppliedVideo = computed(() => (props.video?.id === props.id ? props.video : undefined));
const suppliedSoftware = computed(() => props.software ?? suppliedVideo.value?.software);
const resolvedSoftware = computed(() => suppliedSoftware.value ?? loadedSoftware.value);

watch(() => [props.id, suppliedSoftware.value, props.showSoftware] as const, ([id, software, showSoftware], _, onCleanup) => {
    let active = true;
    onCleanup(() => {
        active = false;
    });
    tooltip.value?.hide();
    loadedSoftware.value = undefined;
    hideSummary();
    if (id == null || id <= 0 || software !== undefined || !showSoftware) return;
    void fetchVideoInfo(id).then((row) => {
        if (active) loadedSoftware.value = row.software;
    }).catch(() => {
        // The link remains usable; the summary or player reports a failed retry when requested.
    });
}, { immediate: true });

function showSummary(instance: NonNullable<TippyComponent['tippy']>) {
    if (!props.showTooltip) return false;
    activateVideoPreview(instance);
    summaryVisible.value = true;
}

function hideSummary(instance = tooltip.value?.tippy) {
    releaseVideoPreview(instance);
    hideBoard();
    summaryVisible.value = false;
}

defineSlots<{
    default: () => unknown;
}>();

function handleClick(event: MouseEvent) {
    event.stopPropagation();
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    preview(props.id);
}
</script>

<style scoped>
/* .link 默认是 inline-flex + vertical-align: middle，放进文字流会偏离基线；
   这里恢复为普通行内盒子，软件图标单独做视觉居中，不参与基线计算。 */
.video-preview-link {
    color: inherit;
    cursor: pointer;
    display: inline;
    font: inherit;
    overflow-wrap: anywhere;
    vertical-align: baseline;
}

.video-preview-software {
    margin-inline-end: 0.25em;
    vertical-align: middle;
}

.video-preview-placeholder {
    vertical-align: baseline;
}

.video-preview-data,
.video-preview-board {
    max-width: calc(100vw - 16px);
}

.video-preview-board {
    width: max-content;
}

:global(.tippy-box[data-theme~="video-preview"]) {
    background: transparent;
}

:global(.tippy-box[data-theme~="video-preview"] > .tippy-content) {
    padding: 0;
}
</style>
