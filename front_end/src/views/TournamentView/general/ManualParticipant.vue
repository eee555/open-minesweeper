<template>
    <details class="general-edit-rules" data-cy="manual-participant-info">
        <summary>{{ t('local.addRules') }}</summary>
        <p>{{ t('local.purpose') }}</p>
        <p>{{ t('local.availability') }}</p>
        <dl class="descriptions">
            <div class="description-item description-wide">
                <dt>{{ t('local.siteUser') }}</dt><dd>{{ t('local.siteUserDescription') }}</dd>
            </div>
            <div class="description-item description-wide">
                <dt>{{ t('local.external') }}</dt><dd>{{ t('local.externalDescription') }}</dd>
            </div>
        </dl>
        <p>{{ t('local.windowRules') }}</p>
        <p>{{ t('local.identityRules') }}</p>
        <p>{{ t('local.resultsSeparate') }}</p>
    </details>
    <form data-cy="general-manual-participant" @submit.prevent="addParticipant">
        <fieldset :disabled="disabled || adding" class="manual-participant-form">
            <label class="checkbox"><input v-model="external" class="checkbox-input" type="checkbox" data-cy="external"><span>{{ t('local.external') }}</span></label>
            <label v-if="external">{{ t('prop.name') }}<input v-model="displayName" class="base-input" data-cy="display-name" required></label>
            <label v-else>User ID<input v-model.number="userId" class="base-input" type="number" min="1" data-cy="user-id" required></label>
            <label data-cy="start-time">{{ t('prop.start_time') }}<ElDatePicker v-model="start" type="datetime" :disabled="disabled || adding" /></label>
            <label data-cy="end-time">{{ t('prop.end_time') }}<ElDatePicker v-model="end" type="datetime" :disabled="disabled || adding" /></label>
            <label>{{ t('local.token') }}<input v-model="token" class="base-input" data-cy="token" required></label>
            <BaseButton native-type="submit" :disabled="disabled || !start || !end" :loading="adding">
                {{ t('local.addParticipant') }}
            </BaseButton>
        </fieldset>
    </form>
</template>

<script setup lang="ts">
import './edit-rules.css';
import '@/styles/descriptions.css';
import { ElDatePicker } from 'element-plus';
import { onScopeDispose, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import BaseButton from '@/components/common/BaseButton.vue';
import { httpErrorNotification } from '@/components/Notifications';
import { createGeneralManualParticipant } from '@/services/tournamentService';
import { store } from '@/store';
import type { TournamentParticipant } from '@/utils/tournaments';

const props = defineProps({ tournamentId: { type: Number, required: true }, disabled: { type: Boolean, default: false } });
const emit = defineEmits<{ participant: [participant: TournamentParticipant] }>();
const external = ref(false);
const userId = ref<number>();
const displayName = ref('');
const start = ref<Date | null>(null);
const end = ref<Date | null>(null);
const token = ref('');
const adding = ref(false);
let generation = 0;

async function addParticipant() {
    if (props.disabled || adding.value || !start.value || !end.value) return;
    adding.value = true;
    const request = generation;
    try {
        const participant = await createGeneralManualParticipant(props.tournamentId, { user_id: external.value ? null : userId.value ?? 0, ...external.value ? { display_name: displayName.value } : {}, start_time: start.value.toISOString(), end_time: end.value.toISOString(), token: token.value });
        if (request === generation) emit('participant', participant);
    } catch (error) {
        if (request === generation) httpErrorNotification(error);
    } finally {
        if (request === generation) adding.value = false;
    }
}
watch([() => props.tournamentId, () => store.user.id, () => store.login_status], () => {
    generation += 1;
    external.value = false;
    userId.value = undefined;
    displayName.value = '';
    start.value = null;
    end.value = null;
    token.value = '';
    adding.value = false;
});
onScopeDispose(() => {
    generation += 1;
});
const i18nMessages = {
    'zh-cn': { local: {
        addRules: '手动参赛者的添加规则',
        windowRules: '个人开始时间必须早于结束时间，且整个个人窗口必须位于整场窗口内；比赛标识由主办方提供。',
        identityRules: '同一用户 ID 或站外姓名重复添加时返回已有记录，不覆盖原窗口、标识或成绩。站外姓名区分大小写，且不能有首尾空白。',
        addParticipant: '手动添加参赛者',
        purpose: '用于补充其他平台或途径的参赛记录，或补录已结束比赛的历史数据。',
        availability: '仅限整场比赛结束后、颁奖前，比赛取消后不再开放；颁奖任务等待或运行时暂停添加。',
        siteUser: '站内参赛者',
        siteUserDescription: '已有本站账号，以用户 ID 关联；颁奖积分计入该账号。',
        externalDescription: '没有本站账号，以本场唯一姓名识别；参与排名和积分份额分配，但不计入账号积分。',
        resultsSeparate: '此处只添加参赛记录，成绩需在“结果展示”中另行保存。',
        external: '站外选手',
        token: '比赛标识',
    } },
    en: { local: {
        addRules: 'Manual participant rules',
        windowRules: 'Personal start must precede end, and the entire personal window must lie within the tournament window. The host supplies the token.',
        identityRules: 'Adding the same user ID or external name returns the existing record without replacing its window, token or results. External names are case-sensitive and cannot have leading or trailing whitespace.',
        addParticipant: 'Add manual participant',
        purpose: 'For participants who entered through other platforms or channels, or whose records are being added for a past tournament.',
        availability: 'Available only after the whole tournament ends and before awards, with no award task queued or running. Cancelled tournaments are closed to additions.',
        siteUser: 'Site user',
        siteUserDescription: 'Has an account on this website, linked by user ID. Awarded points are credited to that account.',
        externalDescription: 'Has no account on this website, identified by a name unique within this tournament. Included in the standings and point shares, but receives no account credit.',
        resultsSeparate: 'Adding a manual participant does not save results; results are saved separately under Result display.',
        external: 'External player',
        token: 'Tournament token',
    } },
    es: { local: {
        addRules: 'Reglas para añadir participantes manuales',
        windowRules: 'El inicio personal debe ser anterior al final y todo el horario personal debe estar dentro del torneo. El organizador proporciona el identificador.',
        identityRules: 'Repetir un ID o nombre externo devuelve el registro existente sin cambiar horario, identificador ni resultados. Los nombres externos distinguen mayúsculas y no permiten espacios al principio ni al final.',
        addParticipant: 'Añadir participante manual',
        purpose: 'Para participantes inscritos mediante otras plataformas o vías, o para incorporar registros de torneos pasados.',
        availability: 'Disponible solo al terminar todo el torneo y antes de premiar, sin tareas de premios en espera o en ejecución. No se admiten altas en torneos cancelados.',
        siteUser: 'Usuario del sitio',
        siteUserDescription: 'Tiene una cuenta en este sitio, vinculada por su ID. Los puntos se abonan a esa cuenta.',
        externalDescription: 'No tiene cuenta en este sitio y se identifica mediante un nombre único en el torneo. Ocupa un puesto y una parte del reparto de puntos, pero no recibe puntos en una cuenta.',
        resultsSeparate: 'Añadir un participante manual no guarda resultados; se guardan por separado en Visualización de resultados.',
        external: 'Jugador externo',
        token: 'Identificador del torneo',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.manual-participant-form {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: center;
    margin: 0.75rem 0;
    border: 0;
    padding: 0;
    min-width: 0;
}
label:not(.checkbox) {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: center;
}
</style>
