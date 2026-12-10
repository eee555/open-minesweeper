<template>
    <div class="notification-host" hidden />
</template>

<script setup lang="ts">
import { onMounted } from 'vue';

import { renderNotification } from './notificationRenderer';

import { setNotificationHandler } from '@/services/notification';

onMounted(() => {
    setNotificationHandler(renderNotification);
});
</script>
