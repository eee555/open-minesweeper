<template>
    {{ t('prop.tournamentId') }}
    &nbsp;
    <ElInputNumber v-model="tournamentId" :min="0" :controls="false" data-cy="tournament-query-id" />
    &nbsp;
    <BaseButton data-cy="tournament-query" @click="refreshTournamentInfo">
        {{ t('button.query') }}
    </BaseButton>
    <br>
    <template v-if="tournament">
        {{ t('prop.status') }}
        &nbsp;
        <TournamentStateIcon :state="tournament.getDisplayState(globalNow)" />
        <br>
        {{ t('prop.start_time') }}
        &nbsp;
        {{ tournament.startDate }}
        <br>
        {{ t('prop.end_time') }}
        &nbsp;
        {{ tournament.endDate }}
        <br>
        {{ t('local.weight') }}
        <ElInputNumber v-model="weight" :min="0" :max="4294967295" :controls="false" />
        <BaseButton @click="setWeight">
            {{ t('button.save') }}
        </BaseButton>
        <span v-if="weightTask">{{ weightTask.id }}: {{ weightTask.status }}</span>
        <br>
        {{ t('local.review') }}
        <BaseButton class="square-button" type="success" size="small" :aria-label="t('button.approve')" :disabled="!tournament.canValidate" @click="validateTournament(true)">
            <BaseIconTick />
        </BaseButton>
        <BaseButton class="square-button" type="danger" size="small" :aria-label="t('button.revokeApproval')" :disabled="!tournament.canInvalidate" @click="validateTournament(false)">
            <BaseIconClose />
        </BaseButton>
        <br>
        {{ t('prop.name') }}
        <VCodeBlock v-if="tournament" :code="JSON.stringify(tournament.name)" lang="json" />
        {{ t('prop.description') }}
        <VCodeBlock v-if="tournament.description" :code="JSON.stringify(tournament.description)" lang="json" />
    </template>
</template>

<script setup lang="ts">
import { ElInputNumber } from 'element-plus';
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';

import BaseButton from '@/components/common/BaseButton.vue';
import VCodeBlock from '@/components/common/BaseCodeBlock.vue';
import { BaseIconClose, BaseIconTick } from '@/components/common/icon';
import { httpErrorNotification, successNotification } from '@/components/Notifications';
import TournamentStateIcon from '@/components/widgets/TournamentStateIcon.vue';
import type { TournamentTask } from '@/services/tournamentService';
import useCurrentInstance from '@/utils/common/useCurrentInstance';
import { globalNow } from '@/utils/datetime';
import { Tournament } from '@/utils/tournaments';
import type { TournamentInfo } from '@/utils/tournaments';

const { proxy } = useCurrentInstance();

const tournamentId = ref<number>(0);
const tournament = ref<Tournament | null>(null);
const weight = ref(0);
const weightTask = ref<TournamentTask>();

function refreshTournamentInfo() {
    if (!tournamentId.value) {
        tournament.value = null;
        return;
    }
    proxy.$axios.get<TournamentInfo>('/api/tournament/get', { params: { tournament_id: tournamentId.value } }).then(({ data }) => {
        tournament.value = new Tournament(data);
        weight.value = tournament.value.weight;
    }).catch((e: unknown) => {
        tournament.value = null;
        httpErrorNotification(e);
    });
}

async function setWeight() {
    if (!tournament.value) return;
    try {
        const { data } = await proxy.$axios.post<TournamentInfo | TournamentTask>('/api/tournament/set_staff', { tournament_id: tournament.value.id, weight: weight.value });
        if (isTaskResponse(data)) weightTask.value = data;
        else tournament.value = new Tournament(data);
        refreshTournamentInfo();
    } catch (error) {
        httpErrorNotification(error);
    }
}

function isTaskResponse(data: TournamentInfo | TournamentTask): data is TournamentTask {
    return typeof data.id === 'string';
}

function validateTournament(valid: boolean) {
    if (!tournamentId.value) return;
    proxy.$axios.post('/api/tournament/validate', {
        id: tournamentId.value,
        valid: valid,
    }).then((response) => {
        refreshTournamentInfo();
        successNotification(response);
    }).catch(httpErrorNotification);
}

const i18nMessages = {
    'zh-cn': { local: {
        review: '审核',
        weight: '积分权重',
    } },
    en: { local: {
        review: 'Review',
        weight: 'Point weight',
    } },
    es: { local: {
        review: 'Revisión',
        weight: 'Peso de puntos',
    } },
};

const { t } = useI18n({ messages: i18nMessages });
</script>
