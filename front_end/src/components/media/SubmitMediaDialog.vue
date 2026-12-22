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
                {{ t(format === 'g_r' ? 'local.githubHint' : format === 'z_a' ? 'local.zhihuHint' : 'local.hint') }}
            </p>
            <BaseButton native-type="submit" type="primary" :loading="submitting" :disabled="submitting">
                {{ t('local.submitAction') }}
            </BaseButton>
        </form>
    </ElDialog>
</template>

<script setup lang="ts">
import { ElDialog } from 'element-plus';
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import BaseButton from '@/components/common/BaseButton.vue';
import MediaLanguageInput from '@/components/media/MediaLanguageInput.vue';
import { httpErrorNotification } from '@/components/Notifications';
import { submitMedia } from '@/services/mediaService';
import type { MediaFormatValue, MediaItem } from '@/services/mediaService';
import { defaultMediaLanguage, normalizeMediaLanguage } from '@/utils/media';

const emit = defineEmits<{ close: []; submitted: [media: MediaItem] }>();

const FORMAT_PLACEHOLDERS: Record<MediaFormatValue, string> = {
    B_v: 'BV1xx411c7mD',
    B_a: '1646742',
    c_p: '9786',
    g_r: 'OWNER/REPO',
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
        httpErrorNotification(error);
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
        zhihuHint: '须先关联并验证本人知乎账号；填写单篇文章 ID 或链接。投稿后由管理员核验作者并手动填写标题与发表时间。',
        githubHint: '须先关联本人 GitHub 账号；只接受个人公开非 fork 仓库。获取失败时请稍后重试。',
        suffix: '作品标识',
        language: '语言（可选择或自填）',
        hint: '标题与发表时间由来源网站自动获取，无法获取时由管理员在审核时补全。',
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
        zhihuHint: 'Link and verify your own Zhihu account first. Enter an article ID or URL. A moderator verifies the author and manually enters the title and publish time.',
        githubHint: 'Link your GitHub account first. Only your public, non-fork personal repositories are accepted. Retry later if fetching fails.',
        suffix: 'Creation ID',
        language: 'Language (choose or type)',
        hint: 'Title and publish time are fetched from the source site; a moderator fills them in if unavailable.',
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
        zhihuHint: 'Vincula y verifica primero tu cuenta de Zhihu. Introduce el ID o enlace de un artículo. Un moderador verifica al autor e introduce manualmente el título y la fecha de publicación.',
        githubHint: 'Vincula primero tu cuenta de GitHub. Solo se admiten tus repositorios personales públicos que no sean bifurcaciones. Si no se pueden recuperar, inténtalo más tarde.',
        suffix: 'ID de la creación',
        language: 'Idioma (elige o escribe)',
        hint: 'El título y la fecha de publicación se obtienen del sitio de origen. Si no están disponibles, un moderador los completará.',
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
