<template>
    <header class="profile-header">
        <div>
            <slot name="heading" />
        </div>
        <div class="profile-actions">
            <BaseButton type="primary" :loading="updating" data-cy="save-profile" @click="updateProfile">
                {{ t('button.save') }}
            </BaseButton>
            <BaseButton type="info" :disabled="updating" @click="refresh">
                {{ t('button.cancel') }}
            </BaseButton>
        </div>
    </header>
    <!-- 真实姓名 -->
    <div class="input-label" data-cy="real-name-section">
        <div class="realname-heading text-large">
            <span :title="user.verified ? t('local.realnameTooltip') : `${t('local.realnameTooltip')} ${t('local.privacyAuthorization')}`">{{ t('local.realname') }}</span>
            <label v-if="canChoosePrivacy" class="name-privacy text-small" :title="`${user.isAnonymous ? t('local.privacySaveWithName') : t('local.privacyAutoSave')} ${t('local.privacyScope')}`">
                <input v-model="hideRealname" type="checkbox" :disabled="updating" data-cy="hide-realname-toggle" @change="onPrivacyChange">
                {{ user.isAnonymous ? t('local.hideWithName') : t('local.hideRealname') }}
            </label>
            <span v-show="canChoosePrivacy && (updating || privacySaved)" class="text-small" role="status" aria-live="polite" data-cy="privacy-save-status" :class="{ 'text-success': privacySaved }">
                <template v-if="updating">{{ t('local.privacySaving') }}</template>
                <template v-else-if="privacySaved">{{ t('local.privacySaved') }}</template>
            </span>
        </div>
        <p v-if="privacyError" class="text-danger text-small" role="alert">
            {{ privacyError }}
        </p>
    </div>

    <!-- 母语名 -->
    <div class="input-label">
        <div>{{ t('local.localname') }}</div>
        <div class="text-small">
            {{ t('local.localnameTooltip') }}
        </div>
    </div>
    <div>
        <div v-if="formStatus.realname.status === 'error'" class="text-danger text-small">
            {{ formStatus.realname.errorMsg }}
        </div>
        <div v-else-if="formStatus.realname.status === 'success'" class="text-small text-success">
            {{ t('local.updateSuccess') }}
        </div>
        <ElInput
            v-model="formStatus.realname.new" minlength="2"
            maxlength="100" show-word-limit :disabled="!user.isAnonymous" data-cy="name-realname"
        />
    </div>

    <!-- 英文姓名 -->
    <div class="input-label">
        <div>{{ t('local.englishName') }}</div>
        <div class="text-small">
            {{ t('local.englishNameTooltip') }}
        </div>
    </div>
    <div>
        <div v-if="formStatus.firstname.status === 'error'" class="text-danger text-small">
            {{ formStatus.firstname.errorMsg }}
        </div>
        <div v-else-if="formStatus.firstname.status === 'success'" class="text-small text-success">
            {{ t('local.updateSuccess') }}
        </div>
        <ElInput v-model="formStatus.firstname.new" :placeholder="t('local.firstname')" minlength="1" maxlength="255" show-word-limit :disabled="user.firstname !== ''" data-cy="name-firstname" />
        <div v-if="formStatus.lastname.status === 'error'" class="text-danger text-small">
            {{ formStatus.lastname.errorMsg }}
        </div>
        <div v-else-if="formStatus.lastname.status === 'success'" class="text-small text-success">
            {{ t('local.updateSuccess') }}
        </div>
        <ElInput v-model="formStatus.lastname.new" :placeholder="t('local.lastname')" minlength="1" maxlength="255" show-word-limit :disabled="user.lastname !== ''" data-cy="name-lastname" />
    </div>

    <!-- 个性签名 -->
    <div class="input-label">
        <div class="text-large">
            {{ t('local.signature') }}
        </div>
        <div class="text-small">
            {{ t('local.signatureTooltip', { left: user.newSignatureBudget(new Date(Date.now())), next: toISODateTimeString(user.nextSignatureAvailable) }) }}
        </div>
        <div v-if="qualificationStatus === 'ready' && expTimeMs >= 200000" class="text-small text-warning">
            {{ t('local.tooltipExpTime') }}
        </div>
    </div>
    <div>
        <div v-if="formStatus.signature.status === 'error'" class="text-danger text-small">
            {{ formStatus.signature.errorMsg }}
        </div>
        <div v-else-if="formStatus.signature.status === 'success'" class="text-small text-success">
            {{ t('local.updateSuccess') }}
        </div>
        <ElInput
            v-model="formStatus.signature.new" minlength="0"
            maxlength="4095" type="textarea" :rows="8" show-word-limit
            :disabled="signatureDisabled"
        />
    </div>
</template>

<script setup lang="ts">
import { isAxiosError } from 'axios';
import { ElInput } from 'element-plus';
import { computed, ref, watch } from 'vue';
import type { PropType } from 'vue';
import { useI18n } from 'vue-i18n';

import BaseButton from '@/components/common/BaseButton.vue';
import { httpErrorNotification } from '@/components/Notifications';
import { invalidateUserInfo } from '@/services/userService';
import type { EnumMap } from '@/utils';
import { createEnumMap } from '@/utils';
import useCurrentInstance from '@/utils/common/useCurrentInstance';
import { globalNow, toISODateTimeString } from '@/utils/datetime';
import { hasRealname, HIDDEN_NAME, UserProfile } from '@/utils/userprofile';

const props = defineProps({
    expTimeMs: { type: Number, default: 999999 },
    qualificationStatus: { type: String as PropType<'idle' | 'loading' | 'ready' | 'error'>, default: 'ready' },
});

defineSlots<{ heading?: () => unknown }>();

const { proxy } = useCurrentInstance();

const UpdateProfileFields = ['realname', 'firstname', 'lastname', 'signature'] as const;
type UpdateProfileField = typeof UpdateProfileFields[number];
interface formStatusSingle {
    new: string;
    status: '' | 'success' | 'error';
    errorMsg: string;
}

const user = defineModel('user', { type: Object as PropType<UserProfile>, default: () => new UserProfile() });

const updating = ref(false);
const hideRealname = ref(false);
const privacyError = ref('');
const privacySaved = ref(false);

const defaultFormStatus: formStatusSingle = {
    new: '',
    status: '',
    errorMsg: '',
};

const formStatus = ref<EnumMap<UpdateProfileField, formStatusSingle>>(
    createEnumMap(UpdateProfileFields, defaultFormStatus),
);

function refresh() {
    hideRealname.value = !user.value.isAnonymous && user.value.hide_realname;
    privacyError.value = '';
    privacySaved.value = false;
    for (const field of UpdateProfileFields) {
        formStatus.value[field].new = user.value[field];
        formStatus.value[field].status = '';
        formStatus.value[field].errorMsg = '';
    }
}

watch(user, refresh, { immediate: true });
const canChoosePrivacy = computed(() => user.value.verified && hasRealname(formStatus.value.realname.new) && formStatus.value.realname.new.trim() !== HIDDEN_NAME);

const signatureDisabled = computed(() => props.qualificationStatus !== 'ready' || user.value.nextSignatureAvailable > globalNow.value || props.expTimeMs >= 200000);

type UpdateProfileResponseSingle = null
    | { type: 'success' }
    | { type: 'error'; object: string; category: string };

function processUpdateResponse(field: UpdateProfileField, data: UpdateProfileResponseSingle) {
    if (data === null) {
        formStatus.value[field].status = '';
        formStatus.value[field].errorMsg = '';
    } else if (data.type === 'success') {
        formStatus.value[field].status = 'success';
        formStatus.value[field].errorMsg = '';
        user.value[field] = formStatus.value[field].new;
        if (field === 'signature') {
            user.value.left_signature_n -= 1;
            user.value.last_change_signature = new Date(Date.now());
        }
    } else {
        formStatus.value[field].status = 'error';
        formStatus.value[field].errorMsg = t(data.object === 'name' && data.category === 'reserved' ? 'msg.reservedName' : `local.error.${data.object}.${data.category}`);
    }
}

async function onPrivacyChange() {
    privacySaved.value = false;
    if (user.value.isAnonymous || updating.value) return;
    const owner = user.value;
    const requestedHide = hideRealname.value;
    privacyError.value = '';
    updating.value = true;
    const params = new FormData();
    params.append('hide_realname', String(requestedHide));
    try {
        const { data } = await proxy.$axios.post<{ hide_realname: boolean }>('/api/userprofile/name-privacy', params);
        await invalidateUserInfo(owner.id);
        if (user.value !== owner) return;
        owner.hide_realname = data.hide_realname;
        hideRealname.value = data.hide_realname;
        privacySaved.value = true;
    } catch (error) {
        if (user.value !== owner) return;
        hideRealname.value = !owner.isAnonymous && owner.hide_realname;
        if (isAxiosError<{ object: string; category: string }>(error) && error.response?.data.object === 'privacy') {
            privacyError.value = t(`local.error.privacy.${error.response.data.category}`);
        } else {
            httpErrorNotification(error);
        }
    } finally {
        updating.value = false;
    }
}

async function updateProfile() {
    if (updating.value) return;
    privacyError.value = '';
    privacySaved.value = false;
    let invalid = false;
    for (const field of ['realname', 'firstname', 'lastname'] as const) {
        if (formStatus.value[field].new.trim() === HIDDEN_NAME) {
            formStatus.value[field].status = 'error';
            formStatus.value[field].errorMsg = t('msg.reservedName');
            invalid = true;
        }
    }
    if (invalid) return;
    for (const field of UpdateProfileFields) {
        formStatus.value[field].status = '';
        formStatus.value[field].errorMsg = '';
    }
    updating.value = true;
    const owner = user.value;
    const requestedHide = hideRealname.value;
    const params = new FormData();
    for (const field of UpdateProfileFields) {
        if (formStatus.value[field].new !== user.value[field]) {
            params.append(field, formStatus.value[field].new);
        }
    }
    if (canChoosePrivacy.value && requestedHide !== user.value.hide_realname) params.append('hide_realname', String(requestedHide));

    if (params.keys().next().done !== true) {
        await proxy.$axios.post(
            '/api/userprofile/update_profile',
            params,
        ).then(async (response) => {
            const data = response.data as EnumMap<UpdateProfileField, UpdateProfileResponseSingle> & { hide_realname?: UpdateProfileResponseSingle };
            if ([...UpdateProfileFields, 'hide_realname' as const].some((field) => data[field]?.type === 'success')) await invalidateUserInfo(owner.id);
            if (user.value !== owner) return;
            for (const field of UpdateProfileFields) {
                processUpdateResponse(field, data[field]);
            }
            if (data.hide_realname?.type === 'error') privacyError.value = t(data.hide_realname.object === 'name' && data.hide_realname.category === 'reserved' ? 'msg.reservedName' : `local.error.${data.hide_realname.object}.${data.hide_realname.category}`);
            if (data.hide_realname?.type === 'success') {
                owner.hide_realname = requestedHide;
                privacySaved.value = true;
            }
            hideRealname.value = !owner.isAnonymous && owner.hide_realname;
        }).catch((error: unknown) => {
            if (user.value === owner) hideRealname.value = !owner.isAnonymous && owner.hide_realname;
            httpErrorNotification(error);
        });
    }
    updating.value = false;
}

const i18nMessages = {
    'zh-cn': { local: {
        englishName: '英文姓名',
        englishNameTooltip: '用英文依次填写您的名和姓，让全世界的雷友认识您。',
        firstname: '名',
        lastname: '姓',
        localname: '本名',
        localnameTooltip: '使用您的本地语言填写完整姓名。这是上传录像所必需的信息。',
        realname: '真实姓名',
        realnameTooltip: '真实姓名一旦设置无法修改，请谨慎填写。如果有正当理由修改姓名，请联系管理员。',
        signature: '个性签名',
        tooltipExpTime: '高级sub200后才可以修改个性签名',
        updateSuccess: '修改成功',
        hideWithName: '同时隐藏实名',
        hideRealname: '隐藏实名',
        privacyAutoSave: '切换后自动保存，无需点击“保存”。',
        privacySaveWithName: '请点击“保存”，将实名和隐藏设置一起保存。',
        privacySaving: '正在保存…',
        privacySaved: '隐藏设置已保存',
        privacyAuthorization: '完成玩家认证后即可隐藏实名。',
        privacyScope: '仅隐藏本站姓名，账号关联姓名和原始录像不受影响。由于缓存的原因，隐藏可能不会立刻生效。',
        signatureTooltip: ({ named }: { named: { (key: 'left'): number; (key: 'next'): string } }) => {
            if (named('left') > 0) {
                return `您每月可获得一次签名修改次数。当前剩余${named('left')}次。`;
            } else {
                return `您每月可获得一次签名修改次数。当前没有修改次数。下次可修改：${named('next')}`;
            }
        },
        error: {
            name: { exist: '姓名已经设置，请联系管理员修改' },
            database: { validation: '姓名格式不符合要求' },
            privacy: { realname_required: '请先填写有效实名', not_authorized: '尚未获得隐藏实名资格' },
            censorship: {
                unknown: '机器审核发生未知错误，请联系管理员',
                illegal: '未通过机器审核，请更换内容或联系管理员进行人工审核',
            },
        },
    } },
    en: { local: {
        englishName: 'International Name',
        englishNameTooltip: 'Fill in your given name and family name in English to let minesweepers around the world know you.',
        firstname: 'Given Name',
        lastname: 'Family Name',
        localname: 'Local Name',
        localnameTooltip: 'Fill in your full name in your local language. This field is required to upload videos.',
        realname: 'Real Name',
        realnameTooltip: 'Your real name cannot be changed once set. If you have a legitimate reason to change your name, please contact a moderator.',
        signature: 'Signature',
        tooltipExpTime: 'Achieve expert sub200 to change signature',
        updateSuccess: 'Update successful',
        hideWithName: 'Hide my real name when saving',
        hideRealname: 'Hide my real name',
        privacyAutoSave: 'Changes save automatically. No need to click Save.',
        privacySaveWithName: 'Click Save to save your real name and privacy setting together.',
        privacySaving: 'Saving…',
        privacySaved: 'Name privacy saved',
        privacyAuthorization: 'Player verification is required to hide your real name.',
        privacyScope: 'Hides site profile names. Linked account names and original replays are unaffected. Due to caching, name hiding may not take effect immediately.',
        signatureTooltip: ({ named }: { named: { (key: 'left'): number; (key: 'next'): string } }) => {
            if (named('left') > 0) {
                return `You gain one chance to modify your signature each month. You have ${named('left')} chances remaining.`;
            } else {
                return `You gain one chance to modify your signature each month. You have no chance remaining. Next available on: ${named('next')}`;
            }
        },
        error: {
            name: { exist: 'This name is already set. Contact an administrator to change it' },
            database: { validation: 'Invalid name format' },
            privacy: { realname_required: 'Enter a valid real name first', not_authorized: 'You are not authorized to hide your real name' },
            censorship: {
                unknown: 'Unknown error occurred in censorship. Please contact a moderator',
                illegal: 'The content is blocked by censorship. Please change the text or contact a moderator for manual review',
            },
        },
    } },
    es: { local: {
        englishName: 'Nombre internacional',
        englishNameTooltip: 'Rellene su nombre dado y apellido en inglés para que los jugadores de Buscaminas del mundo entero te conozcan.',
        firstname: 'Nombre dado',
        lastname: 'Apellido',
        localname: 'Nombre local',
        localnameTooltip: 'Rellene su nombre completo en su idioma local. Este campo es obligatorio para subir videos.',
        realname: 'Nombre real',
        realnameTooltip: 'Su nombre real no puede cambiarse una vez establecido. Si tiene una razón legítima para cambiarlo, por favor contacte a un moderador.',
        signature: 'Firma',
        tooltipExpTime: 'Logra sub200 experto para cambiar la firma',
        updateSuccess: 'Actualización exitosa',
        hideWithName: 'Ocultar mi nombre real al guardar',
        hideRealname: 'Ocultar mi nombre real',
        privacyAutoSave: 'Los cambios se guardan automáticamente. No es necesario hacer clic en Guardar.',
        privacySaveWithName: 'Haz clic en Guardar para guardar tu nombre real y tus ajustes de privacidad juntos.',
        privacySaving: 'Guardando...',
        privacySaved: 'Nombre de privacidad guardado',
        privacyAuthorization: 'Se requiere verificación del jugador para ocultar tu nombre real.',
        privacyScope: 'Oculta los nombres del perfil del sitio. Los nombres de las cuentas vinculadas y los replays originales no se ven afectados. Debido al caché, el ocultamiento del nombre puede no tener efecto inmediatamente.',
        signatureTooltip: ({ named }: { named: { (key: 'left'): number; (key: 'next'): string } }) => {
            if (named('left') > 0) {
                return `Cada mes puedes cambiar tu firma una vez más. Cambios disponibles: ${named('left')}.`;
            } else {
                return `Cada mes puedes cambiar tu firma una vez más. Has agotado los cambios. Próxima fecha disponible: ${named('next')}`;
            }
        },
        error: {
            name: { exist: 'Este nombre ya está establecido. Contacta a un administrador para cambiarlo' },
            database: { validation: 'Formato de nombre inválido' },
            privacy: { realname_required: 'Introduce un nombre real válido primero', not_authorized: 'No tienes autorización para ocultar tu nombre real' },
            censorship: {
                unknown: 'Ocurrió un error desconocido en la censura. Por favor, contacte a un moderador',
                illegal: 'El contenido está bloqueado por censura. Por favor, cambia el texto o contacta a un moderador para una revisión manual',
            },
        },
    } },
};

const { t } = useI18n({ messages: i18nMessages });
</script>

<style lang="less" scoped>
.profile-header,
.realname-heading {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.5rem;
}

.profile-actions {
    display: flex;
    gap: 0.5rem;
    margin-left: auto;
}

.input-label {
    margin-top: 0.75em;
    margin-bottom: 0.5em;
}

.name-privacy {
    display: inline-flex;
    align-items: center;
    gap: 0.25rem;
}
</style>
