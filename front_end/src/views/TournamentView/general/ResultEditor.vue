<template>
    <BaseTable :empty="false" :column-count="columns.length + 5" data-cy="general-results-editor">
        <template #head>
            <Columns v-model="columns" :disabled="disabled" @rename="renameColumn" @remove="removeColumn" @type-change="changeType" />
        </template>
        <tr v-for="(row, index) in rows" :key="JSON.stringify([row.data.user_id, row.data.display_name])">
            <th scope="row" class="text-secondary">
                {{ index + 1 }}
            </th>
            <td>
                <div class="editable-cell">
                    <span>{{ row.data.rank }}</span><BaseButton text :disabled="disabled || !allowResults" :title="t('local.edit')" :aria-label="`${t('local.editRank')} ${index + 1}`" @click="edit(row, 'rank', t('local.rank'))">
                        <i class="pi pi-pencil" />
                    </BaseButton>
                </div>
            </td>
            <td><PlayerName v-if="row.data.user_id" :user-id="row.data.user_id" /><span v-else>{{ row.data.display_name }}</span></td>
            <td>
                <div class="editable-cell">
                    <span>{{ row.data.rank_score }}</span><BaseButton text :disabled="disabled || !allowResults" :title="t('local.edit')" :aria-label="`${t('local.editRaw')} ${index + 1}`" @click="edit(row, 'rank_score', t('local.rawScore'))">
                        <i class="pi pi-pencil" />
                    </BaseButton>
                </div>
            </td>
            <td v-for="column in columns" :key="column.key">
                <div class="editable-cell">
                    <ResultCell :value="cellValue(row, column)" :type="column.type" /><BaseButton text :disabled="disabled || !allowResults" :title="t('local.edit')" :aria-label="`${t('local.edit')} ${column.label} ${index + 1}`" @click="edit(row, column.type, column.label, column.key)">
                        <i class="pi pi-pencil" />
                    </BaseButton>
                </div>
            </td>
            <td>{{ weight === undefined ? '--' : generalPoints(weight, row.data.rank_score, totalRaw) }}</td>
        </tr>
    </BaseTable>
    <CellDialog v-if="target" :title="target.title" :type="target.type" :value="target.value" @close="target = null" @save="saveCell" />
</template>

<script setup lang="ts">
import { ref, watch } from 'vue';
import type { PropType } from 'vue';
import { useI18n } from 'vue-i18n';

import CellDialog from './CellDialog.vue';
import Columns from './Columns.vue';
import type { GeneralResultDraft } from './editor';
import ResultCell from './ResultCell.vue';

import BaseButton from '@/components/common/BaseButton.vue';
import BaseTable from '@/components/common/BaseTable.vue';
import PlayerName from '@/components/PlayerName.vue';
import { generalPoints, validGeneralCell } from '@/utils/generalTournament';
import type { GeneralCell, GeneralCellType, GeneralColumn } from '@/utils/generalTournament';

const props = defineProps({ disabled: { type: Boolean, default: false }, allowResults: { type: Boolean, required: true }, weight: { type: Number, default: undefined }, totalRaw: { type: Number, required: true } });
const columns = defineModel('columns', { type: Array as PropType<GeneralColumn[]>, required: true });
const rows = defineModel('rows', { type: Array as PropType<GeneralResultDraft[]>, required: true });
const target = ref<{ row: GeneralResultDraft; type: GeneralCellType | 'rank' | 'rank_score'; key?: string; title: string; value: GeneralCell | number } | null>(null);
function cellValue(row: GeneralResultDraft, column: GeneralColumn): GeneralCell {
    const value = row.data.row_data[column.key] ?? null;
    return validGeneralCell(value, column.type) ? value : null;
}
function edit(row: GeneralResultDraft, type: GeneralCellType | 'rank' | 'rank_score', title: string, key?: string) {
    let value: GeneralCell | number;
    if (type === 'rank' || type === 'rank_score') value = row.data[type];
    else {
        if (key === undefined) return;
        value = cellValue(row, { key, label: title, type });
    }
    target.value = { row, type, title, key, value };
}
function saveCell(value: GeneralCell | number) {
    if (!target.value || props.disabled || !props.allowResults) return;
    const { row, type, key } = target.value;
    if (type === 'rank' || type === 'rank_score') {
        if (typeof value !== 'number') return;
        if (row.data[type] !== value) {
            row.data[type] = value;
            row.saved = false;
        }
    } else if (key !== undefined && JSON.stringify(row.data.row_data[key] ?? null) !== JSON.stringify(value)) {
        row.data.row_data = Object.fromEntries([...Object.entries(row.data.row_data).filter(([cellKey]) => cellKey !== key), [key, value]]);
        row.saved = false;
    }
    target.value = null;
}
function renameColumn(oldKey: string, newKey: string) {
    for (const row of rows.value) {
        if (!Object.hasOwn(row.data.row_data, oldKey)) continue;
        const value = row.data.row_data[oldKey];
        row.data.row_data = Object.fromEntries([...Object.entries(row.data.row_data).filter(([key]) => key !== oldKey), [newKey, value]]);
        row.saved = false;
    }
}
function removeColumn(key: string) {
    for (const row of rows.value) {
        if (!Object.hasOwn(row.data.row_data, key)) continue;
        row.data.row_data = Object.fromEntries(Object.entries(row.data.row_data).filter(([cellKey]) => cellKey !== key));
        row.saved = false;
    }
}
function changeType(key: string) {
    for (const row of rows.value) {
        if (Object.hasOwn(row.data.row_data, key)) row.saved = false;
    }
}
watch(() => props.disabled, (disabled) => {
    if (disabled) target.value = null;
});
watch(rows, (value) => {
    if (target.value && !value.includes(target.value.row)) target.value = null;
});
const i18nMessages = {
    'zh-cn': { local: {
        edit: '编辑',
        rank: '名次',
        rawScore: '原始分',
        editRank: '编辑名次',
        editRaw: '编辑原始分',
    } },
    en: { local: {
        edit: 'Edit',
        rank: 'Rank',
        rawScore: 'Raw score',
        editRank: 'Edit rank',
        editRaw: 'Edit raw score',
    } },
    es: { local: {
        edit: 'Editar',
        rank: 'Puesto',
        rawScore: 'Puntuación original',
        editRank: 'Editar puesto',
        editRaw: 'Editar puntuación original',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.editable-cell {
    display: flex;
    align-items: center;
    gap: 0.25rem;
    min-width: 6rem;
}
.editable-cell > :first-child {
    flex: 1;
    overflow-wrap: anywhere;
}
.editable-cell button {
    flex-shrink: 0;
}
</style>
