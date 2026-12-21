<template>
    <span>
        <a class="link text" :href="gscGuideUrl" target="_blank" rel="noopener noreferrer">
            {{ t('gsc.identifierGuide.guideLink') }}
        </a>
        <div v-if="!participant">
            <BaseButton :disabled="!store.canSubmitReplays" :loading="registeringParticipant" @click="registerParticipant">
                {{ t('button.register') }}
            </BaseButton>
            <span v-if="!store.canSubmitReplays" class="text-danger">
                {{ t('msg.identityAccessRequired') }}
            </span>
        </div>
        <div v-else-if="token === ''">
            {{ t('local.registeredPreparing') }}
        </div>
        <div v-else>
            {{ t('gsc.identifierGuide.token') }}
            <span class="ttfamily">{{ token }}</span>
            <IconCopy :text="token" />
            <a class="link text" :href="tokenGuideUrl" target="_blank" rel="noopener noreferrer">
                {{ t('gsc.identifierGuide.tokenGuideLink') }}
            </a>
            <label class="switch" data-cy="minigsc-publicize">
                <span>{{ t('minigsc.publicize') }}</span>
                <input v-model="publicizeResult" class="switch-input" type="checkbox" role="switch" :disabled="loadingPublicize" @change="onPublicizeChange">
                <span class="switch-track" aria-hidden="true" />
            </label>
            <div class="text-secondary">
                {{ t('minigsc.publicizeHint') }}
            </div>
            <div v-if="identifier === ''">
                <ElInput v-model="newIdentifier" :placeholder="t('prop.identifier')" style="width: 260px" />
                <BaseButton :loading="registeringIdentifier" @click="registerIdentifier">
                    {{ t('button.register') }}
                </BaseButton>
                <span v-if="errorText !== ''" class="text-danger">
                    {{ errorText }}
                </span>
            </div>
            <div v-else>
                {{ t('gsc.identifierGuide.identifier') }}
                <span class="ttfamily">{{ identifier }}</span>
                <IconCopy :text="identifier" />
            </div>
        </div>
    </span>
</template>

<script setup lang="ts">
import '@/styles/link.css';
import '@/styles/switch.css';
import { ElInput } from 'element-plus';
import { ref, watch } from 'vue';
import type { PropType } from 'vue';
import { useI18n } from 'vue-i18n';

import BaseButton from '@/components/common/BaseButton.vue';
import { httpErrorNotification, successNotification, unknownErrorNotification } from '@/components/Notifications';
import IconCopy from '@/components/widgets/IconCopy.vue';
import { fetchMiniGSCPublicize, setMiniGSCPublicize } from '@/services/tournamentService';
import { store } from '@/store';
import useCurrentInstance from '@/utils/common/useCurrentInstance';
import { getDocsUrl } from '@/utils/docs';
import type { TournamentParticipant } from '@/utils/tournaments';

const props = defineProps({
    order: { type: Number, default: 0 },
    token: { type: String, default: '' },
    tournamentId: { type: Number, default: 0 },
});
const emit = defineEmits<{
    refresh: [];
}>();

const identifier = defineModel('identifier', { type: String, default: '' });
const participant = defineModel('participant', { type: Object as PropType<TournamentParticipant | null>, default: null });

const { proxy } = useCurrentInstance();

const errorText = ref<string>('');
const newIdentifier = ref<string>('');
const registeringParticipant = ref(false);
const registeringIdentifier = ref(false);
const publicizeResult = ref(false);
const loadingPublicize = ref(false);

const gscGuideUrl = getDocsUrl('guide/gsc');
const tokenGuideUrl = getDocsUrl('guide/identifier#tournament-token');

watch([() => props.tournamentId, () => participant.value?.id], async () => {
    if (!props.tournamentId || !participant.value) return;
    loadingPublicize.value = true;
    try {
        const rows = await fetchMiniGSCPublicize(props.tournamentId);
        publicizeResult.value = rows.find((row) => row.user_id === store.user.id)?.publicize_result ?? false;
    } catch (error) {
        httpErrorNotification(error);
    } finally {
        loadingPublicize.value = false;
    }
}, { immediate: true });

async function onPublicizeChange() {
    if (!props.tournamentId) return;
    const next = publicizeResult.value;
    try {
        await setMiniGSCPublicize(props.tournamentId, next);
    } catch (error) {
        publicizeResult.value = !next;
        httpErrorNotification(error);
    }
}

async function registerParticipant() {
    registeringParticipant.value = true;
    await proxy.$axios.post('/api/tournament/minigsc/participant', {
        order: props.order,
    }).then((response) => {
        successNotification(response);
        emit('refresh');
    }).catch(httpErrorNotification);
    registeringParticipant.value = false;
}

async function registerIdentifier() {
    if (!props.token) return;
    registeringIdentifier.value = true;
    await proxy.$axios.post('/api/tournament/minigsc/participant/identifier', {
        identifier: newIdentifier.value,
        order: props.order,
    }).then((response) => {
        const { data } = response;
        switch (data.type) {
            case 'success':
                successNotification(response);
                identifier.value = newIdentifier.value;
                newIdentifier.value = '';
                emit('refresh');
                break;
            case 'error':
                switch (data.category) {
                    case 'suffix': errorText.value = t('msg.identifierIncorrectSuffix'); break;
                    case 'collision': errorText.value = t('msg.identifierOccupied'); break;
                    case 'invalid': errorText.value = t('msg.identifierIllegal'); break;
                    default: unknownErrorNotification(response);
                }
                break;
            default:
                unknownErrorNotification(response);
        }
    }).catch(httpErrorNotification);
    registeringIdentifier.value = false;
}

const i18nMessages = {
    'zh-cn': { local: {
        registeredPreparing: '已报名，比赛开始后公布比赛标识并开放 Arbiter 标识注册。',
    } },
    en: { local: {
        registeredPreparing: 'Registered. The tournament token and Arbiter identifier registration will be available when the tournament starts.',
    } },
    es: { local: {
        registeredPreparing: 'Registrado. El token del torneo y el identificador del árbitro estarán disponibles cuando comience el torneo.',
    } },
};

const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.ttfamily {
    font-family: 'Courier New', Courier, monospace;
}
</style>
