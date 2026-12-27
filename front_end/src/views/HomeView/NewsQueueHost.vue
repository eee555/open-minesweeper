<template>
    <ElTabs :model-value="category">
        <NewsQueue :category="category" />
    </ElTabs>
</template>

<script setup lang="ts">
import '@/styles/vendors/element-plus-tabs.less';
import { ElTabs } from 'element-plus';
import type { PropType } from 'vue';

import NewsQueue from './NewsQueue.vue';

import type { NewsCategory } from '@/services/newsService';

defineProps({ category: { type: String as PropType<NewsCategory>, default: 'all' } });
</script>
