<template>
    <RouterLink v-if="to" :to="to" class="link news-ranking-link text-regular"><slot /></RouterLink>
    <span v-else><slot /></span>
</template>

<script setup lang="ts">
import '@/styles/link.css';
import type { PropType } from 'vue';
import { RouterLink } from 'vue-router';
import type { RouteLocationRaw } from 'vue-router';

defineProps({ to: { type: [String, Object] as PropType<RouteLocationRaw>, default: undefined } });
defineSlots<{ default: () => unknown }>();
</script>

<style scoped>
.news-ranking-link {
    display: inline;
    vertical-align: baseline;
}
</style>
