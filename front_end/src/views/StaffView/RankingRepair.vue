<template>
    <form class="ranking-repair" @submit.prevent="rebuild">
        <label>
            {{ t('local.ranking') }}
            <select v-model="rankingName" class="base-select" :aria-label="t('local.ranking')" :disabled="working">
                <option value="saolei">{{ t('local.standard') }}</option>
                <option value="saolei_nf">{{ t('local.nf') }}</option>
                <option value="strict_ng">{{ t('local.strictNg') }}</option>
                <option value="strict_ng_nf">{{ t('local.strictNgNF') }}</option>
                <option value="top1">Top1</option>
                <option value="top1_nf">Top1 (NF)</option>
                <option value="thrp">{{ t('prop.thrp') }}</option>
                <option value="thrp_rkc">{{ t('mode.code10') }} {{ t('prop.thrp') }}</option>
                <option value="nf_ioe">NF IOE</option>
                <option value="tpe">TPE</option>
                <option value="path">Path</option>
                <option value="pb_derived">{{ t('local.pbDerived') }}</option>
            </select>
        </label>
        <label>
            {{ t('local.stat') }}
            <select v-if="rankingName === 'thrp'" v-model="thrpStat" class="base-select" :aria-label="t('local.stat')" :disabled="working">
                <option v-for="field in thrpStats" :key="field" :value="field">{{ field === 'e_nf' ? `${t('level.e')} NF` : t(`level.${field}`) }}</option>
            </select>
            <select v-else-if="rankingName === 'thrp_rkc'" v-model="thrpRKCStat" class="base-select" :aria-label="t('local.stat')" :disabled="working">
                <option v-for="field in thrpNormalStats" :key="field" :value="field">{{ t(`level.${field}`) }}</option>
            </select>
            <select v-else-if="rankingName === 'nf_ioe'" v-model="ioeStat" class="base-select" :aria-label="t('local.stat')" :disabled="working">
                <option v-for="field in nfIOEStats" :key="field" :value="field">{{ t(`level.${field}`) }}</option>
            </select>
            <select v-else-if="rankingName === 'tpe'" v-model="tpeStat" class="base-select" :aria-label="t('local.stat')" :disabled="working">
                <option v-for="column in tpeColumns" :key="column.stat" :value="column.stat">{{ t(`level.${column.level}`) }} {{ column.metric }}</option>
            </select>
            <select v-else-if="rankingName === 'path'" v-model="pathStat" class="base-select" :aria-label="t('local.stat')" :disabled="working">
                <option v-for="column in pathColumns" :key="column.stat" :value="column.stat">{{ t(`level.${column.level}`) }} {{ column.label }}</option>
            </select>
            <select v-else-if="isTop1" v-model="top1Stat" class="base-select" :aria-label="t('local.stat')" :disabled="working">
                <option v-for="column in top1Columns" :key="column.field" :value="column.field">{{ t(`level.${column.level}`) }} {{ t(`prop.${topStatNames[column.stat]}`) }}</option>
            </select>
            <span v-else-if="rankingName === 'pb_derived'" class="text-secondary">{{ t('local.allDerivedFields') }}</span>
            <select v-else v-model="stat" class="base-select" :aria-label="t('local.stat')" :disabled="working">
                <option v-for="field in fields" :key="field" :value="field">{{ t(`local.${field}`) }}</option>
            </select>
        </label>
        <label>
            {{ t('prop.userId') }}
            <ElInputNumber v-model="userId" :aria-label="t('prop.userId')" :min="1" :precision="0" :controls="false" :disabled="working" />
        </label>
        <BaseButton native-type="submit" :disabled="!canRebuild" :loading="working">
            <template #icon>
                <i class="pi pi-refresh" aria-hidden="true" />
            </template>
            {{ t('local.rebuild') }}
        </BaseButton>
    </form>
    <output v-if="result" class="text" aria-live="polite">
        {{ t('local.completed', { stat: selectedLabel, value: result.value }) }}
        <span v-if="result.videoId">{{ t('local.videoId', { id: result.videoId }) }}</span>
    </output>
</template>

<script setup lang="ts">
import { ElInputNumber } from 'element-plus';
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import BaseButton from '@/components/common/BaseButton.vue';
import { actionSuccessNotification, httpErrorNotification } from '@/components/Notifications';
import { formatNFIOEValue, nfIOEStats, nfIOEVideoId, rebuildNFIOERecord } from '@/services/nfIOERankingService';
import type { NFIOEStat } from '@/services/nfIOERankingService';
import { formatPathValue, pathColumns, pathVideoId, rebuildPathRecord } from '@/services/pathRankingService';
import type { PathStat } from '@/services/pathRankingService';
import { rebuildDerivedPlayer } from '@/services/pbDerivedService';
import type { SaoleiField, SaoleiRankingName } from '@/services/saoleiRankingService';
import { formatSaoleiValue, rebuildSaoleiRecord, saoleiFields, saoleiVideoId } from '@/services/saoleiRankingService';
import type { StrictNgRankingName } from '@/services/strictNgRankingService';
import { formatStrictNgValue, rebuildStrictNgRecord, strictNgFields, strictNgVideoId } from '@/services/strictNgRankingService';
import { formatThrpValue, rebuildThrpRecord, thrpNormalStats, thrpStats, thrpVideoId } from '@/services/thrpRankingService';
import type { ThrpNormalStat, ThrpStat } from '@/services/thrpRankingService';
import { rebuildThrpRKCRecord } from '@/services/thrpRKCRankingService';
import { formatTop1Value, rebuildTop1Record, top1Columns, top1VideoId } from '@/services/top1RankingService';
import type { Top1Field } from '@/services/top1RankingService';
import { topStatNames } from '@/services/topRankingService';
import { formatTPEValue, rebuildTPERecord, tpeColumns, tpeVideoId } from '@/services/tpeRankingService';
import type { TPEStat } from '@/services/tpeRankingService';

const rankingName = ref<SaoleiRankingName | StrictNgRankingName | 'top1' | 'top1_nf' | 'thrp' | 'thrp_rkc' | 'nf_ioe' | 'tpe' | 'path' | 'pb_derived'>('saolei');
const stat = ref<SaoleiField>('bt');
const thrpStat = ref<ThrpStat>('b');
const thrpRKCStat = ref<ThrpNormalStat>('b');
const ioeStat = ref<NFIOEStat>('b');
const tpeStat = ref<TPEStat>('i');
const pathStat = ref<PathStat>('sum_epath');
const top1Stat = ref<Top1Field>('sumt');
const userId = ref<number>();
const working = ref(false);
const result = ref<{ value: string; videoId?: number }>();
const canRebuild = computed(() => userId.value !== undefined && Number.isSafeInteger(userId.value) && userId.value > 0);
const isStrictNg = computed(() => rankingName.value === 'strict_ng' || rankingName.value === 'strict_ng_nf');
const isTop1 = computed(() => rankingName.value === 'top1' || rankingName.value === 'top1_nf');
const fields = computed(() => (isStrictNg.value ? strictNgFields : saoleiFields));
const selectedLabel = computed(() => {
    if (isTop1.value) {
        const column = top1Columns.find((item) => item.field === top1Stat.value);
        return column ? `${t(`level.${column.level}`)} ${t(`prop.${topStatNames[column.stat]}`)}` : top1Stat.value;
    }
    if (rankingName.value === 'pb_derived') return t('local.pbDerived');
    if (rankingName.value === 'nf_ioe') return t(`level.${ioeStat.value}`);
    if (rankingName.value === 'path') {
        const column = pathColumns.find((item) => item.stat === pathStat.value);
        return column ? `${t(`level.${column.level}`)} ${column.label}` : pathStat.value;
    }
    if (rankingName.value === 'tpe') {
        const column = tpeColumns.find((item) => item.stat === tpeStat.value);
        return column ? `${t(`level.${column.level}`)} ${column.metric}` : tpeStat.value;
    }
    if (rankingName.value === 'thrp') return thrpStat.value === 'e_nf' ? `${t('level.e')} NF` : t(`level.${thrpStat.value}`);
    if (rankingName.value === 'thrp_rkc') return t(`level.${thrpRKCStat.value}`);
    return t(`local.${stat.value}`);
});

watch([rankingName, stat, thrpStat, thrpRKCStat, ioeStat, tpeStat, pathStat, top1Stat, userId], () => {
    result.value = undefined;
});

async function rebuild() {
    if (!canRebuild.value || working.value || userId.value === undefined) return;
    working.value = true;
    result.value = undefined;
    try {
        if (rankingName.value === 'top1' || rankingName.value === 'top1_nf') {
            const column = top1Columns.find((item) => item.field === top1Stat.value);
            if (!column) return;
            const nf = rankingName.value === 'top1_nf';
            const record = await rebuildTop1Record(userId.value, column.level, column.stat, nf);
            result.value = { value: formatTop1Value(record.records, nf, column.level, column.stat), videoId: top1VideoId(record.records, nf, column.level, column.stat) };
        } else if (rankingName.value === 'pb_derived') {
            const record = await rebuildDerivedPlayer(userId.value);
            result.value = { value: t('local.derivedFields', { count: record.fields }) };
        } else if (rankingName.value === 'thrp') {
            const record = await rebuildThrpRecord(userId.value, thrpStat.value);
            result.value = { value: formatThrpValue(record, thrpStat.value), videoId: thrpVideoId(record, thrpStat.value) };
        } else if (rankingName.value === 'thrp_rkc') {
            const record = await rebuildThrpRKCRecord(userId.value, thrpRKCStat.value);
            result.value = { value: formatThrpValue(record, thrpRKCStat.value), videoId: thrpVideoId(record, thrpRKCStat.value) };
        } else if (rankingName.value === 'nf_ioe') {
            const record = await rebuildNFIOERecord(userId.value, ioeStat.value);
            result.value = { value: formatNFIOEValue(record, ioeStat.value), videoId: nfIOEVideoId(record, ioeStat.value) };
        } else if (rankingName.value === 'tpe') {
            const record = await rebuildTPERecord(userId.value, tpeStat.value);
            result.value = { value: formatTPEValue(record, tpeStat.value), videoId: tpeVideoId(record, tpeStat.value) };
        } else if (rankingName.value === 'path') {
            const record = await rebuildPathRecord(userId.value, pathStat.value);
            result.value = { value: formatPathValue(record, pathStat.value), videoId: pathVideoId(record, pathStat.value) };
        } else if (rankingName.value === 'strict_ng' || rankingName.value === 'strict_ng_nf') {
            const record = await rebuildStrictNgRecord(userId.value, rankingName.value, stat.value);
            result.value = { value: formatStrictNgValue(record, stat.value), videoId: strictNgVideoId(record, stat.value) };
        } else {
            const record = await rebuildSaoleiRecord(userId.value, rankingName.value, stat.value);
            result.value = { value: formatSaoleiValue(record, stat.value), videoId: saoleiVideoId(record, stat.value) };
        }
        actionSuccessNotification();
    } catch (error) {
        httpErrorNotification(error);
    } finally {
        working.value = false;
    }
}

const i18nMessages = {
    'zh-cn': { local: {
        ranking: '大榜',
        stat: '小榜',
        standard: '@:{\'ranking.saolei.title\'}（普通）',
        nf: '@:{\'ranking.saolei.title\'}（NF）',
        strictNg: '@:{\'ranking.strict_ng.title\'}（普通）',
        strictNgNF: '@:{\'ranking.strict_ng.title\'}（NF）',
        pbDerived: 'PB 衍生榜',
        allDerivedFields: '全部衍生小榜',
        derivedFields: '重建 {count} 项成绩',
        rebuild: '重建纪录',
        completed: '重建完成：{stat} {value}',
        videoId: '，录像 ID {id}',
        bt: '初级 Time',
        bb: '初级 3BV/s',
        it: '中级 Time',
        ib: '中级 3BV/s',
        et: '高级 Time',
        eb: '高级 3BV/s',
        sumt: 'Time 总和',
        sumb: '3BV/s 总和',
    } },
    en: { local: {
        ranking: 'Ranking',
        stat: 'Statistic',
        standard: '@:ranking.saolei.title (Standard)',
        nf: '@:ranking.saolei.title (NF)',
        strictNg: '@:ranking.strict_ng.title (Standard)',
        strictNgNF: '@:ranking.strict_ng.title (NF)',
        pbDerived: 'PB derived',
        allDerivedFields: 'All derived fields',
        derivedFields: 'Rebuilt {count} fields',
        rebuild: 'Rebuild record',
        completed: 'Rebuild complete: {stat} {value}',
        videoId: ', video ID {id}',
        bt: 'Beginner Time',
        bb: 'Beginner 3BV/s',
        it: 'Intermediate Time',
        ib: 'Intermediate 3BV/s',
        et: 'Expert Time',
        eb: 'Expert 3BV/s',
        sumt: 'Time Sum',
        sumb: '3BV/s Sum',
    } },
    es: { local: {
        ranking: 'Clasificación',
        stat: 'Estadística',
        standard: '@:ranking.saolei.title (Estándar)',
        nf: '@:ranking.saolei.title (NF)',
        strictNg: '@:ranking.strict_ng.title (Estándar)',
        strictNgNF: '@:ranking.strict_ng.title (NF)',
        pbDerived: 'Derivada de PB',
        allDerivedFields: 'Todos los campos derivados',
        derivedFields: 'Reconstruidos {count} campos',
        rebuild: 'Reconstruir registro',
        completed: 'Reconstrucción completada: {stat} {value}',
        videoId: ', ID de video {id}',
        bt: 'Tiempo en principiante',
        bb: '3BV/s en principiante',
        it: 'Tiempo en intermedio',
        ib: '3BV/s en intermedio',
        et: 'Tiempo en experto',
        eb: '3BV/s en experto',
        sumt: 'Suma de tiempos',
        sumb: 'Suma de 3BV/s',
    } },
};

const { t } = useI18n({ messages: i18nMessages });
</script>

<style scoped>
.ranking-repair {
    display: flex;
    align-items: end;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 8px;
}

label {
    display: grid;
    gap: 4px;
    width: 220px;
    max-width: 100%;
}
</style>
