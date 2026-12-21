import { useEventListener, useMutationObserver, useResizeObserver } from '@vueuse/core';
import { computed, onScopeDispose, watch } from 'vue';
import type { ComputedRef, Ref } from 'vue';
import { useTippy } from 'vue-tippy';
import type { TippyComponent, TippyOptions } from 'vue-tippy';

import { videoPreviewLayout } from './videoPreviewLayout';
import type { VideoPreviewPlacement } from './videoPreviewLayout';

import { local } from '@/store/local';

type PreviewInstance = NonNullable<TippyComponent['tippy']>;

interface VideoPreviewLayoutController {
    cellSize: ComputedRef<number>;
    popperOptions: TippyOptions['popperOptions'];
    scheduleLayout: () => void;
    hideBoard: () => void;
}

export function useVideoPreviewLayout(tooltip: Readonly<Ref<TippyComponent | null>>, data: Readonly<Ref<HTMLElement | null>>, board: Readonly<Ref<HTMLElement | null>>): VideoPreviewLayoutController {
    const cellSize = computed(() => {
        const value = local.value.videoPreviewCellSize;
        return Number.isFinite(value) ? Math.max(1, Math.min(32, Math.round(value))) : 8;
    });
    let frame = 0;
    let previous: VideoPreviewPlacement | undefined;
    const boardTooltip = useTippy(() => tooltip.value?.tippy?.reference, {
        content: () => board.value ?? '',
        trigger: 'manual',
        arrow: false,
        theme: 'video-preview',
        duration: 0,
        maxWidth: 'none',
        aria: { content: null, expanded: false },
        hideOnClick: false,
        appendTo: () => tooltip.value?.tippy?.popper ?? document.body,
        popperOptions: {
            // The fixed parent is transformed. Use its coordinates rather than viewport coordinates.
            strategy: 'absolute',
            modifiers: [
                { name: 'flip', enabled: false },
                { name: 'preventOverflow', options: { padding: 8, tether: false } },
            ],
        },
    }, { mount: false, appName: 'VideoPreviewBoard' });

    function scheduleLayout() {
        if (frame || tooltip.value?.tippy?.state.isVisible !== true) return;
        frame = requestAnimationFrame(() => {
            frame = 0;
            updateLayout();
        });
    }

    const popperOptions: TippyOptions['popperOptions'] = {
        strategy: 'fixed',
        modifiers: [
            { name: 'flip', enabled: false },
            { name: 'preventOverflow', options: { padding: 8, tether: false } },
            { name: 'videoPreviewLayout', enabled: true, phase: 'afterWrite', fn: scheduleLayout },
        ],
    };

    function place(instance: PreviewInstance, placement: 'top' | 'bottom', offset: number) {
        const previousOffset = instance.props.offset;
        if (instance.props.placement !== placement || !Array.isArray(previousOffset) || previousOffset[1] !== offset) {
            instance.setProps({ placement, offset: [0, offset] });
        }
    }

    function updateLayout() {
        const instance = tooltip.value?.tippy;
        if (instance?.state.isVisible !== true || !data.value || !board.value) return;
        const reference = instance.reference.getBoundingClientRect();
        const viewport = window.visualViewport;
        const top = viewport?.offsetTop ?? 0;
        const bottom = top + (viewport?.height ?? document.documentElement.clientHeight);
        const maxWidth = `${Math.max(1, (viewport?.width ?? document.documentElement.clientWidth) - 16)}px`;
        data.value.style.maxWidth = maxWidth;
        board.value.style.maxWidth = maxWidth;
        const dataHeight = data.value.scrollHeight + 2;
        const hasBoard = board.value.childElementCount > 0;
        const boardHeight = hasBoard ? board.value.scrollHeight + 2 : 0;
        const layout = videoPreviewLayout(reference.top - top - 8, bottom - reference.bottom - 8, dataHeight, boardHeight, previous);
        previous = layout.mode;
        data.value.style.maxHeight = `${layout.dataMaxHeight}px`;
        board.value.style.maxHeight = `${layout.boardMaxHeight}px`;
        place(instance, layout.dataPlacement, layout.dataOffset);
        if (hasBoard) {
            if (!boardTooltip.tippy.value) boardTooltip.mount();
            const secondary = boardTooltip.tippy.value;
            if (secondary) {
                place(secondary, layout.boardPlacement, layout.boardOffset);
                boardTooltip.show();
                void secondary.popperInstance?.update();
            }
        } else boardTooltip.hide();
    }

    function hideBoard() {
        cancelAnimationFrame(frame);
        frame = 0;
        previous = undefined;
        boardTooltip.destroy();
    }

    useResizeObserver([data, board], scheduleLayout);
    // A board arriving inside the hidden source container does not trigger a resize.
    useMutationObserver(board, scheduleLayout, { childList: true });
    const viewport = computed(() => (data.value ? window.visualViewport : null));
    useEventListener(viewport, ['resize', 'scroll'], scheduleLayout);
    watch(cellSize, scheduleLayout, { flush: 'post' });
    onScopeDispose(hideBoard);
    return { cellSize, popperOptions, scheduleLayout, hideBoard };
}
