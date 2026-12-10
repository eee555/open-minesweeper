<template>
    <div
        v-if="active" class="base-progress-strip" :class="{ 'base-progress-strip--indeterminate': max <= 0 }"
        role="progressbar" :aria-label="label || t('local.loading')" :aria-valuemin="0"
        :aria-valuemax="max > 0 ? max : undefined" :aria-valuenow="max > 0 ? completed : undefined"
    >
        <span :style="{ width: max > 0 ? `${completed / max * 100}%` : undefined }" />
    </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

const props = defineProps({
    active: { type: Boolean, default: false },
    value: { type: Number, default: 0 },
    max: { type: Number, default: 0 },
    label: { type: String, default: '' },
});
const completed = computed(() => Math.max(0, Math.min(props.value, props.max)));

const i18nMessages = {
    'zh-cn': { local: { loading: '正在加载' } },
    en: { local: { loading: 'Loading' } },
    es: { local: { loading: 'Cargando' } },
};
const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.base-progress-strip {
    background: var(--ui-border-color-light);
    height: 2px;
    inset-inline: 0;
    overflow: hidden;
    pointer-events: none;
    position: absolute;
    top: 0;
    z-index: 2;
}

.base-progress-strip > span {
    background: var(--ui-color-primary);
    display: block;
    height: 100%;
    transition: width 150ms linear;
}

.base-progress-strip--indeterminate > span {
    animation: progress-strip-slide 1.2s ease-in-out infinite;
    width: 30%;
}

@keyframes progress-strip-slide {
    from {
        transform: translateX(-100%);
    }
    to {
        transform: translateX(350%);
    }
}

@media (prefers-reduced-motion: reduce) {
    .base-progress-strip > span {
        animation: none;
        transition: none;
    }
}
</style>
