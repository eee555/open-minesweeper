<template>
    <AllSummary :data="[summaryParticipant]" data-cy="minigsc-video-personal-summary" />
</template>

<script setup lang="ts">
import type { PropType } from 'vue';
import { computed } from 'vue';

import { calculateMiniGSCScores, MiniGSCParticipant } from '@/utils/minigsc';
import type { VideoAbstract } from '@/utils/videoabstract';
import AllSummary from '@/views/TournamentView/minigsc/AllSummary.vue';

const props = defineProps({
    videos: { type: Array as PropType<VideoAbstract[]>, default: () => [] },
    participant: { type: MiniGSCParticipant, required: true },
});

const summaryParticipant = computed(() => new MiniGSCParticipant({
    id: props.participant.id,
    user_id: props.participant.user_id,
    tournament_id: props.participant.tournament_id,
    arbiter_identifier__identifier: props.participant.arbiter_identifier__identifier,
    ...calculateMiniGSCScores(props.videos),
}));
</script>
