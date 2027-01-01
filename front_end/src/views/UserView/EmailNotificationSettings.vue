<template>
    <section class="email-notifications">
        <h2 class="text text-large">
            {{ t('local.title') }}
        </h2>
        <label class="email-notifications__language">
            <span class="text-small">{{ t('local.language') }}</span>
            <select v-model="language" name="language" class="base-select base-select--small" :disabled="saving">
                <option v-for="item in emailNotificationLanguages" :key="item.lang" :value="item.lang">{{ item.text }}</option>
            </select>
        </label>
        <p class="text text-secondary text-small">
            {{ t('local.description') }}
        </p>
        <template v-for="group in notificationGroups" :key="group.title">
            <fieldset v-if="!group.staff || store.user.is_staff" :disabled="saving" class="email-notifications__options">
                <legend class="text text-secondary text-small">
                    {{ t(`local.${group.title}`) }}
                </legend>
                <div class="checkbox-group">
                    <label v-for="item in group.types" :key="item.type" class="checkbox">
                        <input v-model="selected[item.type]" class="checkbox-input" type="checkbox" :name="item.type">
                        <span>{{ t(`local.${item.type}`) }}</span>
                    </label>
                </div>
            </fieldset>
        </template>
        <BaseButton size="small" :loading="saving" :disabled="!hasChanges" @click="save">
            {{ t('button.save') }}
        </BaseButton>
    </section>
</template>

<script setup lang="ts">
import { isAxiosError } from 'axios';
import { computed, onScopeDispose, reactive, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import BaseButton from '@/components/common/BaseButton.vue';
import { actionSuccessNotification, baseErrorNotification } from '@/components/Notifications';
import { offlineLanguages as emailNotificationLanguages } from '@/i18n/language';
import { emailNotificationTypes, saveEmailNotifications } from '@/services/emailNotificationService';
import type { EmailNotificationType } from '@/services/emailNotificationService';
import { store } from '@/store';

const selected = reactive<Record<EmailNotificationType, boolean>>({
    staff_media_review: false,
    staff_video_frozen: false,
    staff_video_plain: false,
    staff_account_link_review: false,
    staff_identifier_unsafe: false,
    user_media_verified: false,
    user_media_rejected: false,
    user_video_frozen: false,
    user_video_unfrozen: false,
    user_tournament_awarded: false,
    user_player_verified: false,
    user_account_linked: false,
    staff_tournament_review: false,
    staff_tournament_cancelled: false,
    user_tournament_approved: false,
    user_tournament_cancelled: false,
});
const notificationGroups = [
    { title: 'personalNotifications', staff: false, types: emailNotificationTypes.filter((item) => !item.staff) },
    { title: 'staffNotifications', staff: true, types: emailNotificationTypes.filter((item) => item.staff) },
];
const saving = ref(false);
const language = ref(store.user.language);
let requestVersion = 0;
const changes = computed(() => emailNotificationTypes.filter(({ type, flag, staff }) => (!staff || store.user.is_staff) && selected[type] !== ((store.user.email_notification_mask & flag) !== 0)).map(({ type }) => ({ type, enabled: selected[type] })));
const hasChanges = computed(() => changes.value.length > 0 || language.value !== store.user.language);

watch([() => store.user.id, () => store.sessionRevision, () => store.user.email_notification_mask, () => store.user.language, () => store.user.is_staff], () => {
    requestVersion++;
    saving.value = false;
    language.value = store.user.language;
    for (const { type, flag } of emailNotificationTypes) selected[type] = (store.user.email_notification_mask & flag) !== 0;
}, { immediate: true, flush: 'sync' });

async function save(): Promise<void> {
    if (saving.value || !hasChanges.value) return;
    const version = ++requestVersion;
    const userId = store.user.id;
    const revision = store.sessionRevision;
    const isCurrent = () => version === requestVersion && userId === store.user.id && revision === store.sessionRevision;
    saving.value = true;
    try {
        const settings = await saveEmailNotifications({
            ...changes.value.length > 0 ? { changes: changes.value } : {},
            ...language.value !== store.user.language ? { language: language.value } : {},
        });
        if (!isCurrent()) return;
        Object.assign(store.user, settings);
        actionSuccessNotification();
    } catch (error) {
        if (!isCurrent()) return;
        baseErrorNotification(t('msg.actionFail'), t(isAxiosError(error) && error.response?.status === 409 ? 'local.emailRequired' : 'local.saveError'));
    } finally {
        if (isCurrent()) saving.value = false;
    }
}

onScopeDispose(() => {
    requestVersion++;
});

const i18nMessages = {
    'zh-cn': { local: {
        title: '邮件通知',
        language: '通知语言',
        description: '通知发送至账号邮箱。可能偶发漏发；待办请以网站为准。',
        staffNotifications: '管理员通知',
        personalNotifications: '个人通知',
        user_media_verified: '作品审核通过',
        user_media_rejected: '作品审核被拒',
        user_video_frozen: '录像被冻结',
        user_video_unfrozen: '录像已解冻',
        user_tournament_awarded: '参加的比赛公布结果',
        user_player_verified: '被玩家认证',
        user_account_linked: '账号关联成功',
        staff_media_review: '作品待审核',
        staff_video_frozen: '录像冻结',
        staff_video_plain: '录像需要审核',
        staff_account_link_review: '账号关联申请',
        staff_identifier_unsafe: '新标识自动审核未通过',
        staff_tournament_review: '新比赛申请',
        staff_tournament_cancelled: '比赛取消',
        user_tournament_approved: '主办的比赛审核通过',
        user_tournament_cancelled: '主办的比赛被取消',
        emailRequired: '当前账号没有可接收邮件的邮箱，无法开启通知。',
        saveError: '邮件通知设置保存失败，请稍后重试。',
    } },
    en: { local: {
        title: 'Email notifications',
        language: 'Notification language',
        description: 'Notifications go to your account email. Delivery may occasionally fail; check the website for pending items.',
        staffNotifications: 'Staff notifications',
        personalNotifications: 'Personal notifications',
        user_media_verified: 'Creation approved',
        user_media_rejected: 'Creation rejected',
        user_video_frozen: 'Replay frozen',
        user_video_unfrozen: 'Replay unfrozen',
        user_tournament_awarded: 'Results of tournaments you joined',
        user_player_verified: 'Verified by a player',
        user_account_linked: 'Account linked successfully',
        staff_media_review: 'Creation awaiting review',
        staff_video_frozen: 'Video frozen',
        staff_video_plain: 'Video awaiting review',
        staff_account_link_review: 'Account link requests',
        staff_identifier_unsafe: 'New identifier failed automatic review',
        staff_tournament_review: 'New tournament applications',
        staff_tournament_cancelled: 'Tournament cancellations',
        user_tournament_approved: 'Your hosted tournament approved',
        user_tournament_cancelled: 'Your hosted tournament cancelled',
        emailRequired: 'This account has no deliverable email address, so notifications cannot be enabled.',
        saveError: 'Could not save email notification settings. Please try again later.',
    } },
    es: { local: {
        title: 'Notificaciones por correo',
        language: 'Idioma de las notificaciones',
        description: 'Las notificaciones se envían al correo de tu cuenta. Puede haber fallos ocasionales; consulta los pendientes en el sitio web.',
        staffNotifications: 'Notificaciones de administración',
        personalNotifications: 'Notificaciones personales',
        user_media_verified: 'Creación aprobada',
        user_media_rejected: 'Creación rechazada',
        user_video_frozen: 'Repetición congelada',
        user_video_unfrozen: 'Repetición descongelada',
        user_tournament_awarded: 'Resultados de torneos en los que participaste',
        user_player_verified: 'Verificado por un jugador',
        user_account_linked: 'Cuenta vinculada correctamente',
        staff_media_review: 'Creación pendiente de revisión',
        staff_video_frozen: 'Vídeo congelado',
        staff_video_plain: 'Vídeo pendiente de revisión',
        staff_account_link_review: 'Solicitudes de vinculación de cuentas',
        staff_identifier_unsafe: 'Nuevo identificador rechazado en la revisión automática',
        staff_tournament_review: 'Nuevas solicitudes de torneos',
        staff_tournament_cancelled: 'Cancelaciones de torneos',
        user_tournament_approved: 'Tu torneo organizado ha sido aprobado',
        user_tournament_cancelled: 'Tu torneo organizado ha sido cancelado',
        emailRequired: 'Esta cuenta no tiene un correo válido para recibir notificaciones.',
        saveError: 'No se pudo guardar la configuración. Inténtalo de nuevo más tarde.',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.email-notifications {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 8px;
}

.email-notifications__options {
    align-self: stretch;
    min-width: 0;
    margin: 0;
    border: 1px solid var(--ui-border-color);
    padding: 4px 8px 8px;
}

.email-notifications__language {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
}
</style>
