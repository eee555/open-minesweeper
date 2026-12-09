<template>
    <div class="home-content">
        <div class="home-top-row">
            <div class="home-news-tabs-wrapper">
                <ElTabs v-model="active_news_tab" class="home-news-tabs" type="border-card">
                    <NewsQueue ref="newsAll" category="all" :is-active="active_news_tab === 'all'" />
                    <NewsQueue ref="newsPb" category="pb" :is-active="active_news_tab === 'pb'" />
                    <NewsQueue ref="newsLsf" category="lsf" :is-active="active_news_tab === 'lsf'" />
                    <NewsQueue ref="newsEff" category="eff" :is-active="active_news_tab === 'eff'" />
                    <NewestQueue ref="newest" :is-active="active_news_tab === 'newest'" />
                </ElTabs>
                <BaseTextButton
                    class="home-news-refresh" size="small" underline="never"
                    :disabled="refreshing || coolingDown" :aria-label="t('local.refresh')" @click="refreshCurrentTab"
                >
                    <BaseIconTick v-if="coolingDown && !refreshing" class="text-success" />
                    <BaseIconRefresh v-else :loading="refreshing" />
                    <span>{{ t('local.refresh') }}</span>
                </BaseTextButton>
            </div>
            <aside class="home-sidebar">
                <NormalTournamentQueue />
                <HomeLinks />
            </aside>
        </div>
    </div>
</template>

<script setup lang='ts'>
import '@/styles/vendors/element-plus-tabs.less';
import { ElTabs } from 'element-plus';
import { computed, ref, useTemplateRef } from 'vue';
import { useI18n } from 'vue-i18n';

import HomeLinks from './HomeLinks.vue';
import NewestQueue from './NewestQueue.vue';
import NewsQueue from './NewsQueue.vue';
import NormalTournamentQueue from './NormalTournamentQueue.vue';

import BaseTextButton from '@/components/common/BaseTextButton.vue';
import { BaseIconRefresh, BaseIconTick } from '@/components/common/icon';

interface QueueHandle {
    refresh: () => Promise<void>;
    loading: boolean;
    coolingDown?: boolean;
}

const active_news_tab = ref('all');

const newsAll = useTemplateRef<QueueHandle>('newsAll');
const newsPb = useTemplateRef<QueueHandle>('newsPb');
const newsLsf = useTemplateRef<QueueHandle>('newsLsf');
const newsEff = useTemplateRef<QueueHandle>('newsEff');
const newest = useTemplateRef<QueueHandle>('newest');

const currentQueue = computed(() => {
    if (active_news_tab.value === 'newest') return newest.value;
    if (active_news_tab.value === 'pb') return newsPb.value;
    if (active_news_tab.value === 'lsf') return newsLsf.value;
    if (active_news_tab.value === 'eff') return newsEff.value;
    return newsAll.value;
});
const refreshing = computed(() => currentQueue.value?.loading ?? false);
const coolingDown = computed(() => currentQueue.value?.coolingDown ?? false);

async function refreshCurrentTab() {
    if (refreshing.value || coolingDown.value) return;
    await currentQueue.value?.refresh();
}

const i18nMessages = {
    'zh-cn': { local: { refresh: '刷新' } },
    en: { local: { refresh: 'Refresh' } },
    es: { local: { refresh: 'Actualizar' } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style lang='less'>
.home-content {
    box-sizing: border-box;
    display: grid;
    flex: 1 1 0;
    grid-template-rows: minmax(0, 1fr);
    min-height: 0;
    min-width: 0;
}

.home-top-row {
    align-items: stretch;
    display: grid;
    gap: 12px;
    grid-template-columns: minmax(0, 2fr) minmax(280px, 1fr);
    min-height: 0;
    min-width: 0;
}

.home-news-tabs-wrapper {
    display: grid;
    min-height: 0;
    min-width: 0;
    position: relative;
}

.home-news-tabs {
    display: flex;
    flex-direction: column;
    min-height: 0;
    min-width: 0;
}

/* 给 header 右侧的刷新按钮留出空间，避免与 tab 项重叠。 */
.home-news-tabs > .el-tabs__header {
    flex: none;
    padding-inline-end: 96px;
}

.home-news-tabs > .el-tabs__content {
    flex: 1;
    min-height: 0;
    overflow: auto;
}

.home-sidebar {
    display: flex;
    flex-direction: column;
    gap: 12px;
    min-height: 0;
    min-width: 0;
    overflow: auto;
}

.home-sidebar > * {
    flex: none;
}

.home-news-refresh {
    align-items: center;
    display: inline-flex;
    height: 40px;
    position: absolute;
    right: 8px;
    top: 0;
    z-index: 1;
}

@container home-layout (max-width: 900px) {
    .home-content {
        flex: none;
        grid-template-rows: auto;
    }

    .home-top-row {
        grid-template-columns: minmax(0, 1fr);
    }

    .home-news-tabs {
        min-height: 300px;
    }

    .home-news-tabs > .el-tabs__content,
    .home-sidebar {
        overflow: visible;
    }
}
</style>
