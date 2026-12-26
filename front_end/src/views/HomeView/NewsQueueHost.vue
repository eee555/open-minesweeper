<template>
    <ElTabs :model-value="category">
        <NewsQueue :category="category" />
    </ElTabs>
</template>

<script setup lang="ts">
import '@/styles/vendors/element-plus-tabs.less';
import { ElTabs } from 'element-plus';

import NewsQueue from './NewsQueue.vue';

import type { NewsCategory } from '@/services/newsService';

withDefaults(defineProps<{ category?: NewsCategory }>(), { category: 'all' });
</script>
