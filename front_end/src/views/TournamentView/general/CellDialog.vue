<template>
    <ElDialog model-value :title="title" width="min(440px, 90vw)" data-cy="general-cell-dialog" @close="emit('close')">
        <form class="cell-form" @submit.prevent="confirm">
            <label v-if="nullable" class="checkbox"><input v-model="empty" class="checkbox-input" type="checkbox" data-cy="cell-empty"><span>{{ t('local.empty') }}</span></label>
            <fieldset :disabled="empty" class="cell-fields">
                <label v-if="type === 'boolean'" class="checkbox"><input v-model="booleanValue" class="checkbox-input" type="checkbox" data-cy="cell-value"><span>{{ title }}</span></label>
                <label v-else-if="type === 'date'" data-cy="cell-date">{{ title }}<ElDatePicker v-model="dateValue" type="datetime" :disabled="empty" /></label>
                <label v-else-if="type === 'string'">{{ title }}<input v-model="textValue" class="base-input" data-cy="cell-value"></label>
                <template v-else>
                    <label>{{ type === 'video' ? 'ID' : title }}<input v-model.number="numberValue" class="base-input" type="number" :min="type === 'rank' || type === 'video' ? 1 : type === 'rank_score' ? 0 : undefined" :max="nullable ? undefined : 65535" :step="type === 'number' ? 'any' : 1" data-cy="cell-value" required></label>
                    <label v-if="type === 'number' || type === 'video'">{{ t('local.text') }}<input v-model="textValue" class="base-input" data-cy="cell-text"></label>
                </template>
            </fieldset>
            <p v-if="invalid" class="text-danger" role="alert">
                {{ t('local.invalid') }}
            </p>
            <div class="cell-actions">
                <BaseButton @click="emit('close')">
                    {{ t('button.cancel') }}
                </BaseButton>
                <BaseButton native-type="submit" type="primary">
                    {{ t('button.confirm') }}
                </BaseButton>
            </div>
        </form>
    </ElDialog>
</template>

<script setup lang="ts">
import '@/styles/checkbox.css';
import { ElDatePicker, ElDialog } from 'element-plus';
import { computed, ref } from 'vue';
import type { PropType } from 'vue';
import { useI18n } from 'vue-i18n';

import BaseButton from '@/components/common/BaseButton.vue';
import { validGeneralCell } from '@/utils/generalTournament';
import type { GeneralCell, GeneralCellType } from '@/utils/generalTournament';

const props = defineProps({ title: { type: String, required: true }, type: { type: String as PropType<GeneralCellType | 'rank' | 'rank_score'>, required: true }, value: { type: [String, Number, Boolean, Object] as PropType<GeneralCell | number>, default: null } });
const emit = defineEmits<{ close: []; save: [value: GeneralCell | number] }>();
const nullable = computed(() => props.type !== 'rank' && props.type !== 'rank_score');
const empty = ref(nullable.value && props.value === null);
const booleanValue = ref(props.value === true);
const textValue = ref(typeof props.value === 'string' ? props.value : typeof props.value === 'object' && props.value !== null ? props.value.text : '');
const numberValue = ref(typeof props.value === 'number' ? props.value : typeof props.value === 'object' && props.value !== null ? 'id' in props.value ? props.value.id : props.value.value : props.type === 'rank' || props.type === 'video' ? 1 : 0);
const dateValue = ref<Date | null>(props.type === 'date' && typeof props.value === 'string' ? new Date(props.value) : null);
const invalid = ref(false);
function confirm() {
    const { value: checked } = booleanValue;
    const { value: text } = textValue;
    const { value: numeric } = numberValue;
    let value: GeneralCell | number;
    if (nullable.value && empty.value) value = null;
    else if (props.type === 'boolean') value = checked;
    else if (props.type === 'date') value = dateValue.value && Number.isFinite(dateValue.value.getTime()) ? dateValue.value.toISOString() : '';
    else if (props.type === 'string') value = text;
    else if (props.type === 'video') value = { id: numeric, text };
    else if (props.type === 'number') value = { value: numeric, text };
    else value = numeric;
    if (props.type === 'rank' || props.type === 'rank_score') invalid.value = typeof value !== 'number' || !Number.isInteger(value) || value < (props.type === 'rank' ? 1 : 0) || value > 65535;
    else invalid.value = !validGeneralCell(value, props.type);
    if (!invalid.value) emit('save', value);
}
const i18nMessages = {
    'zh-cn': { local: {
        empty: '空值',
        text: '显示文本',
        invalid: '请检查单元格的值。',
    } },
    en: { local: {
        empty: 'Empty',
        text: 'Display text',
        invalid: 'Check the cell value.',
    } },
    es: { local: {
        empty: 'Vacío',
        text: 'Texto mostrado',
        invalid: 'Revisa el valor de la celda.',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.cell-form, .cell-fields, .cell-fields > label:not(.checkbox) {
    display: grid;
    gap: 0.5rem;
}
.cell-fields {
    border: 0;
    margin: 0;
    padding: 0;
    min-width: 0;
}
.cell-fields input:not([type='checkbox']) {
    box-sizing: border-box;
    width: 100%;
}
.cell-actions {
    display: flex;
    justify-content: flex-end;
    gap: 0.5rem;
}
</style>
