<template>
    <details class="general-edit-rules" data-cy="general-column-rules">
        <summary>{{ t('local.editRules') }}</summary>
        <p>{{ t('local.editTiming') }}</p>
        <p>{{ t('local.existingData') }}</p>
        <p>{{ t('local.columnLimits') }}</p>
    </details>
    <BaseTable :empty="false" :column-count="4" data-cy="general-columns">
        <template #head>
            <tr><th>Key</th><th>{{ t('local.label') }}</th><th>{{ t('local.type') }}</th><th>{{ t('prop.action') }}</th></tr>
        </template>
        <tr v-for="column in fixedColumns" :key="column.key" class="text-secondary" data-cy="fixed-column">
            <td><code>{{ column.key }}</code></td><td>{{ t(column.label) }}</td><td>{{ t(column.type) }}</td><td />
        </tr>
        <tr v-for="(column, index) in columns" :key="index" data-cy="custom-column">
            <td><input v-model="column.key" class="base-input" :aria-label="`Key ${index + 1}`" :disabled="disabled"></td>
            <td><input v-model="column.label" class="base-input" :aria-label="`${t('local.label')} ${index + 1}`" :disabled="disabled"></td>
            <td>
                <select v-model="column.type" class="base-select" :aria-label="`${t('local.type')} ${index + 1}`" :disabled="disabled">
                    <option v-for="type in generalCellTypes" :key="type" :value="type">
                        {{ t(`local.${type}`) }}
                    </option>
                </select>
            </td>
            <td class="column-actions">
                <BaseButton :disabled="disabled || index === 0" :title="t('local.up')" :aria-label="t('local.up')" @click="move(index, -1)">
                    <i class="pi pi-arrow-up" />
                </BaseButton>
                <BaseButton :disabled="disabled || index === columns.length - 1" :title="t('local.down')" :aria-label="t('local.down')" @click="move(index, 1)">
                    <i class="pi pi-arrow-down" />
                </BaseButton>
                <BaseButton :disabled="disabled" :title="t('button.delete')" :aria-label="t('button.delete')" @click="columns.splice(index, 1)">
                    <i class="pi pi-trash" />
                </BaseButton>
            </td>
        </tr>
        <tr class="text-secondary" data-cy="fixed-column">
            <td>--</td><td>{{ t('local.points') }}</td><td>{{ t('local.number') }}</td><td />
        </tr>
    </BaseTable>
    <BaseButton :disabled="disabled || columns.length >= 20" @click="addColumn">
        <i class="pi pi-plus" />{{ t('local.add') }}
    </BaseButton>
</template>

<script setup lang="ts">
import './edit-rules.css';
import type { PropType } from 'vue';
import { useI18n } from 'vue-i18n';

import BaseButton from '@/components/common/BaseButton.vue';
import BaseTable from '@/components/common/BaseTable.vue';
import { generalCellTypes } from '@/utils/generalTournament';
import type { GeneralColumn } from '@/utils/generalTournament';

defineProps({ disabled: { type: Boolean, default: false } });
const columns = defineModel({ type: Array as PropType<GeneralColumn[]>, required: true });
const fixedColumns = [
    { key: 'rank', label: 'local.rank', type: 'local.number' },
    { key: 'user_id / display_name', label: 'prop.realName', type: 'local.player' },
    { key: 'rank_score', label: 'local.rawScore', type: 'local.number' },
];
function addColumn() {
    columns.value.push({ key: crypto.randomUUID().slice(0, 8), label: '', type: 'string' });
}
function move(index: number, step: number) {
    const next = [...columns.value];
    [next[index], next[index + step]] = [next[index + step], next[index]];
    columns.value = next;
}
const i18nMessages = {
    'zh-cn': { local: {
        editRules: '成绩列的修改规则',
        editTiming: '申请时及颁奖前可修改，即使已有参赛者或成绩；颁奖或取消后冻结，颁奖任务等待或运行时暂停修改。',
        existingData: '修改 key、类型或删除列不会转换、迁移或清理已有成绩，主办方需自行保证数据一致。label 只影响显示，不参与成绩定位。',
        columnLimits: '最多 20 个自定义列，key 同场唯一、长度 1-32，只能使用英文字母、数字和下划线，不能使用保留字段名；label 最多 20 字。名次、选手、原始分及比赛积分为固定列，不能编辑、移动或删除。',
        label: '列标题',
        type: '类型',
        rank: '名次',
        player: '选手',
        rawScore: '原始分',
        points: '比赛积分',
        video: '录像',
        boolean: '布尔',
        date: '日期',
        string: '字符串',
        number: '数值',
        up: '上移',
        down: '下移',
        add: '添加列',
    } },
    en: { local: {
        editRules: 'Result column editing rules',
        editTiming: 'Editable during application and before awards, even with participants or saved results. Awards or cancellation freeze these fields; a queued or running award task pauses changes.',
        existingData: 'Changing a key or type, or deleting a column, does not convert, migrate or clear saved results. The host is responsible for consistency. Labels affect display only; result cells are matched by key.',
        columnLimits: 'At most 20 custom columns. Keys must be unique, use 1-32 ASCII letters, digits or underscores, and avoid reserved field names. Labels allow 20 characters. Rank, player, raw score and points are fixed: they cannot be edited, moved or deleted.',
        label: 'Column label',
        type: 'Type',
        rank: 'Rank',
        player: 'Player',
        rawScore: 'Raw score',
        points: 'Points',
        video: 'Video',
        boolean: 'Boolean',
        date: 'Date',
        string: 'String',
        number: 'Number',
        up: 'Move up',
        down: 'Move down',
        add: 'Add column',
    } },
    es: { local: {
        editRules: 'Reglas para modificar las columnas de resultados',
        editTiming: 'Se pueden modificar durante la solicitud y antes de premiar, aunque haya participantes o resultados. Los premios o la cancelación los congelan; una tarea de premios pendiente o en ejecución pausa los cambios.',
        existingData: 'Cambiar una clave o tipo, o eliminar una columna, no transforma, migra ni borra resultados guardados. El organizador debe mantener la coherencia. Las etiquetas solo afectan a la visualización.',
        columnLimits: 'Como máximo 20 columnas personalizadas. Las claves deben ser únicas, usar entre 1 y 32 letras ASCII, números o guiones bajos y evitar nombres reservados. Las etiquetas admiten 20 caracteres. Puesto, jugador, puntuación original y puntos son columnas fijas: no se editan, mueven ni eliminan.',
        label: 'Título de columna',
        type: 'Tipo',
        rank: 'Puesto',
        player: 'Jugador',
        rawScore: 'Puntuación original',
        points: 'Puntos',
        video: 'Video',
        boolean: 'Booleano',
        date: 'Fecha',
        string: 'Texto',
        number: 'Número',
        up: 'Subir',
        down: 'Bajar',
        add: 'Añadir columna',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.column-actions {
    white-space: nowrap;
}
</style>
