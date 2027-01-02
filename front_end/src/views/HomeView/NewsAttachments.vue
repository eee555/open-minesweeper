<template>
    <span v-if="rows.length" class="news-attachments" data-cy="news-attachments">
        <span v-for="row in rows" :key="row.key" class="news-attachment">
            <span><NewsRankingLink :to="row.to">{{ row.label }}</NewsRankingLink>: </span>
            <template v-if="row.old">
                <VideoPreviewLink v-if="row.old.videoId !== undefined" :id="row.old.videoId" :title="row.old.title">{{ row.old.text }}</VideoPreviewLink>
                <span v-else :title="row.old.title">{{ row.old.text }}</span>({{ formatRank(row.old.rank) }}) → </template>
            <template v-if="row.new">
                <VideoPreviewLink v-if="row.new.videoId !== undefined" :id="row.new.videoId" :title="row.new.title">{{ row.new.text }}</VideoPreviewLink>
                <span v-else :title="row.new.title">{{ row.new.text }}</span>({{ formatRank(row.new.rank) }})
            </template>
            <template v-else>--</template>
        </span>
    </span>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import type { PropType } from 'vue';
import { useI18n } from 'vue-i18n';
import type { RouteLocationRaw } from 'vue-router';

import { derivedNewsRankingLink, effNewsRankingLink, topNewsRankingLink } from './newsRanking';
import NewsRankingLink from './NewsRankingLink.vue';

import VideoPreviewLink from '@/components/VideoPreviewLink.vue';
import { formatEffValue } from '@/services/newsService';
import type { DerivedNewsChange, EffNewsPayload, NewsEvent, TopNewsChange, TopNewsValue } from '@/services/newsService';
import { derivedSegments, derivedTitle, formatDerivedValue, formatRank } from '@/services/pbDerivedService';
import type { DerivedDisplayMetric } from '@/services/pbDerivedService';
import { formatTopValue, topDisplayValue } from '@/services/topRankingService';
import type { TopStat } from '@/services/topRankingService';
import type { MS_Level } from '@/utils/ms_const';

const props = defineProps({ event: { type: Object as PropType<NewsEvent>, required: true } });
const { t } = useI18n();

interface DisplayValue {
    text: string;
    title: string;
    rank: number | null;
    videoId?: number;
}
interface AttachmentRow {
    key: string;
    label: string;
    to?: RouteLocationRaw;
    old: DisplayValue | null;
    new: DisplayValue | null;
}

function derivedRow(change: DerivedNewsChange): AttachmentRow {
    const [mode, level, part] = change.field.split(':');
    const metric = change.ranking === 'collection' ? part as DerivedDisplayMetric : change.ranking === 'skill' ? 'skill' : 'tt';
    const segment = level === 'sum' ? undefined : derivedSegments[level as MS_Level].find((item) => item.field === part);
    const label = [mode === 'nf' ? 'NF' : '', t(`level.${level}`), segment ? `${segment.start}-${segment.end}` : '', t(`derived.${metric}`)].filter(Boolean).join(' ');
    const display = (value: DerivedNewsChange['new']): DisplayValue => ({ text: formatDerivedValue(metric, value.value), title: derivedTitle(metric, value.value), rank: value.rank });
    return { key: `${change.ranking}:${change.field}`, label, to: derivedNewsRankingLink(change), old: change.old ? display(change.old) : null, new: display(change.new) };
}

function topRow(change: TopNewsChange): AttachmentRow {
    const [mode, code] = change.field.split(':');
    const level = code[0] as MS_Level;
    const stat = code[1] as TopStat;
    const property = stat === 't' ? 'time' : stat === 'b' ? 'bvs' : 'stnb';
    const label = [mode === 'nf' ? 'NF' : '', t(`level.${level}`), t(`prop.${property}`), change.kind === 'top5' ? 'Top5' : 'Top1'].filter(Boolean).join(' ');
    const display = (value: TopNewsValue): DisplayValue => ({
        text: formatTopValue(value.value, level, stat),
        title: String(topDisplayValue(value.value, level, stat)),
        rank: value.rank,
        videoId: value.video_id,
    });
    return { key: `${change.kind}:${change.field}`, label, to: topNewsRankingLink(change), old: change.old ? display(change.old) : null, new: change.new ? display(change.new) : null };
}

function sumRow(sum: EffNewsPayload): AttachmentRow {
    const display = (value: EffNewsPayload['new']): DisplayValue => ({ text: formatEffValue(value, sum.field), title: String(sum.field.startsWith('path:') ? value.value / 16 : value.value), rank: value.rank });
    return { key: sum.field, label: t('level.sum'), to: effNewsRankingLink(sum), old: sum.old ? display(sum.old) : null, new: display(sum.new) };
}

const rows = computed<AttachmentRow[]>(() => {
    const { event } = props;
    let items: AttachmentRow[] = [];
    if (event.category === 'pb' && 'derived' in event.payload) items = event.payload.derived.map(derivedRow);
    else if (event.category === 'lsf' && 'changes' in event.payload) items = event.payload.changes.map(topRow);
    else if (event.category === 'eff' && 'sum' in event.payload) items = [sumRow(event.payload.sum)];
    return items.filter(({ old, new: current }) => old?.text !== current?.text || old?.rank !== current?.rank);
});
</script>

<style scoped>
.news-attachments {
    display: block;
    margin-inline-start: 1em;
}

.news-attachment {
    display: block;
    font-size: var(--ui-font-size-small);
}
</style>
