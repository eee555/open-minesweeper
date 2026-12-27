<template>
    <section class="text vibiter-helper" aria-label="Vibiter">
        <p>{{ t('local.description') }}</p>
        <div class="description-layout">
            <dl class="descriptions descriptions-bordered">
                <div class="description-item description-span-2">
                    <dt>{{ t('software.operatingSystem') }}</dt>
                    <dd>Windows</dd>
                </div>
                <div class="description-item">
                    <dt>{{ t('software.supportedLanguages') }}</dt>
                    <dd><BaseFlagUK /></dd>
                </div>
                <div class="description-item description-wide">
                    <dt>{{ t('software.feature') }}</dt>
                    <dd class="vibiter-tags">
                        <BaseTagSupport v-for="feature in features" :key="feature.key" :support="feature.supported">
                            {{ t(`software.features.${feature.key}`) }}
                        </BaseTagSupport>
                    </dd>
                </div>
                <div class="description-item description-wide">
                    <dt>{{ t('software.platform') }}</dt>
                    <dd class="vibiter-tags">
                        <BaseTagSupport><BaseBadgeOpenms /></BaseTagSupport>
                        <BaseTagSupport :support="false">
                            <BaseBadgeSaolei />
                        </BaseTagSupport>
                        <BaseTagSupport :support="false">
                            <BaseBadgeMsgames />
                        </BaseTagSupport>
                        <BaseTagSupport :support="false">
                            <BaseBadgeScoreganizer />
                        </BaseTagSupport>
                    </dd>
                </div>
            </dl>
        </div>
        <BaseTable>
            <template #head>
                <tr>
                    <th scope="col">
                        {{ t('software.version') }}
                    </th>
                    <th scope="col">
                        {{ t('software.releaseDate') }} (UTC)
                    </th>
                    <th scope="col">
                        {{ t('software.expireDate') }} (UTC)
                    </th>
                    <th scope="col">
                        {{ t('software.download') }}
                    </th>
                </tr>
            </template>
            <tr v-for="row in releases" :key="row.version">
                <td>v{{ row.version }}</td>
                <td><time :datetime="row.date">{{ row.date }}</time></td>
                <td><time v-if="row.expire" :datetime="row.expire">{{ row.expire }}</time><span v-else>-</span></td>
                <td><a class="link" :href="row.url" target="_blank" rel="noopener noreferrer">OpenMS</a></td>
            </tr>
        </BaseTable>
    </section>
</template>

<script setup lang="ts">
import '@/styles/descriptions.css';
import '@/styles/link.css';
import { useI18n } from 'vue-i18n';

import { BaseBadgeMsgames, BaseBadgeOpenms, BaseBadgeSaolei, BaseBadgeScoreganizer } from '@/components/common/badge';
import BaseTable from '@/components/common/BaseTable.vue';
import BaseTagSupport from '@/components/common/BaseTagSupport.vue';
import { BaseFlagUK } from '@/components/common/flag';

const features = [
    { key: 'customMode', supported: true },
    { key: 'customCounter', supported: true },
    { key: 'noGuessing', supported: false },
    { key: 'cellScale', supported: true },
    { key: 'tournament', supported: true },
    { key: 'mouseLock', supported: true },
];

// 版本、UTC 打包日期和失效日期取自 ms-toollib 1.6.10 的 valid_time_period。
const releases = [
    { version: '0.5.1', date: '2026-12-25', expire: null, url: 'https://openms.top/download/Vibiter-0.5.1-win64.zip' },
    { version: '0.5.0', date: '2026-12-23', expire: null, url: 'https://openms.top/download/Vibiter-0.5.0-win64.zip' },
    { version: '0.3.1', date: '2026-12-20', expire: null, url: 'https://openms.top/download/Vibiter-0.3.1-win64.zip' },
    { version: '0.3.0', date: '2026-12-20', expire: null, url: 'https://openms.top/download/Vibiter-0.3.0-win64.zip' },
    { version: '0.2.2', date: '2026-12-16', expire: '2027-01-03', url: 'https://openms.top/download/Vibiter-0.2.2-win64.zip' },
    { version: '0.2.1', date: '2026-12-14', expire: '2026-12-24', url: 'https://openms.top/download/Vibiter-0.2.1-win64.zip' },
    { version: '0.2.0', date: '2026-12-13', expire: '2026-12-24', url: 'https://openms.top/download/Vibiter-0.2.0-win64.zip' },
    { version: '0.1.1', date: '2026-12-11', expire: '2026-12-24', url: 'https://openms.top/download/Vibiter-0.1.1-win64.zip' },
];

const i18nMessages = {
    'zh-cn': { local: {
        description: 'Vibiter 基于 Arbiter 设计，旨在保留其经典用户体验的同时，提高安全性并增加现代功能。',
    } },
    en: { local: {
        description: 'Vibiter is designed around Arbiter, preserving its classic user experience while improving security and adding modern features.',
    } },
    es: { local: {
        description: 'Vibiter se basa en el diseño de Arbiter y busca conservar su experiencia clásica, mejorar la seguridad y añadir funciones modernas.',
    } },
};

const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.vibiter-helper {
    display: flex;
    flex-direction: column;
    gap: 8px;
    text-align: left;
}
.vibiter-helper p {
    margin: 0;
}
.vibiter-tags {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px;
}
</style>
