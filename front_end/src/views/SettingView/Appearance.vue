<template>
    <section class="card">
        <h2 class="card-title">
            {{ t('local.appearance') }}
        </h2>
        <div class="description-layout">
            <dl class="appearance-settings descriptions">
                <div class="description-item">
                    <dt>{{ t('local.viennaLogo') }}</dt>
                    <dd>
                        <label class="switch" data-cy="vienna-logo-switch">
                            <img style="width: 16px; height: 16px" :src="ViennaIconNew" :title="t('new')" alt="">
                            <input v-model="local.vienna_logo_legacy" class="switch-input" type="checkbox" role="switch" :aria-label="t('local.viennaLogo')">
                            <span class="switch-track" aria-hidden="true" />
                            <img style="width: 16px; height: 16px" :src="ViennaIconLegacy" :title="t('old')" alt="">
                        </label>
                    </dd>
                </div>
                <div class="description-item">
                    <dt>{{ t('local.navigationLayout') }}</dt>
                    <dd>
                        <select v-model="local.navigation_layout" class="navigation-position-setting" data-cy="navigation-layout" :aria-label="t('local.navigationLayout')">
                            <option value="top">
                                {{ t('local.navigationTop') }}
                            </option>
                            <option value="sidebar">
                                {{ t('local.navigationSidebar') }}
                            </option>
                        </select>
                    </dd>
                </div>
                <div class="description-item">
                    <dt>{{ t('local.notificationDuration') }}</dt>
                    <dd>
                        <BaseTooltip>
                            <ElInputNumber v-model="local.notification_duration" size="small" :min="0" :step="1000" />
                            <template #content>
                                <span class="text-regular">
                                    {{ t('local.notificationDurationTooltip1') }}
                                    <br>
                                    {{ t('local.notificationDurationTooltip2') }}
                                </span>
                            </template>
                        </BaseTooltip>
                    </dd>
                </div>
                <div class="description-item">
                    <dt><label for="video-preview-cell-size">{{ t('local.videoPreviewCellSize') }}</label></dt>
                    <dd>
                        <InputNumber id="video-preview-cell-size" v-model="local.videoPreviewCellSize" :min="1" :max="32" integer style="width: 5em;" data-cy="video-preview-cell-size" />
                        <span class="text-small">px</span>
                    </dd>
                </div>
                <div class="description-item">
                    <dt>{{ t('local.experimentalFeature') }}</dt>
                    <dd>
                        <label class="switch" data-cy="experimental-switch">
                            <input v-model="local.experimental" class="switch-input" type="checkbox" role="switch" :aria-label="t('local.experimentalFeature')">
                            <span class="switch-track" aria-hidden="true" />
                        </label>
                    </dd>
                </div>
            </dl>
        </div>
    </section>
    <MedalPaletteSettings />
</template>

<script setup lang="ts">
import '@/styles/descriptions.css';
import '@/styles/cards.css';

import { ElInputNumber } from 'element-plus';
import { useI18n } from 'vue-i18n';

import BaseTooltip from '@/components/common/BaseTooltip.vue';
import InputNumber from '@/components/common/InputNumber.vue';
import MedalPaletteSettings from '@/components/MedalPaletteSettings.vue';
import { local } from '@/store';
import { ViennaIconLegacy, ViennaIconNew } from '@/utils/assets';

const i18nMessages = {
    'zh-cn': { local: {
        appearance: '外观设置',
        experimentalFeature: '实验功能',
        navigationLayout: '导航位置',
        navigationTop: '顶栏',
        navigationSidebar: '侧栏',
        notificationDuration: '通知时长',
        videoPreviewCellSize: '雷图预览格子大小',
        notificationDurationTooltip1: '显示的时间，单位毫秒。',
        notificationDurationTooltip2: '值为0则不会自动关闭。',
        viennaLogo: 'RMV图标',
    } },
    en: { local: {
        appearance: 'Appearance',
        experimentalFeature: 'Experimental Features',
        navigationLayout: 'Navigation position',
        navigationTop: 'Top bar',
        navigationSidebar: 'Side bar',
        notificationDuration: 'Notification Duration',
        videoPreviewCellSize: 'Board preview cell size',
        notificationDurationTooltip1: 'Duration before close. ',
        notificationDurationTooltip2: 'It will not automatically close if set 0. ',
        viennaLogo: 'RMV logo',
    } },
    es: { local: {
        appearance: 'Apariencia',
        experimentalFeature: 'Características experimentales',
        navigationLayout: 'Posición de navegación',
        navigationTop: 'Barra superior',
        navigationSidebar: 'Barra lateral',
        notificationDuration: 'Duración de notificación',
        videoPreviewCellSize: 'Tamaño de celda de la vista previa del tablero',
        notificationDurationTooltip1: 'Duración antes de cerrar. ',
        notificationDurationTooltip2: 'No se cerrará automáticamente si se establece en 0. ',
        viennaLogo: 'Logo de RMV',
    } },
};

const { t } = useI18n({
    messages: i18nMessages,
});
</script>

<style scoped>
.descriptions.appearance-settings {
    grid-template-columns: repeat(3, minmax(0, 1fr));
}

.appearance-settings :deep(.el-input-number) {
    max-width: 100%;
}

.navigation-position-setting {
    min-height: 28px;
    max-width: 100%;
    border: 1px solid var(--ui-border-color);
    border-radius: 0;
    padding: 3px 8px;
    background: var(--ui-bg-color);
    color: var(--ui-text-color-regular);
    font: inherit;
}

.navigation-position-setting:focus-visible {
    outline: 2px solid var(--ui-color-primary);
    outline-offset: 1px;
}
</style>
