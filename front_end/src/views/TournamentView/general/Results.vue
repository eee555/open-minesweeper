<template>
    <BaseTable :empty="visibleRows.length === 0" :empty-text="t('ranking.empty')" :column-count="columns.length + 3 + (weight === undefined ? 0 : 1)">
        <template #head>
            <tr>
                <th scope="col">
                    <BaseTextButton @click="sort('rank')">
                        {{ t('local.rank') }}<i class="pi pi-sort-alt" />
                    </BaseTextButton>
                </th>
                <th scope="col">
                    {{ t('prop.realName') }}
                </th>
                <th scope="col">
                    {{ t('local.rawScore') }}
                </th>
                <th v-for="column in columns" :key="column.key" scope="col">
                    <BaseTextButton v-if="column.type === 'date' || column.type === 'number'" :aria-label="`${t('local.sort')} ${column.label}`" @click="sort(column.key)">
                        {{ column.label }}<i class="pi pi-sort-alt" />
                    </BaseTextButton>
                    <span v-else>{{ column.label }}</span>
                    <select v-if="column.type === 'boolean'" :value="filters.get(column.key) ?? ''" class="base-select base-select--small" :aria-label="`${t('filter')} ${column.label}`" @change="setFilter(column.key, $event)">
                        <option value="">
                            {{ t('local.all') }}
                        </option><option value="true">
                            {{ t('local.yes') }}
                        </option><option value="false">
                            {{ t('local.no') }}
                        </option>
                    </select>
                </th>
                <th v-if="weight !== undefined" scope="col">
                    {{ t('local.points') }}
                </th>
            </tr>
        </template>
        <tr v-for="row in visibleRows" :key="row.id" :tabindex="selectable ? 0 : undefined" @click="selectable && emit('select', row)" @keydown.enter="selectable && emit('select', row)" @keydown.space.prevent="selectable && emit('select', row)">
            <td>{{ row.rank ?? '--' }}</td>
            <td @click.stop @keydown.stop>
                <PlayerName v-if="row.user_id" :user-id="row.user_id" /><span v-else>{{ row.display_name }}</span>
            </td>
            <td>{{ row.rank_score }}</td>
            <td v-for="column in columns" :key="column.key" @keydown.stop>
                <VideoPreviewLink v-if="videoCell(row, column)" :id="videoCell(row, column)!.id" @click.stop>
                    {{ videoCell(row, column)!.text }}
                </VideoPreviewLink>
                <span v-else>{{ text(row, column) }}</span>
            </td>
            <td v-if="weight !== undefined">
                {{ generalPoints(weight, row.rank_score, totalRaw) }}
            </td>
        </tr>
    </BaseTable>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import type { PropType } from 'vue';
import { useI18n } from 'vue-i18n';

import BaseTable from '@/components/common/BaseTable.vue';
import BaseTextButton from '@/components/common/BaseTextButton.vue';
import PlayerName from '@/components/PlayerName.vue';
import VideoPreviewLink from '@/components/VideoPreviewLink.vue';
import { toISODateTimeString } from '@/utils/datetime';
import type { GeneralParticipant } from '@/utils/generalParticipant';
import { generalPoints, validGeneralCell } from '@/utils/generalTournament';
import type { GeneralCell, GeneralColumn } from '@/utils/generalTournament';

const props = defineProps({
    rows: { type: Array as PropType<GeneralParticipant[]>, required: true },
    columns: { type: Array as PropType<GeneralColumn[]>, required: true },
    weight: { type: Number, default: undefined },
    selectable: { type: Boolean, default: false },
});
const emit = defineEmits<{ select: [row: GeneralParticipant] }>();
const filters = ref(new Map<string, string>());
function setFilter(key: string, event: Event) {
    filters.value.set(key, (event.target as HTMLSelectElement).value);
}
const sortKey = ref('rank');
const descending = ref(false);
const totalRaw = computed(() => props.rows.reduce((sum, row) => sum + row.rank_score, 0));
function cell(row: GeneralParticipant, column: GeneralColumn): GeneralCell {
    const value = row.row_data[column.key] ?? null;
    return validGeneralCell(value, column.type) ? value : null;
}
function videoCell(row: GeneralParticipant, column: GeneralColumn): { id: number; text: string } | undefined {
    const value = cell(row, column);
    return value !== null && typeof value === 'object' && 'id' in value ? value : undefined;
}
function text(row: GeneralParticipant, column: GeneralColumn): string {
    const value = cell(row, column);
    if (value === null) return '--';
    if (typeof value === 'boolean') return t(value ? 'local.yes' : 'local.no');
    if (typeof value === 'object') return value.text;
    return column.type === 'date' ? toISODateTimeString(new Date(value)) : value;
}
function sort(key: string) {
    descending.value = sortKey.value === key ? !descending.value : false;
    sortKey.value = key;
}
function sortValue(row: GeneralParticipant): number | undefined {
    if (sortKey.value === 'rank') return row.rank;
    const column = props.columns.find((item) => item.key === sortKey.value);
    if (!column) return undefined;
    const value = cell(row, column);
    if (column.type === 'date' && typeof value === 'string') return Date.parse(value);
    if (value !== null && typeof value === 'object' && 'value' in value) return value.value;
    return undefined;
}
const visibleRows = computed(() => props.rows.filter((row) => props.columns.every((column) => {
    const filter = filters.value.get(column.key);
    return column.type !== 'boolean' || filter === undefined || filter === '' || cell(row, column) === (filter === 'true');
})).toSorted((a, b) => {
    const av = sortValue(a);
    const bv = sortValue(b);
    if (av === undefined) return bv === undefined ? a.id - b.id : 1;
    if (bv === undefined) return -1;
    return (av - bv) * (descending.value ? -1 : 1) || a.id - b.id;
}));
watch(() => props.columns, () => {
    filters.value = new Map(); sortKey.value = 'rank'; descending.value = false;
});
const i18nMessages = {
    'zh-cn': { local: {
        rank: '名次',
        rawScore: '原始分',
        points: '比赛积分',
        sort: '排序',
        all: '全部',
        yes: '真',
        no: '假',
    } },
    en: { local: {
        rank: 'Rank',
        rawScore: 'Raw score',
        points: 'Points',
        sort: 'Sort',
        all: 'All',
        yes: 'True',
        no: 'False',
    } },
    es: { local: {
        rank: 'Puesto',
        rawScore: 'Puntuación original',
        points: 'Puntos',
        sort: 'Ordenar',
        all: 'Todos',
        yes: 'Verdadero',
        no: 'Falso',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>
