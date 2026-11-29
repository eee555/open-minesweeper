<template>
    <div>
        {{ t('local.line1', { format: formatName, rule: ruleText }) }}
    </div>
    <div>
        {{ t('local.line2') }}
    </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import type { PropType } from 'vue';
import { useI18n } from 'vue-i18n';

import { Tournament } from '@/utils/tournaments';
import { weeklyFormatNames, WeeklyTournamentFormat } from '@/utils/weeklyFormat';

const props = defineProps({ tournamentFormat: { type: String as PropType<WeeklyTournamentFormat>, default: WeeklyTournamentFormat.Classic } });
const formatName = computed(() => Tournament.getLocalString(weeklyFormatNames[props.tournamentFormat], locale.value));
const ruleText = computed(() => t(`local.rule.${props.tournamentFormat}`));

const i18nMessages = {
    'zh-cn': { local: {
        line1: '本场为{format}赛制，只统计{rule}的录像。在比赛期间任选2小时参赛。参赛后2小时区间内上传（以服务器接收时间为准）的合格录像中，取成绩最好的5局中级、2局高级，计算总成绩。',
        line2: '局数不够的，中级按照60秒，高级按照240秒补全。',
        rule: {
            c: '@:{\'mode.std\'}模式（包括 NF）',
            n: '@:{\'mode.std\'}模式，且有效右键为 0（NF）',
            q: '@:{\'mode.code06\'}模式（包括 NF；不同于@:{\'mode.code05\'}）',
            f: '@:{\'mode.code06\'}模式，且有效右键为 0（NF；不同于@:{\'mode.code05\'}）',
        },
    } },
    en: { local: {
        line1: 'Format: {format}. Only replays in {rule} count. Choose any 2-hour interval during the tournament. Among eligible videos received by the server within 2 hours after registration, sum up the best 5 intermediate games and 2 expert games.',
        line2: 'The default scores are 60s for intermediate and 240s for expert, when there are not enough games uploaded.',
        rule: {
            c: '@:{\'mode.std\'} mode (NF included)',
            n: '@:{\'mode.std\'} mode with 0 effective right clicks (NF)',
            q: '@:{\'mode.code06\'} mode (NF included; distinct from @:{\'mode.code05\'})',
            f: '@:{\'mode.code06\'} mode with 0 effective right clicks (NF; distinct from @:{\'mode.code05\'})',
        },
    } },
    es: { local: {
        line1: 'Formato: {format}. Solo se cuentan las repeticiones en {rule}. Elige cualquier intervalo de 2 horas durante el torneo. Entre los videos válidos recibidos por el servidor durante las 2 horas tras el registro, suma los 5 mejores juegos intermedios y 2 juegos expertos.',
        line2: 'Los puntajes por defecto son de 60 segundos para intermedios y 240 segundos para expertos, cuando no hay suficientes juegos subidos.',
        rule: {
            c: 'modo @:{\'mode.std\'} (NF incluido)',
            n: 'modo @:{\'mode.std\'} con 0 clics derechos efectivos (NF)',
            q: 'modo @:{\'mode.code06\'} (NF incluido; distinto del @:{\'mode.code05\'})',
            f: 'modo @:{\'mode.code06\'} con 0 clics derechos efectivos (NF; distinto del @:{\'mode.code05\'})',
        },
    } },
};

const { t, locale } = useI18n({ messages: i18nMessages });
</script>
