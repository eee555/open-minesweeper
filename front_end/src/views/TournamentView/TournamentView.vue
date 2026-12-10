<template>
    <div v-if="tournamentId === undefined" class="tournament-list-tabs-wrapper">
        <ElTabs v-model="currentListTab" class="tournament-list-tabs" @tab-change="loadTournamentList">
            <ElTabPane v-for="tab in listTabs" :key="tab.name" :label="t(tab.label)" :name="tab.name" lazy>
                <TournamentList :tournament-list="tournamentLists[tab.name]" />
            </ElTabPane>
        </ElTabs>
        <BaseTextButton
            class="tournament-list-refresh" size="small" underline="never"
            :disabled="refreshing" :aria-label="t('action.refresh')" @click="refreshCurrentTab"
        >
            <BaseIconRefresh :loading="refreshing" />
            <span>{{ t('action.refresh') }}</span>
        </BaseTextButton>
    </div>
    <GSCApp v-else-if="tournament?.subclass === TournamentSubclass.GSC" :tournament="tournament" />
    <MiniGSCApp v-else-if="tournament?.subclass === TournamentSubclass.MiniGSC" :tournament="tournament" />
    <WeeklyApp v-else-if="tournament?.subclass === TournamentSubclass.Weekly" :tournament="tournament" />
    <WeeklyEffApp v-else-if="tournament?.subclass === TournamentSubclass.WeeklyEff" :tournament="tournament" />
    <TournamentDetail v-else-if="tournament" :tournament="tournament" />
</template>

<script setup lang="ts">
import '@/styles/vendors/element-plus-tabs.less';
import type { TabPaneName } from 'element-plus';
import { ElTabPane, ElTabs } from 'element-plus';
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute } from 'vue-router';

import GSCApp from './gsc/App.vue';
import MiniGSCApp from './minigsc/App.vue';
import TournamentDetail from './TournamentDetail.vue';
import TournamentList from './TournamentList.vue';
import WeeklyApp from './weekly/App.vue';
import WeeklyEffApp from './weekly_eff/App.vue';

import BaseTextButton from '@/components/common/BaseTextButton.vue';
import { BaseIconRefresh } from '@/components/common/icon';
import { httpErrorNotification } from '@/components/Notifications';
import { fetchTournament, fetchTournamentList } from '@/services/tournamentService';
import type { TournamentListCategory, TournamentListFilters } from '@/services/tournamentService';
import { TournamentState, TournamentSubclass } from '@/utils/ms_const';
import { Tournament } from '@/utils/tournaments';

const { t } = useI18n();

type ListTabName = 'normal' | 'gsc' | 'weekly' | 'weeklyEff' | 'other' | 'pending' | 'cancelled';

const listTabs: { name: ListTabName; label: string; category: TournamentListCategory; filters?: TournamentListFilters }[] = [
    { name: 'normal', label: 'tournament.listTabs.normal', category: 'normal' },
    { name: 'gsc', label: 'tournament.listTabs.gsc', category: 'all', filters: { subclass: [TournamentSubclass.GSC, TournamentSubclass.MiniGSC] } },
    { name: 'weekly', label: 'tournament.listTabs.weekly', category: 'all', filters: { subclass: [TournamentSubclass.Weekly] } },
    { name: 'weeklyEff', label: 'tournament.listTabs.weeklyEff', category: 'all', filters: { subclass: [TournamentSubclass.WeeklyEff] } },
    { name: 'other', label: 'tournament.listTabs.other', category: 'all', filters: { subclass: [TournamentSubclass.Unknown] } },
    { name: 'pending', label: 'tournament.listTabs.pending', category: 'all', filters: { state: [TournamentState.Pending] } },
    { name: 'cancelled', label: 'tournament.listTabs.cancelled', category: 'all', filters: { state: [TournamentState.Cancelled] } },
];
const currentListTab = ref<ListTabName>('normal');
const tournamentLists = ref<Record<ListTabName, Tournament[]>>({
    normal: [],
    gsc: [],
    weekly: [],
    weeklyEff: [],
    other: [],
    pending: [],
    cancelled: [],
});
const loadedListTabs = new Set<ListTabName>();
const loadingListTabs = ref(new Set<ListTabName>());
const refreshing = computed(() => loadingListTabs.value.has(currentListTab.value));

async function loadTournamentList(name: TabPaneName = currentListTab.value, force = false) {
    const tab = listTabs.find((item) => item.name === name);
    if (!tab || loadingListTabs.value.has(tab.name) || (!force && loadedListTabs.has(tab.name))) return;
    loadingListTabs.value.add(tab.name);

    try {
        const data = await fetchTournamentList(tab.category, tab.filters);
        tournamentLists.value[tab.name] = data.map((tournament) => new Tournament(tournament));
        loadedListTabs.add(tab.name);
    } catch (error: unknown) {
        httpErrorNotification(error);
    } finally {
        loadingListTabs.value.delete(tab.name);
    }
}

function refreshCurrentTab() {
    void loadTournamentList(currentListTab.value, true);
}

const route = useRoute();
const tournament = ref<Tournament>();

const tournamentId = computed(() => {
    const { id } = route.params;
    if (typeof id !== 'string') return undefined;
    return id;
});

watch(tournamentId, async (newId) => {
    tournament.value = undefined;
    if (newId === undefined) {
        await loadTournamentList();
        return;
    }

    await fetchTournament(newId).then((data) => {
        tournament.value = new Tournament(data);
    }).catch(httpErrorNotification);
}, { immediate: true });
</script>

<style scoped>
.tournament-list-tabs-wrapper {
    min-width: 0;
    position: relative;
}

.tournament-list-tabs :deep(> .el-tabs__header) {
    padding-inline-end: 96px;
}

.tournament-list-refresh {
    align-items: center;
    display: inline-flex;
    height: 40px;
    position: absolute;
    right: 8px;
    top: 0;
    z-index: 1;
}
</style>
