<template>
    <PublicTournament :tournament="tournament" :participants="participants" :index="index" :loading="loading" :refresh-participants="refresh" :auto-uploader-enabled="store.canSubmitReplays" :auto-uploader-filter="matchesFilter" :export-available="canExport">
        <template #description>
            <p class="general-rules">
                {{ tournament.getLocalDescription(local.language) }}
            </p>
        </template>
        <template #participationGuide>
            <a :href="guideUrl" target="_blank" rel="noopener noreferrer">{{ t('local.guide') }}</a>
            <BaseButton v-if="!participant" :disabled="!registrationOpen || !store.canSubmitReplays" :loading="registering" @click="registrationDialog = true">
                {{ t('local.register') }}
            </BaseButton>
            <template v-else>
                <div>{{ displayTime(participant.start_time) }} ~ {{ displayTime(participant.end_time) }}</div>
                <span v-if="participant.token" class="ttfamily">{{ participant.token }}<IconCopy :text="participant.token" /></span>
                <div v-if="tournament.allow_arbiter && participant.arbiter_identifier__identifier">
                    {{ participant.arbiter_identifier__identifier }}
                </div>
                <form v-else-if="identifierOpen" @submit.prevent="registerIdentifier">
                    <input v-model="identifier" class="base-input" :aria-label="t('local.arbiter')" required><BaseButton native-type="submit" :loading="registeringIdentifier">
                        {{ t('local.arbiter') }}
                    </BaseButton>
                </form>
            </template>
        </template>
        <template #allSummary="{ data, onParticipantSelect }">
            <Results v-if="state === TournamentState.Awarded" :rows="data" :columns="columns" selectable @select="onParticipantSelect" />
            <BaseTable v-else data-cy="general-registered" :empty="data.length === 0" :column-count="(isHost ? 4 : 3) + (tournament.allow_arbiter ? 1 : 0)" :empty-text="t('ranking.empty')">
                <template #head>
                    <tr>
                        <th>{{ t('prop.realName') }}</th><th>{{ t('local.window') }}</th><th>{{ t('local.token') }}</th><th v-if="tournament.allow_arbiter">
                            {{ t('local.arbiter') }}
                        </th><th v-if="isHost">
                            {{ t('prop.action') }}
                        </th>
                    </tr>
                </template>
                <tr v-for="row in data" :key="row.id">
                    <td><PlayerName v-if="row.user_id" :user-id="row.user_id" /><span v-else>{{ row.display_name }}</span></td>
                    <td>{{ displayTime(row.start_time) }} ~ {{ displayTime(row.end_time) }}</td>
                    <td>{{ row.token }}</td><td v-if="tournament.allow_arbiter">
                        {{ row.arbiter_identifier__identifier }}
                    </td>
                    <td v-if="isHost">
                        <BaseButton :disabled="hostBlocked || !row.canResetRegistration(globalNow)" :aria-label="t('button.delete')" :title="t('button.delete')" @click="deleteTarget = row">
                            <i class="pi pi-trash" />
                        </BaseButton>
                    </td>
                </tr>
            </BaseTable>
        </template>
        <template #personalSummary>
            <span />
        </template>
    </PublicTournament>
    <Host v-if="isHost" :key="`${tournament.id}:${store.user.id}`" :tournament="tournament" :participants="participants" @updated="updated" @participant="registered(new GeneralParticipant($event))" @blocked="hostBlocked = $event" />
    <ElDialog v-if="registrationDialog" v-model="registrationDialog" :title="t('local.register')">
        <p>{{ t('local.confirmRegistration') }}</p>
        <template #footer>
            <BaseButton @click="registrationDialog = false">
                {{ t('button.cancel') }}
            </BaseButton><BaseButton :loading="registering" @click="register">
                {{ t('button.confirm') }}
            </BaseButton>
        </template>
    </ElDialog>
    <ElDialog v-if="deleteTarget" model-value :title="t('button.delete')" @close="deleteTarget = null">
        <p>{{ t('local.confirmDelete') }}</p>
        <template #footer>
            <BaseButton @click="deleteTarget = null">
                {{ t('button.cancel') }}
            </BaseButton><BaseButton :disabled="hostBlocked" :loading="deleting" @click="remove">
                {{ t('button.confirm') }}
            </BaseButton>
        </template>
    </ElDialog>
</template>

<script setup lang="ts">
import { ElDialog } from 'element-plus';
import { computed, ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import PublicTournament from '../common/PublicTournament.vue';
import { useParticipants } from '../common/useParticipants';
import type { AutoUploadVideo } from '../common/utils';

import Host from './Host.vue';
import Results from './Results.vue';

import BaseButton from '@/components/common/BaseButton.vue';
import BaseTable from '@/components/common/BaseTable.vue';
import { httpErrorNotification } from '@/components/Notifications';
import PlayerName from '@/components/PlayerName.vue';
import IconCopy from '@/components/widgets/IconCopy.vue';
import { createGeneralParticipant, deleteGeneralParticipant, fetchGeneralResults, registerGeneralIdentifier } from '@/services/tournamentService';
import { local, store } from '@/store';
import { LoginStatus } from '@/utils/common/structInterface';
import { globalNow, toISODateTimeString } from '@/utils/datetime';
import { getDocsUrl } from '@/utils/docs';
import { GeneralParticipant } from '@/utils/generalParticipant';
import { TournamentState } from '@/utils/ms_const';
import { Tournament } from '@/utils/tournaments';

const props = defineProps({ tournament: { type: Tournament, required: true } });
const tournament = shallowRef(props.tournament);
watch(() => props.tournament, (value) => {
    tournament.value = value;
});
const { participants, participant, index, state, loading, refresh, registered, deleted } = useParticipants(() => tournament.value, (row) => new GeneralParticipant(row), fetchGeneralResults);
const isHost = computed(() => store.login_status === LoginStatus.IsLogin && store.user.id === tournament.value.hostId);
const columns = computed(() => tournament.value.generalData?.row_type ?? []);
const canExport = computed(() => isHost.value && tournament.value.state === TournamentState.Normal && (tournament.value.live_update || state.value === TournamentState.Finished));
const registrationOpen = computed(() => state.value === TournamentState.Ongoing || (state.value === TournamentState.Preparing && tournament.value.generalData?.registration_mode === 'fixed'));
const identifierOpen = computed(() => tournament.value.allow_arbiter && participant.value !== null && participant.value.token !== '' && participant.value.end_time !== undefined && globalNow.value < participant.value.end_time);
const registering = ref(false);
const registeringIdentifier = ref(false);
const registrationDialog = ref(false);
const identifier = ref('');
const deleteTarget = shallowRef<GeneralParticipant | null>(null);
const deleting = ref(false);
const hostBlocked = ref(false);
const guideUrl = getDocsUrl('guide/general-tournament');
let generation = 0;
watch([() => props.tournament.id, () => store.user.id, () => store.login_status], () => {
    generation += 1;
    registrationDialog.value = false;
    deleteTarget.value = null;
    identifier.value = '';
});
function updated(value: Tournament) {
    tournament.value = value;
}
function displayTime(value: Date | undefined) {
    return value ? toISODateTimeString(value) : '';
}
function matchesFilter(video: AutoUploadVideo): boolean {
    const current = participant.value;
    if (current === null || current.token === '') return false;
    return video.stat.software === 'a' ? tournament.value.allow_arbiter && video.identifier !== '' && video.identifier === current.arbiter_identifier__identifier : video.tokens.includes(current.token);
}
async function register() {
    registering.value = true;
    const request = generation;
    try {
        const result = await createGeneralParticipant(tournament.value.id);
        if (request !== generation || tournament.value.state !== TournamentState.Normal) return;
        registered(new GeneralParticipant(result));
        registrationDialog.value = false;
    } catch (error) {
        httpErrorNotification(error);
    } finally {
        registering.value = false;
    }
}
async function registerIdentifier() {
    registeringIdentifier.value = true;
    const request = generation;
    try {
        const result = await registerGeneralIdentifier(tournament.value.id, identifier.value);
        if (request === generation && tournament.value.state === TournamentState.Normal) registered(new GeneralParticipant(result));
    } catch (error) {
        httpErrorNotification(error);
    } finally {
        registeringIdentifier.value = false;
    }
}
async function remove() {
    if (!deleteTarget.value || hostBlocked.value) return;
    deleting.value = true;
    try {
        const { id } = deleteTarget.value; await deleteGeneralParticipant(id); deleted(id); deleteTarget.value = null;
    } catch (error) {
        httpErrorNotification(error);
    } finally {
        deleting.value = false;
    }
}
const i18nMessages = {
    'zh-cn': { local: {
        register: '报名',
        guide: '参赛指南',
        window: '参赛时间区间',
        token: '比赛标识',
        arbiter: '注册 Arbiter 标识',
        confirmRegistration: '确认报名？自选时间形式的参赛窗口将立即开始。',
        confirmDelete: '确认删除此报名？选手之后可以按规则重新报名。',
    } },
    en: { local: {
        register: 'Register',
        guide: 'Participation guide',
        window: 'Participation window',
        token: 'Tournament token',
        arbiter: 'Register Arbiter identifier',
        confirmRegistration: 'Register now? A personal window starts immediately for window-based tournaments.',
        confirmDelete: 'Delete this registration? The player may register again while registration is open.',
    } },
    es: { local: {
        register: 'Inscribirse',
        guide: 'Guía de participación',
        window: 'Horario personal',
        token: 'Identificador del torneo',
        arbiter: 'Registrar identificador Arbiter',
        confirmRegistration: '¿Inscribirse? En torneos con horario personal, el tiempo comienza de inmediato.',
        confirmDelete: '¿Eliminar esta inscripción? El jugador podrá inscribirse de nuevo según las reglas.',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.general-rules {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
}
</style>
