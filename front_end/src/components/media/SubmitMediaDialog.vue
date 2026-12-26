<template>
    <ElDialog model-value :title="t('local.title')" width="min(520px, 95vw)" @close="emit('close')">
        <form class="media-submit-form" @submit.prevent="onSubmit">
            <label class="media-form-row">
                <span>{{ t('local.format') }}</span>
                <select v-model="format" class="media-input" required data-cy="submit-format">
                    <option value="B_v">{{ t('local.formatBv') }}</option>
                    <option value="B_a">{{ t('local.formatBa') }}</option>
                    <option value="c_p">{{ t('local.formatCp') }}</option>
                    <option value="g_r">{{ t('local.formatGr') }}</option>
                    <option value="g_g">GitHub Gist</option>
                    <option value="z_a">{{ t('local.formatZa') }}</option>
                </select>
            </label>
            <label class="media-form-row">
                <span>{{ t('local.suffix') }}</span>
                <input
                    v-model="suffix" class="media-input" type="text" required maxlength="255"
                    :placeholder="suffixPlaceholder" data-cy="submit-suffix"
                >
            </label>
            <label class="media-form-row">
                <span>{{ t('local.language') }}</span>
                <MediaLanguageInput v-model="language" class="media-language" data-cy="submit-language" @change="onLanguageChanged" />
            </label>
            <p class="text-secondary text-small">
                {{ t(`local.${format}`) }}
            </p>
            <BaseButton native-type="submit" type="primary" :loading="submitting" :disabled="submitting">
                {{ t('local.submitAction') }}
            </BaseButton>
        </form>
    </ElDialog>
</template>

<script setup lang="ts">
import { isAxiosError } from 'axios';
import { ElDialog } from 'element-plus';
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import BaseButton from '@/components/common/BaseButton.vue';
import MediaLanguageInput from '@/components/media/MediaLanguageInput.vue';
import { baseErrorNotification, httpErrorNotification } from '@/components/Notifications';
import { submitMedia } from '@/services/mediaService';
import type { MediaFormatValue, MediaItem } from '@/services/mediaService';
import { defaultMediaLanguage, normalizeMediaLanguage } from '@/utils/media';

const emit = defineEmits<{ close: []; submitted: [media: MediaItem] }>();

const FORMAT_PLACEHOLDERS: Record<MediaFormatValue, string> = {
    B_v: 'BV1xx411c7mD',
    B_a: '1646742',
    c_p: '9786',
    g_r: 'OWNER/REPO',
    g_g: 'OWNER/ID',
    z_a: 'https://zhuanlan.zhihu.com/p/140036646',
};

const format = ref<MediaFormatValue>('B_v');
const suffix = ref('');
const language = ref<string>(defaultMediaLanguage(format.value));
const languageEdited = ref(false);
const submitting = ref(false);
const suffixPlaceholder = computed(() => FORMAT_PLACEHOLDERS[format.value]);

watch(format, (value) => {
    if (!languageEdited.value) language.value = defaultMediaLanguage(value);
});

function onLanguageChanged(): void {
    languageEdited.value = language.value.trim() !== '';
    if (!languageEdited.value) language.value = defaultMediaLanguage(format.value);
}

async function onSubmit(): Promise<void> {
    if (submitting.value) return;
    submitting.value = true;
    try {
        const media = await submitMedia(format.value, suffix.value.trim(), normalizeMediaLanguage(language.value));
        emit('submitted', media);
    } catch (error) {
        if (isAxiosError<{ detail?: unknown }>(error) && error.response?.data?.detail === 'response_too_large') {
            baseErrorNotification(t('msg.actionFail'), t('local.gistTooLarge'));
        } else {
            httpErrorNotification(error);
        }
    } finally {
        submitting.value = false;
    }
}

const i18nMessages = {
    'zh-cn': { local: {
        title: '投稿作品',
        format: '作品平台与类型',
        formatBv: 'B 站视频',
        formatBa: 'B 站专栏',
        formatCp: '扫雷网帖子',
        formatGr: 'GitHub 仓库',
        formatZa: '知乎专栏文章',
        z_a: '须先关联并验证本人知乎账号；填写单篇文章 ID 或链接。投稿后由管理员核验作者并手动填写标题与发表时间。',
        g_r: '须先关联本人 GitHub 账号；只接受个人公开非 fork 仓库。获取失败时请稍后重试。',
        g_g: '须先关联本人 GitHub 账号；只接受本人公开 Gist。详情响应须不超过 500 KB；可先移除大文件，投稿后再补回。',
        gistTooLarge: 'Gist 详情响应超过 500 KB。请先移除大文件再投稿，投稿成功后可以补回文件。',
        suffix: '作品标识',
        language: '语言（可选择或自填）',
        B_v: '须先关联并验证本人哔哩哔哩账号。仅可投稿该账号发布的视频或专栏。标题与发表时间自动获取，无法获取时由管理员审核补全。',
        B_a: '@:local.B_v',
        c_p: '须先关联并验证本人扫雷网（saolei.wang）账号。仅可投稿该账号发布的帖子。标题与发表时间自动获取，无法获取时由管理员审核补全。',
        submitAction: '提交',
    } },
    en: { local: {
        title: 'Submit a creation',
        format: 'Platform and type',
        formatBv: 'Bilibili video',
        formatBa: 'Bilibili article',
        formatCp: 'Saolei post',
        formatGr: 'GitHub repository',
        formatZa: 'Zhihu article',
        z_a: 'Link and verify your own Zhihu account first. Enter an article ID or URL. A moderator verifies the author and manually enters the title and publish time.',
        g_r: 'Link your GitHub account first. Only your public, non-fork personal repositories are accepted. Retry later if fetching fails.',
        g_g: 'Link your GitHub account first. Only your public gists are accepted. The API response must not exceed 500 KB; you may remove large files before submitting and restore them afterwards.',
        gistTooLarge: 'The Gist API response exceeds 500 KB. Remove large files and submit again; you can restore the files after submitting.',
        suffix: 'Creation ID',
        language: 'Language (choose or type)',
        B_v: 'Link and verify your own Bilibili account first. Only submit videos or articles published by that account. Title and publish time are fetched automatically, or filled in by a moderator if unavailable.',
        B_a: '@:local.B_v',
        c_p: 'Link and verify your own Saolei.wang account first. Only submit posts published by that account. Title and publish time are fetched automatically, or filled in by a moderator if unavailable.',
        submitAction: 'Submit',
    } },
    es: { local: {
        title: 'Enviar una creación',
        format: 'Plataforma y tipo',
        formatBv: 'Vídeo de Bilibili',
        formatBa: 'Artículo de Bilibili',
        formatCp: 'Publicación de Saolei',
        formatGr: 'Repositorio de GitHub',
        formatZa: 'Artículo de Zhihu',
        z_a: 'Vincula y verifica primero tu cuenta de Zhihu. Introduce el ID o enlace de un artículo. Un moderador verifica al autor e introduce manualmente el título y la fecha de publicación.',
        g_r: 'Vincula primero tu cuenta de GitHub. Solo se admiten tus repositorios personales públicos que no sean bifurcaciones. Si no se pueden recuperar, inténtalo más tarde.',
        g_g: 'Vincula primero tu cuenta de GitHub. Solo se admiten tus gists públicos. La respuesta de la API no debe superar los 500 KB; puedes quitar archivos grandes antes del envío y restaurarlos después.',
        gistTooLarge: 'La respuesta de la API de Gist supera los 500 KB. Quita archivos grandes y vuelve a enviarlo; puedes restaurarlos después del envío.',
        suffix: 'ID de la creación',
        language: 'Idioma (elige o escribe)',
        B_v: 'Vincula y verifica primero tu cuenta de Bilibili. Envía solo vídeos o artículos publicados por esa cuenta. El título y la fecha de publicación se obtienen automáticamente o los completa un moderador si no están disponibles.',
        B_a: '@:local.B_v',
        c_p: 'Vincula y verifica primero tu cuenta de Saolei.wang. Envía solo publicaciones de esa cuenta. El título y la fecha de publicación se obtienen automáticamente o los completa un moderador si no están disponibles.',
        submitAction: 'Enviar',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped lang="css">
.media-submit-form {
    display: flex;
    flex-direction: column;
    gap: 8px;
}

.media-form-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px 8px;
}

.media-form-row > span {
    min-width: 96px;
}

.media-input {
    flex: 1 1 240px;
    min-width: 0;
    padding: 4px 6px;
    border: 1px solid var(--ui-border-color);
    border-radius: 0;
    background: var(--ui-bg-color);
    color: var(--ui-text-color-regular);
    font: inherit;
}

.media-language {
    flex: 1 1 240px;
    min-width: 0;
}

.media-input:focus-visible {
    outline: 2px solid var(--ui-color-primary);
}
</style>
