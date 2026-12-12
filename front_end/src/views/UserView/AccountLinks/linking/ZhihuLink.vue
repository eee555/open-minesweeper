<template>
    <form class="account-link-form" data-cy="account-link-form" @submit.prevent="submit">
        <div class="account-link-entry">
            <label>{{ t('local.id') }} <input v-model="identifier" class="account-input" type="text" maxlength="128" :spellcheck="false" :disabled="sending" :aria-label="t('local.id')"></label>
            <BaseButton native-type="submit" type="primary" :disabled="!valid" :loading="sending">
                {{ t('button.confirm') }}
            </BaseButton>
        </div>
        <p v-if="error" class="text-danger" role="alert">
            {{ error }}
        </p>
        <p>{{ t('local.verification') }}</p>
        <details class="account-guide" data-cy="zhihu-id-guide">
            <summary>{{ t('local.guide') }}</summary>
            <ol>
                <li>
                    <p>{{ t('local.homepage') }}</p>
                    <img :src="guide1" :alt="t('local.alt1')" loading="lazy">
                </li>
                <li>
                    <p>{{ t('local.replace') }}</p>
                    <p><code>https://www.zhihu.com/people/{url_token}</code><br><code>https://www.zhihu.com/api/v4/members/{url_token}</code></p>
                </li>
                <li>
                    <p>{{ t('local.copy') }}</p>
                    <img :src="guide2" :alt="t('local.alt2')" loading="lazy">
                </li>
                <li>{{ t('local.paste') }}</li>
            </ol>
            <p class="text-secondary">
                {{ t('local.example') }} {{ t('local.blocked') }}
            </p>
        </details>
    </form>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import guide1 from '@/assets/IdGuideZhihu1.png';
import guide2 from '@/assets/IdGuideZhihu2.png';
import BaseButton from '@/components/common/BaseButton.vue';
import { normalizeZhihuId } from '@/utils/accountlinks';

const props = defineProps({ sending: { type: Boolean, default: false }, error: { type: String, default: '' } });
const emit = defineEmits<{ submit: [] }>();
const identifier = defineModel({ type: String, required: true });
const valid = computed(() => normalizeZhihuId(identifier.value) !== undefined);

function submit() {
    const id = normalizeZhihuId(identifier.value);
    if (id === undefined || props.sending) return;
    identifier.value = id;
    emit('submit');
}

const i18nMessages = {
    'zh-cn': { local: {
        id: '知乎用户 ID（32 位十六进制）',
        verification: '提交后联系管理员审核。审核通过后，知乎 ID、昵称和可用主页链接将公开展示。',
        guide: '如何获取自己的知乎用户 ID',
        homepage: '打开自己的知乎个人主页，找到地址中的 /people/。后面的主页后缀（url_token）不是要提交的 ID。',
        replace: '将 /people/ 替换成 /api/v4/members/，保留自己的主页后缀，在新标签页打开下面格式的查询地址：',
        copy: '确认返回的昵称和主页后缀属于自己，复制顶层 id 的 32 位值，不复制引号，也不复制 url_token。',
        paste: '将 ID 粘贴到上方输入框，提交申请，等待人工审核。',
        example: '截图中的账号和 ID 仅为示例，请使用自己的主页和 ID。',
        blocked: '若知乎提示异常访问或要求登录，请在知乎官网处理后重试；仍无法取得时可请管理员协助。',
        alt1: '在知乎个人主页地址栏找到主页后缀',
        alt2: '打开知乎成员接口，复制箭头标出的 id 字段',
    } },
    en: { local: {
        id: 'Zhihu user ID (32 hexadecimal characters)',
        verification: 'After submitting, contact a moderator for verification. Your verified Zhihu ID, name and available profile link will be public.',
        guide: 'How to find your own Zhihu user ID',
        homepage: 'Open your own Zhihu profile and find /people/ in its address. The profile suffix (url_token) is not the ID to submit.',
        replace: 'Replace /people/ with /api/v4/members/, keep your own profile suffix, and open the query address in a new tab:',
        copy: 'Check that the name and profile suffix belong to you. Copy the 32-character value of the top-level id field, without quotes. Do not copy url_token.',
        paste: 'Paste the ID into the field above, submit your request and wait for manual verification.',
        example: 'The account and ID in the screenshots are examples. Use your own profile and ID.',
        blocked: 'If Zhihu blocks access or asks you to sign in, follow its instructions on the Zhihu website and retry. Ask a moderator for help if needed.',
        alt1: 'Locate the profile suffix in your Zhihu profile address',
        alt2: 'Open the Zhihu member endpoint and copy the id field indicated by the arrow',
    } },
    es: { local: {
        id: 'ID de usuario de Zhihu (32 caracteres hexadecimales)',
        verification: 'Tras enviar la solicitud, contacta con un moderador. El ID verificado, el nombre y el enlace disponible del perfil de Zhihu serán públicos.',
        guide: 'Cómo encontrar tu propio ID de usuario de Zhihu',
        homepage: 'Abre tu perfil de Zhihu y busca /people/ en la dirección. El sufijo del perfil (url_token) no es el ID que debes enviar.',
        replace: 'Sustituye /people/ por /api/v4/members/, conserva el sufijo de tu perfil y abre la dirección de consulta en una pestaña nueva:',
        copy: 'Comprueba que el nombre y el sufijo del perfil sean tuyos. Copia los 32 caracteres del campo id de primer nivel, sin comillas. No copies url_token.',
        paste: 'Pega el ID en el campo de arriba, envía la solicitud y espera la verificación manual.',
        example: 'La cuenta y el ID de las capturas son ejemplos. Usa tu propio perfil e ID.',
        blocked: 'Si Zhihu bloquea el acceso o pide iniciar sesión, sigue sus instrucciones en su web y vuelve a intentarlo. Si es necesario, pide ayuda a un moderador.',
        alt1: 'Encuentra el sufijo del perfil en la dirección de tu perfil de Zhihu',
        alt2: 'Abre el endpoint de miembros de Zhihu y copia el campo id señalado por la flecha',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
ol {
    padding-left: 1.5rem;
}

p {
    margin: 0.4rem 0;
}

img {
    display: block;
    max-width: 100%;
    height: auto;
}

code {
    overflow-wrap: anywhere;
}
</style>
