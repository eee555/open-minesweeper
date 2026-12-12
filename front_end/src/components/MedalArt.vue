<template>
    <span class="medal-graphic" :class="{ 'with-corner': cornerPlate && plate, 'is-framed': framed, 'is-pinned': pinned, 'is-locked': locked || stage === null }" :style="{ '--medal-size': `${size}px`, '--score-color': scoreColor }" role="img" :aria-label="accessibleName" :data-score-tier="tier">
        <span class="art-stage" :data-family="medalMarkFamily(series)" :data-metal="metal">
            <img v-if="src && series === MedalSeries.SAOLEI" class="medal-body" :src="src" alt="" :width="size" :height="size" decoding="async">
            <span v-else-if="src" class="mark medal-body" :style="{ maskImage: `url('${src}')` }" />
        </span>
        <span v-if="year" class="annual-year" aria-hidden="true">{{ year }}</span>
        <span v-else-if="!cornerPlate || plate" :class="cornerPlate ? 'corner-plate' : 'plate'" aria-hidden="true">
            <span v-if="difficultySrc" class="difficulty mark" :style="{ maskImage: `url('${difficultySrc}')` }" />
            <span v-if="plate" class="stage-number">{{ plate }}</span>
        </span>
    </span>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import type { PropType } from 'vue';
import { useI18n } from 'vue-i18n';

import { medalAppearance, medalScoreTier } from '@/services/medalAppearance';
import { DEFAULT_MEDAL_COLORS, medalPaletteColor } from '@/services/medalPalette';
import { medalPalette } from '@/services/medalPaletteStore';
import { medalArtMetal, medalArtPlate, medalArtUrl, medalArtYear, medalCaption, medalMarkFamily } from '@/services/medalService';
import { MedalSeries } from '@/utils/medal_const';

const props = defineProps({
    series: { type: String, required: true },
    code: { type: String, required: true },
    stage: { type: Number as PropType<number | null>, default: null },
    size: { type: Number, required: true },
    framed: { type: Boolean, default: false },
    pinned: { type: Boolean, default: false },
    locked: { type: Boolean, default: false },
    cornerPlate: { type: Boolean, default: false },
});
const appearance = computed(() => medalAppearance(props.series, props.code));
const tier = computed(() => appearance.value && medalScoreTier(props.code, props.stage));
const scoreColor = computed(() => {
    if (!appearance.value || props.stage === null) return undefined;
    const palette = medalPalette.value;
    const color = medalPaletteColor(palette, tier.value, props.code, props.stage);
    const hasOverride = Object.hasOwn(palette.stages[props.code] ?? {}, props.stage);
    if (tier.value !== undefined && !hasOverride && color === DEFAULT_MEDAL_COLORS[tier.value - 1]) {
        return `var(--mark-tier-${tier.value})`;
    }
    return color;
});
const metal = computed(() => (props.series === MedalSeries.SHAREHOLDER ? medalArtMetal(props.series, props.code, props.stage) : undefined));
const plate = computed(() => medalArtPlate(props.series, props.stage));
const year = computed(() => medalArtYear(props.series, props.code, props.stage));
const src = computed(() => medalArtUrl(props.series, props.code, props.stage));
const difficultySrc = computed(() => (appearance.value && src.value !== undefined ? `${import.meta.env.BASE_URL}assets/medals/difficulty/${appearance.value.difficulty}.webp?v=1` : undefined));
const accessibleName = computed(() => {
    const { title } = medalCaption(props.series, props.code, props.stage, locale.value);
    return tier.value !== undefined ? t('local.colorTier', { title, tier: tier.value }) : title;
});

const { t, locale } = useI18n({ messages: {
    'zh-cn': { local: { colorTier: '{title} · 色档 {tier}' } },
    en: { local: { colorTier: '{title} · Color tier {tier}' } },
    es: { local: { colorTier: '{title} · Nivel de color {tier}' } },
} });
</script>

<style scoped>
.medal-graphic {
    --mark-tier-1: #244a86;
    --mark-tier-2: #306c9b;
    --mark-tier-3: #785797;
    --mark-tier-4: #986021;
    --mark-tier-5: #b34a55;
    --mark-ability: #216891;
    --mark-novice: #247267;
    --mark-commemorative: #935d22;
    --mark-silver: #607080;
    --mark-bronze: #915034;
    position: relative;
    display: inline-grid;
    justify-items: center;
    width: max-content;
    min-width: var(--medal-size);
    line-height: 0;
    flex-shrink: 0;
}
html.dark .medal-graphic {
    --mark-tier-1: #83a7ea;
    --mark-tier-2: #71b4e6;
    --mark-tier-3: #ccb8e3;
    --mark-tier-4: #f2ce9b;
    --mark-tier-5: #ee8b98;
    --mark-ability: #84c9f2;
    --mark-novice: #8ad6be;
    --mark-commemorative: #eabc72;
    --mark-silver: #bdcbd9;
    --mark-bronze: #dca887;
}
.with-corner {
    grid-template-columns: var(--medal-size) auto;
    column-gap: 2px;
}
.art-stage {
    display: block;
    width: var(--medal-size);
    height: var(--medal-size);
}
.art-stage, .difficulty {
    color: var(--score-color, var(--mark-ability));
}
.art-stage[data-family=novice] {
    color: var(--mark-novice);
}
.art-stage[data-family=commemorative] {
    color: var(--mark-commemorative);
}
.art-stage[data-metal=i] {
    color: var(--mark-silver);
}
.art-stage[data-metal=b] {
    color: var(--mark-bronze);
}
.medal-body {
    display: block;
    width: 100%;
    height: 100%;
}
.mark {
    background-color: currentColor;
    mask-position: center;
    mask-size: contain;
    mask-repeat: no-repeat;
}
.plate, .corner-plate, .annual-year {
    color: var(--ui-text-color-primary);
    font-family: Arial, 'Segoe UI', sans-serif;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
}
.plate, .corner-plate {
    display: flex;
    align-items: center;
    gap: 2px;
}
.plate {
    justify-content: center;
    min-height: 21px;
    font-size: 14px;
    line-height: 16px;
}
.corner-plate {
    flex-direction: column;
    align-self: end;
    align-items: flex-start;
    font-size: 11px;
    line-height: 13px;
}
.difficulty {
    flex: none;
    width: 14px;
    height: 14px;
}
.annual-year {
    font-size: clamp(10px, calc(var(--medal-size) * .24), 16px);
    line-height: 1.2;
}
.is-locked {
    opacity: .45;
}
.is-framed {
    background: var(--ui-fill-color-blank);
}
.is-framed::after {
    content: '';
    position: absolute;
    inset: 0;
    box-sizing: border-box;
    border: 1px solid var(--ui-border-color);
    pointer-events: none;
}
.is-pinned::after {
    border: 3px solid var(--ui-color-primary);
}
</style>
