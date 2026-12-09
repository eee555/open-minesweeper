<template>
    <ClassicSummary :videos="videos" :sum-by="efficiencyScore" />
</template>

<script setup lang="ts">
import ClassicSummary from '@/components/visualization/WeeklyPersonalSummary/Classic.vue';
import type { VideoAbstract } from '@/utils/videoabstract';
import { weeklyEffVideoScore } from '@/utils/weeklyEff';

defineProps({ videos: { type: Array<VideoAbstract>, required: true } });

function efficiencyScore(video: VideoAbstract): number {
    return weeklyEffVideoScore(video) * 1000;
}
</script>
