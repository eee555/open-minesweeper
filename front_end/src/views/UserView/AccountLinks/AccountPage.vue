<template>
    <div class="account-links-page" :aria-busy="loading">
        <PlatformGrid :model-value="selected" :panel-id="panelId" :unlinked-platforms="unlinkedPlatforms" @update:model-value="selectPlatform" />
        <section :id="panelId" class="account-details" :aria-labelledby="`${panelId}-title`" data-cy="account-details">
            <h2 :id="`${panelId}-title`">
                {{ t(`platform.${selected}`) }}<span v-if="identifier && !privateHidden"> #{{ identifier }}</span>
            </h2>
            <p v-if="githubResult && selected === 'g'" role="status" data-cy="github-result">
                {{ t(`local.github.${githubResult}`) }}
            </p>
            <p v-if="loading && !loaded" role="status">
                {{ t('local.loading') }}
            </p>
            <div v-else-if="loadError && !loaded" role="alert">
                <p>{{ t('local.loadFailed') }}</p>
                <BaseButton @click="refresh">
                    {{ t('button.retry') }}
                </BaseButton>
            </div>
            <template v-else>
                <p v-if="loadError" class="text-danger" role="alert">
                    {{ t('local.loadFailed') }} <BaseButton text @click="refresh">
                        {{ t('button.retry') }}
                    </BaseButton>
                </p>
                <p v-if="privateHidden" class="text-secondary">
                    {{ t('local.privateNotice') }}
                </p>
                <template v-else-if="linked">
                    <SaoleiPanel v-if="selected === 'c'" :key="selected" :verified="verified" :info="links.c" @refresh="refresh" />
                    <MsgamesPanel v-else-if="selected === 'a'" :key="selected" :verified="verified" :info="links.a" @refresh="refresh" />
                    <WoMPanel v-else-if="selected === 'w'" :key="selected" :verified="verified" :info="links.w" :owner="managesLinkedAccounts" @refresh="refresh" />
                    <BilibiliPanel v-else-if="selected === 'B'" :key="selected" :verified="verified" :info="links.B" :owner="managesLinkedAccounts" @refresh="refresh" />
                    <ZhihuPanel v-else-if="selected === 'z'" :key="selected" :verified="verified" :info="links.z" :owner="managesLinkedAccounts" @refresh="refresh" />
                    <MineracerPanel v-else-if="selected === 'm'" :info="links.m" />
                    <ClassicPanel v-else-if="selected === 'x'" :info="links.x" />
                    <GitHubPanel v-else-if="selected === 'g' && links.g" :info="links.g" :owner="ownPage" @refresh="refresh" />
                    <PrivatePanel v-else-if="selected === 'q' || selected === 'd'" :verified="verified" />
                </template>
                <template v-else-if="ownPage">
                    <MineracerLink v-if="selected === 'm'" :flow="mineracerFlow" />
                    <ClassicLink v-else-if="selected === 'x'" :flow="classicFlow" />
                    <GitHubLink v-else-if="selected === 'g'" />
                    <SaoleiLink v-else-if="selected === 'c'" v-model="drafts.c" :sending="sending.c" :error="errors.c" @submit="submitLink('c')" />
                    <MsgamesLink v-else-if="selected === 'a'" v-model="drafts.a" :sending="sending.a" :error="errors.a" @submit="submitLink('a')" />
                    <WomLink v-else-if="selected === 'w'" v-model="drafts.w" :sending="sending.w" :error="errors.w" @submit="submitLink('w')" />
                    <BilibiliLink v-else-if="selected === 'B'" v-model="drafts.B" :sending="sending.B" :error="errors.B" @submit="submitLink('B')" />
                    <QQLink v-else-if="selected === 'q'" v-model="drafts.q" :sending="sending.q" :error="errors.q" @submit="submitLink('q')" />
                    <DiscordLink v-else-if="selected === 'd'" v-model="drafts.d" :sending="sending.d" :error="errors.d" @submit="submitLink('d')" />
                    <ZhihuLink v-else-if="selected === 'z'" v-model="drafts.z" :sending="sending.z" :error="errors.z" @submit="submitLink('z')" />
                </template>
                <p v-else class="text-secondary">
                    {{ t('local.noPublicLink') }}
                </p>
            </template>
            <QQLoginManager v-if="ownPage && selected === 'q'" />
        </section>
    </div>
</template>

<script setup lang="ts">
import './page.css';
import { computed, defineAsyncComponent, onMounted, reactive, ref, useId } from 'vue';
import { useI18n } from 'vue-i18n';

import BilibiliLink from './linking/BilibiliLink.vue';
import ClassicLink from './linking/ClassicLink.vue';
import DiscordLink from './linking/DiscordLink.vue';
import GitHubLink from './linking/GitHubLink.vue';
import MineracerLink from './linking/MineracerLink.vue';
import MsgamesLink from './linking/MsgamesLink.vue';
import QQLink from './linking/QQLink.vue';
import SaoleiLink from './linking/SaoleiLink.vue';
import { useClassicLink } from './linking/useClassicLink';
import { useMineracerLink } from './linking/useMineracerLink';
import WomLink from './linking/WomLink.vue';
import ZhihuLink from './linking/ZhihuLink.vue';
import BilibiliPanel from './panels/BilibiliPanel.vue';
import ClassicPanel from './panels/ClassicPanel.vue';
import GitHubPanel from './panels/GitHubPanel.vue';
import MineracerPanel from './panels/MineracerPanel.vue';
import MsgamesPanel from './panels/MsgamesPanel.vue';
import PrivatePanel from './panels/PrivatePanel.vue';
import SaoleiPanel from './panels/SaoleiPanel.vue';
import WoMPanel from './panels/WoMPanel.vue';
import ZhihuPanel from './panels/ZhihuPanel.vue';
import PlatformGrid from './PlatformGrid.vue';
import { useActivePanel } from './useActivePanel';

import BaseButton from '@/components/common/BaseButton.vue';
import { httpErrorNotification } from '@/components/Notifications';
import { addAccountLink, fetchAccountLinks } from '@/services/accountLinkService';
import { store } from '@/store';
import { AccountLinks, platforms } from '@/utils/accountlinks';
import type { AccountLinkPlatform } from '@/utils/accountlinks';

const props = defineProps({ userId: { type: Number, required: true } });
const QQLoginManager = defineAsyncComponent(() => import('@/components/Login/QQLoginManager.vue'));
const panelId = `account-details-${useId()}`;
const isActive = useActivePanel();
const links = ref(new AccountLinks());
const selected = ref<AccountLinkPlatform>('c');
const loading = ref(true);
const loaded = ref(false);
const loadError = ref(false);
const githubResult = ref('');
const drafts = reactive(Object.fromEntries(platforms.map(({ id }) => [id, ''])) as Record<AccountLinkPlatform, string>);
const errors = reactive({ ...drafts });
const sending = reactive(Object.fromEntries(platforms.map(({ id }) => [id, false])) as Record<AccountLinkPlatform, boolean>);
const ownPage = computed(() => store.user.id > 0 && store.user.id === props.userId);
// 已关联账号的操作视同本人；新建关联、解绑与 OAuth 回跳仍只属于本人。
const managesLinkedAccounts = computed(() => ownPage.value || (store.isMemorialProfileAdmin && store.player.id === props.userId));
const unlinkedPlatforms = computed(() => (loaded.value ? platforms.filter(({ id, isPrivate }) => (!isPrivate || ownPage.value || store.user.is_staff) && !hasLink(id)).map(({ id }) => id) : []));
const privateHidden = computed(() => (selected.value === 'd' || selected.value === 'q') && !ownPage.value && !store.user.is_staff);
const linked = computed(() => hasLink(selected.value));
const identifier = computed(() => {
    if (privateHidden.value) return '';
    if (selected.value === 'm') return links.value.m?.id ?? '';
    if (selected.value === 'x') return links.value.x?.id.toString() ?? '';
    return links.value.getSummary(selected.value)?.identifier ?? '';
});
const verified = computed(() => links.value.getSummary(selected.value)?.verified ?? false);
let revision = 0;
let manuallySelected = false;
const mineracerFlow = useMineracerLink(computed(() => loaded.value && ownPage.value && selected.value === 'm' && !linked.value), refresh);
const classicFlow = useClassicLink(computed(() => loaded.value && ownPage.value && selected.value === 'x' && !linked.value), refresh);

function hasLink(platform: AccountLinkPlatform) {
    if (platform === 'm') return links.value.m !== undefined;
    if (platform === 'x') return links.value.x !== undefined;
    return links.value.has(platform);
}

function selectPlatform(platform: AccountLinkPlatform) {
    selected.value = platform;
    manuallySelected = true;
}

async function refresh() {
    const current = ++revision;
    if (props.userId === 0) {
        loading.value = false; return;
    }
    loading.value = true;
    loadError.value = false;
    try {
        const result = await fetchAccountLinks(props.userId);
        if (!isActive() || current !== revision) return;
        links.value = result;
        if (!loaded.value && !manuallySelected) {
            selected.value = platforms.find(({ id, isPrivate }) => (!isPrivate || ownPage.value || store.user.is_staff) && hasLink(id))?.id ?? 'c';
        }
        loaded.value = true;
    } catch (error) {
        if (isActive() && current === revision) {
            loadError.value = true; httpErrorNotification(error);
        }
    } finally {
        if (isActive() && current === revision) loading.value = false;
    }
}

async function submitLink(platform: AccountLinkPlatform) {
    if (!isActive() || !ownPage.value || sending[platform] || hasLink(platform)) return;
    const submittedId = drafts[platform];
    sending[platform] = true;
    errors[platform] = '';
    try {
        const summary = await addAccountLink(platform, submittedId);
        if (!isActive()) return;
        links.value.addSummary(summary);
        drafts[platform] = '';
    } catch (error) {
        if (isActive()) {
            errors[platform] = t('local.addFailed'); httpErrorNotification(error);
        }
    } finally {
        if (isActive()) sending[platform] = false;
    }
}

onMounted(() => {
    const [path, query = ''] = window.location.hash.split('?');
    const params = new URLSearchParams(query);
    if (ownPage.value && params.get('qq_login') === 'manage') {
        selected.value = 'q';
        manuallySelected = true;
    }
    const result = params.get('github');
    if (ownPage.value && path === `#/player/${props.userId}/accountlink` && result !== null
        && ['linked', 'cancelled', 'conflict', 'expired', 'remote_failed', 'not_configured'].includes(result)) {
        selected.value = 'g';
        manuallySelected = true;
        if (result !== 'linked') githubResult.value = result;
        params.delete('github');
        const remainder = params.toString();
        window.history.replaceState(window.history.state, '', `${window.location.pathname}${window.location.search}${path}${remainder ? `?${remainder}` : ''}`);
    }
    void refresh();
});
const i18nMessages = {
    'zh-cn': { local: {
        loading: '正在加载账号关联…',
        loadFailed: '账号关联加载失败，请重试。',
        addFailed: '关联失败，请核对输入后重试。',
        noPublicLink: '暂无可展示的关联。',
        privateNotice: '私密关联，仅本人和本站管理员可见。',
        github: {
            cancelled: '已取消 GitHub 授权。',
            conflict: '该 GitHub 账号或本站账号已有其他关联，请先解除原关联。',
            expired: '授权已过期或登录状态已变化，请重新开始。',
            remote_failed: 'GitHub 授权失败，请重新尝试。',
            not_configured: 'GitHub 授权暂未配置完成。',
        },
    } },
    en: { local: {
        loading: 'Loading linked accounts…',
        loadFailed: 'Could not load linked accounts. Please retry.',
        addFailed: 'Could not link the account. Check the ID and retry.',
        noPublicLink: 'No account link is available to display.',
        privateNotice: 'Private links are visible only to the account owner and site moderators.',
        github: {
            cancelled: 'GitHub authorization cancelled.',
            conflict: 'The GitHub or OpenMS account is already linked. Unlink the existing account first.',
            expired: 'Authorization expired or your login session changed. Please start again.',
            remote_failed: 'GitHub authorization failed. Please try again.',
            not_configured: 'GitHub authorization is not configured yet.',
        },
    } },
    es: { local: {
        loading: 'Cargando cuentas vinculadas…',
        loadFailed: 'No se pudieron cargar las cuentas vinculadas. Inténtelo de nuevo.',
        addFailed: 'No se pudo vincular la cuenta. Revise el ID y vuelva a intentarlo.',
        noPublicLink: 'No hay enlace de cuenta disponible para mostrar.',
        privateNotice: 'Los enlaces privados solo son visibles para el propietario de la cuenta y los moderadores del sitio.',
        github: {
            cancelled: 'La autorización de GitHub se canceló.',
            conflict: 'La cuenta de GitHub o OpenMS ya está vinculada. Desvincule primero la cuenta existente.',
            expired: 'La autorización ha expirado o tu sesión de inicio de sesión ha cambiado. Por favor, inicia de nuevo.',
            remote_failed: 'La autorización de GitHub ha fallado. Por favor, inténtalo de nuevo.',
            not_configured: 'La autorización de GitHub aún no está configurada.',
        },
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>
