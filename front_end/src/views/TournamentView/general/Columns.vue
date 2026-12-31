<template>
    <tr data-cy="general-column-keys">
        <th scope="row">
            Key
        </th>
        <th scope="col" class="fixed-column">
            <code>rank</code>
        </th>
        <th scope="col" class="fixed-column">
            <code>user_id / display_name</code>
        </th>
        <th scope="col" class="fixed-column">
            <code>rank_score</code>
        </th>
        <th v-for="(column, index) in columns" :key="index" scope="col" class="custom-column">
            <div class="editable-cell">
                <code>{{ column.key }}</code><BaseButton text :disabled="disabled" :title="t('local.edit')" :aria-label="`${t('local.edit')} Key ${index + 1}`" @click="edit(index, 'key')">
                    <i class="pi pi-pencil" />
                </BaseButton>
            </div>
        </th>
        <th scope="col" class="fixed-column">
            --
        </th>
    </tr>
    <tr data-cy="general-column-labels">
        <th scope="row">
            {{ t('local.label') }}
        </th>
        <th scope="col" class="fixed-column">
            {{ t('local.rank') }}
        </th>
        <th scope="col" class="fixed-column">
            {{ t('prop.realName') }}
        </th>
        <th scope="col" class="fixed-column">
            {{ t('local.rawScore') }}
        </th>
        <th v-for="(column, index) in columns" :key="index" scope="col" class="custom-column">
            <div class="editable-cell">
                <span>{{ column.label }}</span><BaseButton text :disabled="disabled" :title="t('local.edit')" :aria-label="`${t('local.edit')} ${t('local.label')} ${index + 1}`" @click="edit(index, 'label')">
                    <i class="pi pi-pencil" />
                </BaseButton>
            </div>
        </th>
        <th scope="col" class="fixed-column">
            {{ t('local.points') }}
        </th>
    </tr>
    <tr data-cy="general-column-types">
        <th scope="row">
            {{ t('local.type') }}
        </th>
        <th class="fixed-column">
            {{ t('local.number') }}
        </th><th class="fixed-column">
            {{ t('local.player') }}
        </th><th class="fixed-column">
            {{ t('local.number') }}
        </th>
        <th v-for="(column, index) in columns" :key="index" class="custom-column">
            <div class="editable-cell">
                <span>{{ t(`local.${column.type}`) }}</span><BaseButton text :disabled="disabled" :title="t('local.edit')" :aria-label="`${t('local.edit')} ${t('local.type')} ${index + 1}`" @click="edit(index, 'type')">
                    <i class="pi pi-pencil" />
                </BaseButton>
            </div>
        </th>
        <th class="fixed-column">
            {{ t('local.number') }}
        </th>
    </tr>
    <tr data-cy="general-column-actions">
        <th scope="row">
            <BaseButton :disabled="disabled || columns.length >= 20" :title="t('local.add')" :aria-label="t('local.add')" data-cy="general-column-add" @click="add">
                <i class="pi pi-plus" />
            </BaseButton>
        </th>
        <td class="fixed-column" /><td class="fixed-column" /><td class="fixed-column" />
        <td v-for="(column, index) in columns" :key="index" class="custom-column">
            <div class="column-actions">
                <BaseButton :disabled="disabled || index === 0" :title="t('local.left')" :aria-label="t('local.left')" @click="move(index, -1)">
                    <i class="pi pi-arrow-left" />
                </BaseButton>
                <BaseButton :disabled="disabled || index === columns.length - 1" :title="t('local.right')" :aria-label="t('local.right')" @click="move(index, 1)">
                    <i class="pi pi-arrow-right" />
                </BaseButton>
                <BaseButton :disabled="disabled" :title="t('button.delete')" :aria-label="`${t('button.delete')} ${column.label}`" @click="remove(index)">
                    <i class="pi pi-trash" />
                </BaseButton>
            </div>
        </td>
        <td class="fixed-column" />
    </tr>
    <ElDialog v-if="editing" model-value append-to-body :title="editing.index === null ? t('local.add') : t('local.edit')" width="min(440px, 90vw)" data-cy="general-column-dialog" @close="editing = null">
        <form class="column-form" @submit.prevent="confirm">
            <label v-if="editing.field === null || editing.field === 'key'">Key<input v-model="editing.value.key" class="base-input" data-cy="column-key" required></label>
            <label v-if="editing.field === null || editing.field === 'label'">{{ t('local.label') }}<input v-model="editing.value.label" class="base-input" data-cy="column-label" required></label>
            <label v-if="editing.field === null || editing.field === 'type'">{{ t('local.type') }}<select v-model="editing.value.type" class="base-select" data-cy="column-type"><option v-for="type in generalCellTypes" :key="type" :value="type">{{ t(`local.${type}`) }}</option></select></label>
            <p v-if="invalid" class="text-danger" role="alert">
                {{ t('local.invalid') }}
            </p>
            <div class="column-actions">
                <BaseButton @click="editing = null">
                    {{ t('button.cancel') }}
                </BaseButton><BaseButton native-type="submit" type="primary">
                    {{ t('button.confirm') }}
                </BaseButton>
            </div>
        </form>
    </ElDialog>
</template>

<script setup lang="ts">
import { ElDialog } from 'element-plus';
import { ref, watch } from 'vue';
import type { PropType } from 'vue';
import { useI18n } from 'vue-i18n';

import BaseButton from '@/components/common/BaseButton.vue';
import { generalCellTypes, validateGeneralColumns } from '@/utils/generalTournament';
import type { GeneralColumn } from '@/utils/generalTournament';

const props = defineProps({ disabled: { type: Boolean, default: false } });
const emit = defineEmits<{ rename: [oldKey: string, newKey: string]; remove: [key: string]; typeChange: [key: string] }>();
const columns = defineModel({ type: Array as PropType<GeneralColumn[]>, required: true });
const editing = ref<{ index: number | null; field: keyof GeneralColumn | null; value: GeneralColumn } | null>(null);
const invalid = ref(false);
function edit(index: number, field: keyof GeneralColumn) {
    invalid.value = false;
    editing.value = { index, field, value: { ...columns.value[index] } };
}
function add() {
    invalid.value = false;
    editing.value = { index: null, field: null, value: { key: crypto.randomUUID().slice(0, 8), label: '', type: 'string' } };
}
function confirm() {
    if (!editing.value || props.disabled) return;
    const { index, value } = editing.value;
    const next = columns.value.map((column) => ({ ...column }));
    if (index === null) next.push({ ...value });
    else next[index] = { ...value };
    try {
        validateGeneralColumns(next);
    } catch {
        invalid.value = true;
        return;
    }
    if (index !== null) {
        const previous = columns.value[index];
        if (previous.key !== value.key) emit('rename', previous.key, value.key);
        if (previous.type !== value.type) emit('typeChange', value.key);
    }
    columns.value = next;
    editing.value = null;
}
function move(index: number, step: number) {
    const next = [...columns.value];
    [next[index], next[index + step]] = [next[index + step], next[index]];
    columns.value = next;
}
function remove(index: number) {
    emit('remove', columns.value[index].key);
    columns.value = columns.value.filter((_, position) => position !== index);
}
watch(() => props.disabled, (disabled) => {
    if (disabled) editing.value = null;
});
const i18nMessages = {
    'zh-cn': { local: {
        edit: '编辑',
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
        left: '左移',
        right: '右移',
        add: '添加列',
        invalid: '请检查列定义。',
    } },
    en: { local: {
        edit: 'Edit',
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
        left: 'Move left',
        right: 'Move right',
        add: 'Add column',
        invalid: 'Check the column definitions.',
    } },
    es: { local: {
        edit: 'Editar',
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
        left: 'Mover a la izquierda',
        right: 'Mover a la derecha',
        add: 'Añadir columna',
        invalid: 'Revisa las definiciones de columnas.',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
th[scope='row'] {
    min-width: 7rem;
}
.fixed-column {
    min-width: 6rem;
}
.fixed-column code, .column-actions {
    white-space: nowrap;
}
.custom-column {
    min-width: 12rem;
    width: 12rem;
}
.editable-cell, .column-actions {
    display: flex;
    align-items: center;
    gap: 0.25rem;
}
.editable-cell > :first-child {
    flex: 1;
    overflow-wrap: anywhere;
}
.column-form, .column-form > label {
    display: grid;
    gap: 0.5rem;
}
.column-form .column-actions {
    justify-content: flex-end;
}
</style>
