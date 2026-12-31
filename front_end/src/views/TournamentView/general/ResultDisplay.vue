<template>
    <div class="result-display">
        <Results v-if="mode === 'table'" :rows="rows" :columns="columns" :weight="weight" />
        <div v-else class="result-json">
            <BaseCodeBlock :code="source" lang="json" />
        </div>
    </div>
</template>

<script setup lang="ts">
import type { PropType } from 'vue';

import Results from './Results.vue';

import BaseCodeBlock from '@/components/common/BaseCodeBlock.vue';
import type { GeneralParticipant } from '@/utils/generalParticipant';
import type { GeneralColumn } from '@/utils/generalTournament';

defineProps({
    mode: { type: String as PropType<'table' | 'json'>, required: true },
    rows: { type: Array as PropType<GeneralParticipant[]>, required: true },
    columns: { type: Array as PropType<GeneralColumn[]>, required: true },
    source: { type: String, required: true },
    weight: { type: Number, default: undefined },
});
</script>

<style scoped>
.result-display {
    min-width: 0;
}
.result-json {
    background-color: var(--ui-bg-color);
    color: var(--ui-text-color-regular);
    border: 1px solid var(--ui-border-color);
}
.result-json :deep(pre), .result-json :deep(code.hljs) {
    background-color: var(--ui-bg-color);
    color: var(--ui-text-color-regular);
}
.result-json :deep(.v-code-block--code-copy-button) {
    color: var(--ui-text-color-secondary);
    fill: currentColor;
}
</style>
