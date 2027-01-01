<template>
    <div v-if="tournamentId === undefined" class="tournament-list-tabs-wrapper">
        <div class="tournament-list-actions">
            <BaseTextButton
                class="tournament-list-refresh" size="small" underline="never"
                :disabled="refreshing" :aria-label="t('action.refresh')" @click="refreshCurrentTab"
            >
                <BaseIconRefresh :loading="refreshing" />
                <span>{{ t('action.refresh') }}</span>
            </BaseTextButton>
            <BaseButton :disabled="!store.canSubmitReplays" @click="applicationOpen = true">
                {{ t('local.host') }}
            </BaseButton>
        </div>
        <ElTabs v-model="currentListTab" class="tournament-list-tabs" @tab-change="loadTournamentList">
            <ElTabPane key="normal" :label="t('tournament.state.n')" name="normal" lazy>
                <TournamentList :tournament-list="tournamentLists.normal" />
            </ElTabPane>
            <ElTabPane key="gsc" :label="t('tournament.gsc')" name="gsc" lazy>
                <TournamentList :tournament-list="tournamentLists.gsc" />
            </ElTabPane>
            <ElTabPane key="weekly" :label="t('tournament.weekly')" name="weekly" lazy>
                <TournamentList :tournament-list="tournamentLists.weekly" />
            </ElTabPane>
            <ElTabPane key="weeklyEff" :label="t('tournament.weeklyEff')" name="weeklyEff" lazy>
                <TournamentList :tournament-list="tournamentLists.weeklyEff" />
            </ElTabPane>
            <ElTabPane key="other" :label="t('local.other')" name="other" lazy>
                <TournamentList :tournament-list="tournamentLists.other" />
            </ElTabPane>
            <ElTabPane key="pending" :label="t('tournament.state.p')" name="pending" lazy>
                <TournamentList :tournament-list="tournamentLists.pending" />
            </ElTabPane>
            <ElTabPane key="cancelled" :label="t('tournament.state.c')" name="cancelled" lazy>
                <TournamentList :tournament-list="tournamentLists.cancelled" />
            </ElTabPane>
        </ElTabs>
        <ElDialog v-if="applicationOpen" v-model="applicationOpen" :title="t('local.host')" width="min(900px, 95vw)">
            <GeneralConfig :save-config="apply" />
        </ElDialog>
    </div>
    <GSCApp v-else-if="tournament?.subclass === TournamentSubclass.GSC" :tournament="tournament" />
    <MiniGSCApp v-else-if="tournament?.subclass === TournamentSubclass.MiniGSC" :tournament="tournament" />
    <WeeklyApp v-else-if="tournament?.subclass === TournamentSubclass.Weekly" :tournament="tournament" />
    <WeeklyEffApp v-else-if="tournament?.subclass === TournamentSubclass.WeeklyEff" :tournament="tournament" />
    <GeneralApp v-else-if="tournament?.subclass === TournamentSubclass.General" :tournament="tournament" />
    <TournamentDetail v-else-if="tournament" :tournament="tournament" />
</template>

<script setup lang="ts">
import '@/styles/vendors/element-plus-tabs.less';
import type { TabPaneName } from 'element-plus';
import { ElDialog, ElTabPane, ElTabs } from 'element-plus';
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute, useRouter } from 'vue-router';

import GeneralApp from './general/App.vue';
import GeneralConfig from './general/Config.vue';
import GSCApp from './gsc/App.vue';
import MiniGSCApp from './minigsc/App.vue';
import TournamentDetail from './TournamentDetail.vue';
import TournamentList from './TournamentList.vue';
import WeeklyApp from './weekly/App.vue';
import WeeklyEffApp from './weekly_eff/App.vue';

import BaseButton from '@/components/common/BaseButton.vue';
import BaseTextButton from '@/components/common/BaseTextButton.vue';
import { BaseIconRefresh } from '@/components/common/icon';
import { httpErrorNotification } from '@/components/Notifications';
import { createGeneralTournament, fetchTournament, fetchTournamentList } from '@/services/tournamentService';
import type { TournamentListCategory, TournamentListFilters } from '@/services/tournamentService';
import { store } from '@/store';
import type { GeneralConfig as GeneralConfigData } from '@/utils/generalTournament';
import { TournamentState, TournamentSubclass } from '@/utils/ms_const';
import { Tournament } from '@/utils/tournaments';

type ListTabName = 'normal' | 'gsc' | 'weekly' | 'weeklyEff' | 'other' | 'pending' | 'cancelled';

const listTabs: { name: ListTabName; category: TournamentListCategory; filters?: TournamentListFilters }[] = [
    { name: 'normal', category: 'normal' },
    { name: 'gsc', category: 'all', filters: { subclass: [TournamentSubclass.GSC, TournamentSubclass.MiniGSC] } },
    { name: 'weekly', category: 'all', filters: { subclass: [TournamentSubclass.Weekly] } },
    { name: 'weeklyEff', category: 'all', filters: { subclass: [TournamentSubclass.WeeklyEff] } },
    { name: 'other', category: 'all', filters: { subclass: [TournamentSubclass.General] } },
    { name: 'pending', category: 'all', filters: { state: [TournamentState.Pending] } },
    { name: 'cancelled', category: 'all', filters: { state: [TournamentState.Cancelled] } },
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
const router = useRouter();
const applicationOpen = ref(false);
async function apply(config: GeneralConfigData) {
    const info = await createGeneralTournament(config);
    applicationOpen.value = false;
    await router.push(`/tournament/${info.id}`);
}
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

const i18nMessages = {
    'zh-cn': { local: { other: '其他', host: '申请主办比赛' } },
    en: { local: { other: 'Other', host: 'Host a tournament' } },
    es: { local: { other: 'Otro', host: 'Organizar un torneo' } },
};

const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.tournament-list-tabs-wrapper {
    container-type: inline-size;
    min-width: 0;
    position: relative;
}

.tournament-list-tabs :deep(> .el-tabs__header) {
    padding-inline-end: 19rem;
}

.tournament-list-actions {
    align-items: center;
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    min-height: 40px;
    position: absolute;
    inset-inline-end: 8px;
    top: 0;
    z-index: 1;
}

.tournament-list-refresh {
    height: 40px;
}

@container (max-width: 40rem) {
    .tournament-list-actions {
        position: static;
        justify-content: flex-end;
        margin-block-end: 0.5rem;
    }

    .tournament-list-tabs :deep(> .el-tabs__header) {
        padding-inline-end: 0;
    }
}
</style>
