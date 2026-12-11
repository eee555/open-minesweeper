<template>
    <section class="top1-ranking">
        <label class="checkbox nf-toggle"><input v-model="nf" class="checkbox-input" type="checkbox"> {{ t('nf') }}</label>
        <p v-if="failed" role="alert" class="text-danger">
            {{ t('ranking.loadFailed') }}
        </p>
        <BaseTable v-loading="loading" table-class="top1-ranking-table" :empty="players.length === 0" :column-count="14" :empty-text="t('ranking.empty')" :table-style="{ width: 'auto', marginInline: 'auto' }">
            <template #head>
                <tr>
                    <th scope="col" rowspan="2" class="table-col-rank">
                        #
                    </th>
                    <th scope="col" rowspan="2" class="table-col-player">
                        {{ t('prop.player') }}
                    </th>
                    <th v-for="group in top1Groups" :key="group" scope="colgroup" colspan="3" class="table-col-center top1-group">
                        {{ t(`level.${group}`) }}
                    </th>
                </tr>
                <tr>
                    <th v-for="column in top1Columns" :key="column.field" scope="col" class="table-col-number" :class="{ 'top1-group': column.stat === 't' }" :aria-sort="sort === column.field ? column.stat === 't' ? 'ascending' : 'descending' : 'none'">
                        <BaseTextButton :type="sort === column.field ? 'primary' : 'default'" :data-field="column.field" :aria-label="`${t(`level.${column.level}`)} ${t(`prop.${topStatNames[column.stat]}`)}`" :aria-pressed="sort === column.field" @click="sort = column.field">
                            {{ t(`prop.${topStatNames[column.stat]}`) }}
                        </BaseTextButton>
                    </th>
                </tr>
            </template>
            <tr v-for="(player, index) in players" :key="player.player_id">
                <td class="table-col-rank">
                    {{ currentStart + index }}
                </td>
                <td class="table-col-player">
                    <PlayerName :user-id="player.player_id" />
                </td>
                <td v-for="column in top1Columns" :key="column.field" class="table-col-number" :class="{ 'top1-group': column.stat === 't' }" :data-field="column.field" :title="String(top1Value(player.records, nf, column.level, column.stat))" :style="cellStyle(player.records, column.level, column.stat)">
                    <VideoPreviewLink v-if="top1VideoId(player.records, nf, column.level, column.stat)" :id="top1VideoId(player.records, nf, column.level, column.stat)">
                        {{ formatTop1Value(player.records, nf, column.level, column.stat) }}
                    </VideoPreviewLink>
                    <template v-else>
                        {{ formatTop1Value(player.records, nf, column.level, column.stat) }}
                    </template>
                </td>
            </tr>
        </BaseTable>
        <BasePagination v-if="total > 0 && currentStart <= total" v-model:page-size="pageSize" :current-start="currentStart" :total="total" :page-size-options="[20, 50, 100]" @change="changeRange" />
    </section>
</template>

<script setup lang="ts">
import { vLoading } from 'element-plus';
import { computed, onScopeDispose, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { queryChoice, queryInteger, queryNF, useRankingQuery } from './useRankingQuery';

import BasePagination from '@/components/common/BasePagination.vue';
import BaseTable from '@/components/common/BaseTable.vue';
import BaseTextButton from '@/components/common/BaseTextButton.vue';
import type { PaginationRange } from '@/components/common/pagination';
import PlayerName from '@/components/PlayerName.vue';
import VideoPreviewLink from '@/components/VideoPreviewLink.vue';
import { fetchTop1Ranking, formatTop1Value, top1Columns, top1Fields, top1Groups, top1Value, top1VideoId } from '@/services/top1RankingService';
import type { Top1Field, Top1Level } from '@/services/top1RankingService';
import { topStatNames } from '@/services/topRankingService';
import type { TopRankingPlayer, TopRecords, TopStat } from '@/services/topRankingService';
import { colorThemes } from '@/store/color';
import { getPiecewiseColorSchemeName } from '@/utils/ms_const';

const props = defineProps({ colored: { type: Boolean, default: false } });
const { fields: { sort, nf, start: currentStart, page_size: queryPageSize }, update } = useRankingQuery<{ sort: Top1Field; nf: boolean; start: number; page_size: number }>(
    { sort: 'sumt', nf: false, start: 1, page_size: 20 },
    (query, defaults) => ({ sort: queryChoice(query.sort, top1Fields, defaults.sort), nf: queryNF(query.nf), start: queryInteger(query.start, defaults.start), page_size: queryChoice(query.page_size, [20, 50, 100], defaults.page_size) }),
    ['sort', 'nf', 'page_size'],
);
const level = computed(() => sort.value.slice(0, -1) as Top1Level);
const stat = computed(() => sort.value.slice(-1) as TopStat);
const pageSize = ref(queryPageSize.value);
watch(queryPageSize, (value) => {
    pageSize.value = value;
});
function changeRange(range: PaginationRange) {
    void update({ start: range.start, page_size: pageSize.value });
}
const players = ref<TopRankingPlayer[]>([]);
const total = ref(0);
const loading = ref(false);
const failed = ref(false);
let requestId = 0;
let controller: AbortController | undefined;

function cellStyle(records: TopRecords, cellLevel: Top1Level, cellStat: TopStat) {
    if (!props.colored || cellLevel === 'sum' || top1VideoId(records, nf.value, cellLevel, cellStat) === undefined) return undefined;
    return colorThemes[getPiecewiseColorSchemeName(topStatNames[cellStat], cellLevel)].value.getStyle(top1Value(records, nf.value, cellLevel, cellStat));
}

async function load() {
    controller?.abort();
    controller = new AbortController();
    const { signal } = controller;
    const request = ++requestId;
    loading.value = true;
    failed.value = false;
    try {
        const start = currentStart.value - 1;
        const result = await fetchTop1Ranking(level.value, stat.value, nf.value, start, start + queryPageSize.value, signal);
        if (request !== requestId) return;
        players.value = result.players;
        total.value = result.count;
        if (start > 0 && start >= total.value) void update({ start: Math.max(1, total.value - queryPageSize.value + 1) }, true);
    } catch {
        if (signal.aborted || request !== requestId) return;
        failed.value = true;
        players.value = [];
        total.value = 0;
    } finally {
        if (request === requestId) loading.value = false;
    }
}
watch([sort, nf, currentStart, queryPageSize], () => {
    void load();
}, { immediate: true });
onScopeDispose(() => {
    requestId++;
    controller?.abort();
});
defineExpose({ refresh: load, loading });
const { t } = useI18n();
</script>

<style scoped>
.top1-ranking {
    display: grid;
    gap: 8px;
    min-width: 0;
}

:deep(.top1-group) {
    border-left: 2px solid var(--ui-border-color);
}
</style>
