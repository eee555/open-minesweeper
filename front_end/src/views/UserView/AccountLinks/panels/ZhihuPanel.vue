<template>
    <div class="account-panel">
        <div v-if="verified" class="account-sections">
            <dl class="descriptions descriptions-bordered">
                <div class="description-item">
                    <dt>ID</dt><dd>{{ info.id }}</dd>
                </div>
                <div class="description-item">
                    <dt>{{ t('local.name') }}</dt><dd>{{ info.name || info.id }}</dd>
                </div>
                <div class="description-item">
                    <dt>{{ t('prop.update_time') }}</dt><dd>{{ info.update_time === null ? '--' : toISODateTimeString(info.update_time) }}</dd>
                </div>
                <div v-if="info.profile !== undefined" class="description-item">
                    <dt>{{ t('local.profile') }}</dt><dd><a :href="info.profile" target="_blank" rel="noopener noreferrer">{{ t('local.open') }}</a></dd>
                </div>
            </dl>
            <p v-if="info.update_time === null" class="text-secondary" data-cy="zhihu-profile-missing">
                {{ t('local.missing') }}
            </p>
            <BaseButton v-if="owner" :loading="loading" @click="refresh">
                {{ t('local.refresh') }}
            </BaseButton>
        </div>
        <UnverifiedNotice v-else />
    </div>
</template>

<script setup lang="ts">
import '@/styles/descriptions.css';

import { onBeforeUnmount, onDeactivated, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import UnverifiedNotice from '@/components/accountlinks/UnverifiedNotice.vue';
import BaseButton from '@/components/common/BaseButton.vue';
import { generalErrorNotification, httpErrorNotification } from '@/components/Notifications';
import { AccountLinkTaskError } from '@/services/accountLinkService';
import { refreshZhihuProfile } from '@/services/zhihuService';
import { AccountZhihu } from '@/utils/accountlinks';
import { toISODateTimeString } from '@/utils/datetime';

const props = defineProps({
    owner: { type: Boolean, default: false },
    verified: { type: Boolean, default: false },
    info: { type: AccountZhihu, default: () => new AccountZhihu() },
});
const emit = defineEmits<{ refresh: [] }>();
const loading = ref(false);
const controller = new AbortController();
const stopWaiting = () => {
    controller.abort();
};
onBeforeUnmount(stopWaiting);
onDeactivated(stopWaiting);

async function refresh() {
    if (loading.value || !props.owner || !props.verified || controller.signal.aborted) return;
    loading.value = true;
    try {
        await refreshZhihuProfile(props.info.id, controller.signal);
        if (!controller.signal.aborted) emit('refresh');
    } catch (error: unknown) {
        if (controller.signal.aborted) return;
        if (error instanceof AccountLinkTaskError) generalErrorNotification(error.object, error.category);
        else httpErrorNotification(error);
    } finally {
        if (!controller.signal.aborted) loading.value = false;
    }
}

const i18nMessages = {
    'zh-cn': { local: {
        name: '昵称',
        profile: '主页',
        open: '打开知乎主页',
        refresh: '更新知乎资料',
        missing: '已验证 ID，暂未取得公开资料。资料获取失败不影响关联。',
    } },
    en: { local: {
        name: 'Name',
        profile: 'Profile',
        open: 'Open Zhihu profile',
        refresh: 'Refresh Zhihu profile',
        missing: 'The ID is verified. Public profile details are not available yet; this does not affect the account link.',
    } },
    es: { local: {
        name: 'Nombre',
        profile: 'Perfil',
        open: 'Abrir perfil de Zhihu',
        refresh: 'Actualizar perfil de Zhihu',
        missing: 'El ID está verificado. Los datos públicos aún no están disponibles; esto no afecta al vínculo.',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>
