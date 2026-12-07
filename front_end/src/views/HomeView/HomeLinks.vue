<template>
    <section class="card home-contact-card">
        <h2 class="card-title">
            {{ t('local.contact') }}
        </h2>
        <ul class="home-contact-list home-link-list">
            <li v-for="link in contactLinks" :key="link.label">
                <a class="link text" :href="link.href" target="_blank" rel="noopener noreferrer">{{ link.label }}</a>
            </li>
        </ul>
    </section>
    <section class="card home-friendly-links-card">
        <h2 class="card-title">
            {{ t('local.links') }}
        </h2>
        <ul class="home-link-list">
            <li v-for="link in friendlyLinks" :key="link.label">
                <a class="link text" :href="link.href" target="_blank" rel="noopener noreferrer">{{ link.label }}</a>
            </li>
        </ul>
    </section>
</template>

<script setup lang="ts">
import '@/styles/cards.css';
import '@/styles/link.css';

import { useI18n } from 'vue-i18n';

const contactLinks = [
    { label: 'GitHub', href: 'https://github.com/eee555/saolei_website' },
    { label: 'Gitee', href: 'https://gitee.com/ee55/saolei_website' },
    { label: 'Discord', href: 'https://discord.gg/ks8ngPX5bT' },
    { label: 'QQ', href: 'https://qm.qq.com/q/WLLhhUfpOq' },
];
const friendlyLinks = [
    { label: 'Mineracer', href: 'https://mineracer.com/' },
    { label: '扫雷网 saolei.wang', href: 'http://saolei.wang' },
    { label: 'Authoritative Minesweeper', href: 'https://minesweepergame.com' },
    { label: 'Minesweeper.Online', href: 'https://minesweeper.online' },
    { label: '扫雷联萌 League of Minesweeper', href: 'http://tapsss.com' },
    { label: 'Scoreganizer', href: 'https://scoreganizer.net' },
];

const i18nMessages = {
    'zh-cn': { local: {
        contact: '联系我们',
        links: '友链',
    } },
    en: { local: {
        contact: 'Contact',
        links: 'Links',
    } },
    es: { local: {
        contact: 'Contacto',
        links: 'Enlaces',
    } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.home-link-list {
    display: grid;
    gap: 4px;
    list-style: none;
    margin: 0;
    overflow-wrap: anywhere;
    padding: 0;
}

.home-contact-list {
    grid-template-columns: repeat(2, minmax(0, 1fr));
}
</style>
