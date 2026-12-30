<template>
    <section class="general-host">
        <h3>{{ t('local.management') }}</h3>
        <div class="host-actions">
            <BaseButton :disabled="loading" @click="refresh">
                {{ t('action.refresh') }}
            </BaseButton>
            <span v-if="task" role="status">{{ task.status }}</span>
        </div>
        <ElTabs v-model="selectedTab" data-cy="general-host-tabs">
            <ElTabPane name="metadata" :label="t('local.metadata')" :disabled="!editable">
                <Config v-if="editable" :value="config" :save-config="saveConfig" :disabled="blocked" :application-frozen="tournament.state !== TournamentState.Pending" />
            </ElTabPane>
            <ElTabPane name="results" :label="t('local.resultDisplay')">
                <ResultEntry v-model:results="results" :tournament="tournament" :participants="participants" :blocked="blocked" :refresh="refresh" :save-columns="saveColumns" @task="task = $event" />
            </ElTabPane>
            <ElTabPane name="manual" :label="t('local.manualParticipants')" :disabled="!finished || blocked">
                <ManualParticipant v-if="finished && !blocked" :tournament-id="tournament.id" @participant="addedParticipant" />
            </ElTabPane>
        </ElTabs>
    </section>
</template>

<script setup lang="ts">
import '@/styles/vendors/element-plus-tabs.less';
import { ElTabPane, ElTabs } from 'element-plus';
import { computed, onScopeDispose, ref, shallowRef, watch } from 'vue';
import type { PropType } from 'vue';
import { useI18n } from 'vue-i18n';

import Config from './Config.vue';
import ManualParticipant from './ManualParticipant.vue';
import ResultEntry from './ResultEntry.vue';

import BaseButton from '@/components/common/BaseButton.vue';
import { actionSuccessNotification, httpErrorNotification } from '@/components/Notifications';
import { fetchGeneralResults, fetchGeneralTask, fetchTournament, setGeneralTournament, setGeneralTournamentColumns } from '@/services/tournamentService';
import type { TournamentTask } from '@/services/tournamentService';
import { store } from '@/store';
import { globalNow } from '@/utils/datetime';
import type { GeneralParticipant } from '@/utils/generalParticipant';
import type { GeneralColumn, GeneralConfig } from '@/utils/generalTournament';
import { TournamentState } from '@/utils/ms_const';
import { Tournament } from '@/utils/tournaments';
import type { TournamentParticipant } from '@/utils/tournaments';

const props = defineProps({ tournament: { type: Tournament, required: true }, participants: { type: Array as PropType<TournamentParticipant[]>, required: true } });
const emit = defineEmits<{ updated: [tournament: Tournament]; participant: [participant: TournamentParticipant]; blocked: [value: boolean] }>();
const state = computed(() => props.tournament.getDisplayState(globalNow.value));
const editable = computed(() => props.tournament.state === TournamentState.Normal || state.value === TournamentState.Pending);
const finished = computed(() => state.value === TournamentState.Finished);
const config = computed<GeneralConfig | undefined>(() => (props.tournament.generalData && props.tournament.startDate && props.tournament.endDate
    ? {
        name: props.tournament.generalData.name,
        description: props.tournament.generalData.description,
        registration_mode: props.tournament.generalData.registration_mode,
        participant_duration: props.tournament.generalData.participant_duration,
        start_time: props.tournament.rawStartTime ?? props.tournament.startDate.toISOString(),
        end_time: props.tournament.rawEndTime ?? props.tournament.endDate.toISOString(),
        live_update: props.tournament.live_update,
        allow_arbiter: props.tournament.allow_arbiter,
    }
    : undefined));
const task = shallowRef<TournamentTask | null>(null);
const blocked = computed(() => task.value?.status === 'READY' || task.value?.status === 'RUNNING');
watch(blocked, (value) => {
    emit('blocked', value);
}, { immediate: true });
const selectedTab = ref('results');
const results = shallowRef<GeneralParticipant[]>([]);
const loading = ref(false);
let generation = 0;

function hostDataAvailable(tournament: Tournament) {
    return tournament.state === TournamentState.Awarded || (tournament.state === TournamentState.Normal && (tournament.live_update || tournament.getDisplayState(globalNow.value) === TournamentState.Finished));
}
async function refresh() {
    const request = generation;
    loading.value = true;
    try {
        const [info, currentTask] = await Promise.all([fetchTournament(props.tournament.id), fetchGeneralTask(props.tournament.id)]);
        if (request !== generation) return;
        task.value = currentTask;
        const current = new Tournament(info);
        emit('updated', current);
        if (hostDataAvailable(current)) {
            const rows = await fetchGeneralResults(current.id);
            if (request === generation) results.value = rows;
        } else results.value = [];
    } catch (error) {
        if (request === generation) httpErrorNotification(error);
    } finally {
        if (request === generation) loading.value = false;
    }
}
async function saveConfig(value: GeneralConfig) {
    const request = generation;
    const info = await setGeneralTournament(props.tournament.id, value);
    if (request !== generation) return;
    emit('updated', new Tournament(info));
    actionSuccessNotification();
}
async function saveColumns(columns: GeneralColumn[]) {
    const request = generation;
    const info = await setGeneralTournamentColumns(props.tournament.id, columns);
    if (request !== generation) return;
    emit('updated', new Tournament(info));
    actionSuccessNotification();
}
async function addedParticipant(participant: TournamentParticipant) {
    emit('participant', participant);
    await refresh();
}
watch([() => props.tournament.id, () => store.user.id, () => store.login_status], () => {
    generation += 1;
    results.value = [];
    task.value = null;
    selectedTab.value = 'results';
    void refresh();
}, { immediate: true });
watch([editable, finished, blocked], () => {
    if ((selectedTab.value === 'metadata' && !editable.value) || (selectedTab.value === 'manual' && (!finished.value || blocked.value))) selectedTab.value = 'results';
});
onScopeDispose(() => {
    generation += 1;
});
const i18nMessages = {
    'zh-cn': { local: {
        management: '主办方管理',
        metadata: '元数据',
        resultDisplay: '结果展示',
        manualParticipants: '手动添加参赛者',
    } },
    en: { local: {
        management: 'Host management',
        metadata: 'Metadata',
        resultDisplay: 'Result display',
        manualParticipants: 'Manual participants',
    } },
    es: { local: {
        management: 'Gestión del organizador',
        metadata: 'Metadatos',
        resultDisplay: 'Visualización de resultados',
        manualParticipants: 'Participantes manuales',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.general-host {
    border-top: 1px solid var(--ui-border-color-light);
    margin-top: 1rem;
}
.host-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: center;
    margin-block: 0.75rem;
}
</style>
