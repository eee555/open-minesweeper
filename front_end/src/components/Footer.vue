<template>
    <footer class="site-footer">
        <div style="text-align: center">
            <span>Copyright @ 2023</span>
            <a class="link text" href="http://openms.top">
                开源扫雷网 openms.top
            </a>
            <span> {{ t('local.rights') }} </span>
            <a class="link text" href="https://beian.miit.gov.cn/">
                苏ICP备2023056839号-1
            </a>
            <span style="width: 12px; display: inline-block" />
            <a
                class="link text"
                href="https://beian.mps.gov.cn/#/query/webSearch?code=32020602001691" rel="noopener noreferrer"
                target="_blank"
            >
                苏公网安备32020602001691
            </a>
        </div>
    </footer>
</template>

<script setup lang="ts">
import '@/styles/link.css';

import { useI18n } from 'vue-i18n';

/* 本地化 Localization */
const i18nMessage = {
    'zh-cn': { local: {
        rights: '版权所有',
    } },
    en: { local: {
        rights: 'All rights reserved',
    } },
    es: { local: {
        rights: 'Todos los derechos reservados',
    } },
};

const { t } = useI18n({ messages: i18nMessage });
</script>

<style scoped>
.site-footer {
    box-sizing: border-box;
    border-top: 1px solid var(--ui-border-color);
    flex: none;
    margin-top: 12px;
    padding: 8px 0 0;
}
</style>
