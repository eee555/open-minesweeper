<template>
    <VideoPreviewLink v-if="video" :id="video.id" @click.stop>
        {{ video.text }}
    </VideoPreviewLink>
    <span v-else>{{ text }}</span>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import type { PropType } from 'vue';
import { useI18n } from 'vue-i18n';

import VideoPreviewLink from '@/components/VideoPreviewLink.vue';
import { toISODateTimeString } from '@/utils/datetime';
import { validGeneralCell } from '@/utils/generalTournament';
import type { GeneralCell, GeneralCellType } from '@/utils/generalTournament';

const props = defineProps({ value: { type: [String, Boolean, Object] as PropType<GeneralCell>, default: null }, type: { type: String as PropType<GeneralCellType>, required: true } });
const cell = computed(() => (validGeneralCell(props.value, props.type) ? props.value : null));
const video = computed(() => (cell.value !== null && typeof cell.value === 'object' && 'id' in cell.value ? cell.value : undefined));
const text = computed(() => {
    const { value } = cell;
    if (value === null) return '--';
    if (typeof value === 'boolean') return t(value ? 'local.yes' : 'local.no');
    if (typeof value === 'object') return value.text;
    return props.type === 'date' ? toISODateTimeString(new Date(value)) : value;
});
const i18nMessages = {
    'zh-cn': { local: {
        yes: '真',
        no: '假',
    } },
    en: { local: {
        yes: 'True',
        no: 'False',
    } },
    es: { local: {
        yes: 'Verdadero',
        no: 'Falso',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>
