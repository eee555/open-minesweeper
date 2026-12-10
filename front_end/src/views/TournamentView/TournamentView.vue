<template>
    <ElTabs v-if="tournamentId === undefined" v-model="currentListTab" @tab-change="loadTournamentList">
        <ElTabPane v-for="tab in listTabs" :key="tab.name" :label="t(tab.label)" :name="tab.name" lazy>
            <TournamentList :tournament-list="tournamentLists[tab.name]" />
        </ElTabPane>
    </ElTabs>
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

import { httpErrorNotification } from '@/components/Notifications';
import { fetchTournament, fetchTournamentList } from '@/services/tournamentService';
import type { TournamentListCategory, TournamentListFilters } from '@/services/tournamentService';
import { TournamentState, TournamentSubclass } from '@/utils/ms_const';
import { Tournament } from '@/utils/tournaments';

const { t } = useI18n();

type ListTabName = 'normal' | 'gsc' | 'weekly' | 'weeklyEff' | 'other' | 'pending' | 'cancelled';

const approvedStates = [TournamentState.Normal, TournamentState.Awarded];
const listTabs: { name: ListTabName; label: string; category: TournamentListCategory; filters?: TournamentListFilters }[] = [
    { name: 'normal', label: 'tournament.listTabs.normal', category: 'normal' },
    { name: 'gsc', label: 'tournament.listTabs.gsc', category: 'all', filters: { subclass: [TournamentSubclass.GSC, TournamentSubclass.MiniGSC], state: approvedStates } },
    { name: 'weekly', label: 'tournament.listTabs.weekly', category: 'all', filters: { subclass: [TournamentSubclass.Weekly], state: approvedStates } },
    { name: 'weeklyEff', label: 'tournament.listTabs.weeklyEff', category: 'all', filters: { subclass: [TournamentSubclass.WeeklyEff], state: approvedStates } },
    { name: 'other', label: 'tournament.listTabs.other', category: 'all', filters: { subclass: [TournamentSubclass.Unknown], state: approvedStates } },
    { name: 'pending', label: 'tournament.listTabs.pending', category: 'other', filters: { state: [TournamentState.Pending] } },
    { name: 'cancelled', label: 'tournament.listTabs.cancelled', category: 'other', filters: { state: [TournamentState.Cancelled] } },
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
const requestedListTabs = new Set<ListTabName>();

function loadTournamentList(name: TabPaneName = currentListTab.value) {
    const tab = listTabs.find((item) => item.name === name);
    if (!tab || requestedListTabs.has(tab.name)) return;
    requestedListTabs.add(tab.name);

    fetchTournamentList(tab.category, tab.filters).then((data) => {
        tournamentLists.value[tab.name] = data.map((tournament) => new Tournament(tournament));
    }).catch((error: unknown) => {
        requestedListTabs.delete(tab.name);
        httpErrorNotification(error);
    });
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
        loadTournamentList();
        return;
    }

    await fetchTournament(newId).then((data) => {
        tournament.value = new Tournament(data);
    }).catch(httpErrorNotification);
}, { immediate: true });
</script>
