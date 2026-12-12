<template>
    <!-- @vue-generic {MiniGSCParticipant} -->
    <ElTable :data="data" :default-sort="{ prop: 'sum', order: 'ascending' }" @row-click="handleRowClick">
        <ElTableColumn prop="user_id">
            <template #default="{row}">
                <PlayerName v-if="row.user_id !== 0" :user-id="row.user_id" />
                <span v-else>{{ row.arbiter_identifier__identifier ?? t('anonymous') }}</span>
            </template>
        </ElTableColumn>
        <ElTableColumn v-for="level in levels" :key="level" :label="t(levelLabels[level])">
            <template #header>
                <button type="button" class="level-header" :data-cy="`minigsc-level-${level}`" @click="toggleLevel(level)">
                    {{ t(levelLabels[level]) }}
                </button>
            </template>
            <!-- @vue-generic {MiniGSCParticipant} -->
            <ElTableColumn v-for="index in visibleIndices(level)" :key="index" :prop="miniGSCScoreProp(level, index)" :label="ordinalLabel(index)" sortable>
                <template #default="{row}">
                    {{ ms_to_s(row.score(level, index)) }}
                </template>
            </ElTableColumn>
            <ElTableColumn :prop="`${level}sum`" :label="t('score.sum')" sortable>
                <template #default="{row}">
                    {{ ms_to_s(row.levelSum(level)) }}
                </template>
            </ElTableColumn>
        </ElTableColumn>
        <ElTableColumn prop="sum" :label="t('level.sum')" sortable>
            <template #default="{row}">
                {{ ms_to_s(row.sum) }}
            </template>
        </ElTableColumn>
    </ElTable>
</template>

<script setup lang="ts">
import '@/styles/vendors/element-plus-table.css';
import { ElTable, ElTableColumn } from 'element-plus';
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';

import PlayerName from '@/components/PlayerName.vue';
import { ms_to_s } from '@/utils';
import { MiniGSCCounts, miniGSCScoreProp } from '@/utils/minigsc';
import type { MiniGSCLevel, MiniGSCParticipant } from '@/utils/minigsc';

defineProps({
    data: {
        type: Array<MiniGSCParticipant>,
        default: () => [],
    },
});

const emit = defineEmits<{ 'row-click': [participant: MiniGSCParticipant] }>();

const { t } = useI18n();

const levels: MiniGSCLevel[] = ['b', 'i', 'e'];
const levelLabels: Record<MiniGSCLevel, string> = { b: 'level.b', i: 'level.i', e: 'level.e' };
const expandedLevel = ref<MiniGSCLevel | null>(null);

function toggleLevel(level: MiniGSCLevel) {
    expandedLevel.value = expandedLevel.value === level ? null : level;
}

function visibleIndices(level: MiniGSCLevel): number[] {
    const count = MiniGSCCounts[level];
    if (expandedLevel.value === level) return Array.from({ length: count }, (_, index) => index);
    if (expandedLevel.value === null) return [0, count - 1];
    return [];
}

function ordinalLabel(index: number): string {
    return t('minigsc.ordinal', { n: index + 1 });
}

function handleRowClick(row: MiniGSCParticipant) {
    emit('row-click', row);
}
</script>

<style lang="less" scoped>
.level-header {
    border: 0;
    background: none;
    padding: 0;
    color: inherit;
    font: inherit;
    cursor: pointer;
}
</style>
