<template>
    <ElTabPane class="home-news-pane" :label="label" :name="category" lazy>
        <div v-loading="loading" class="news-body">
            <div v-if="!loading && !events.length" class="news-empty text-secondary">
                {{ t('local.empty') }}
            </div>
            <ul v-else-if="events.length" class="news-list">
                <li v-for="event in events" :key="event.id" class="news-item" :data-cy="`news-${event.category}`">
                    <span class="news-time text-secondary text-small">{{ formatTime(event.occurred_at) }}</span>
                    <span class="news-sentence">
                        <template v-if="event.category === 'pb'">
                            <PlayerName class="news-player" :user-id="event.player_id" />
                            <I18nT :keypath="event.payload.old ? 'local.pbImproved' : 'local.pbFirst'" scope="parent">
                                <template #field><NewsRankingLink :to="newsRankingLink(event)">{{ formatPBField(event.payload.field) }}</NewsRankingLink></template>
                            </I18nT>
                            <template v-if="event.payload.old"><VideoPreviewLink :id="event.payload.old.video_id">{{ formatTimeValue(event.payload.old.timems) }}</VideoPreviewLink>({{ formatRank(event.payload.old.rank) }}) → </template><VideoPreviewLink :id="event.payload.new.video_id">{{ formatTimeValue(event.payload.new.timems) }}</VideoPreviewLink>({{ formatRank(event.payload.new.rank) }})
                        </template>
                        <template v-else-if="event.category === 'eff'">
                            <PlayerName class="news-player" :user-id="event.player_id" />
                            <I18nT :keypath="event.payload.old ? 'local.effImproved' : 'local.effFirst'" scope="parent">
                                <template #field><NewsRankingLink :to="newsRankingLink(event)">{{ formatEffField(event.payload.field) }}</NewsRankingLink></template>
                            </I18nT>
                            <template v-if="event.payload.old"><VideoPreviewLink v-if="event.payload.old.video_id !== null" :id="event.payload.old.video_id">{{ formatEffValue(event.payload.old, event.payload.field) }}</VideoPreviewLink><template v-else>{{ formatEffValue(event.payload.old, event.payload.field) }}</template>({{ formatRank(event.payload.old.rank) }}) → </template><VideoPreviewLink v-if="event.payload.new.video_id !== null" :id="event.payload.new.video_id">{{ formatEffValue(event.payload.new, event.payload.field) }}</VideoPreviewLink><template v-else>{{ formatEffValue(event.payload.new, event.payload.field) }}</template>({{ formatRank(event.payload.new.rank) }})
                        </template>
                        <I18nT v-else-if="event.category === 'lsf'" :keypath="event.payload.old ? 'local.lsfOfPlayer' : 'local.lsfFirstOfPlayer'" scope="parent">
                            <template #videos><template v-for="(id, index) in event.payload.video_ids" :key="id">{{ index ? ' ' : '' }}<VideoPreviewLink :id="id">#{{ id }}</VideoPreviewLink></template></template>
                            <template #player><PlayerName class="news-player" :user-id="event.player_id" /></template>
                            <template #field><NewsRankingLink :to="newsRankingLink(event)">LSF</NewsRankingLink></template>
                            <template #oldLsf>{{ formatLsfValue(event.payload.old?.lsf ?? 0) }}</template>
                            <template #oldRank>{{ formatRank(event.payload.old?.rank ?? null) }}</template>
                            <template #newLsf>{{ formatLsfValue(event.payload.new.lsf) }}</template>
                            <template #newRank>{{ formatRank(event.payload.new.rank) }}</template>
                        </I18nT>
                        <template v-else-if="event.category === 'strict_ng'">
                            <PlayerName class="news-player" :user-id="event.player_id" />
                            <I18nT :keypath="event.payload.old ? 'local.effImproved' : 'local.effFirst'" scope="parent">
                                <template #field><NewsRankingLink :to="newsRankingLink(event)">{{ formatStrictField(event.payload) }}</NewsRankingLink></template>
                            </I18nT>
                            <template v-if="event.payload.old"><VideoPreviewLink :id="event.payload.old.video_id">{{ formatStrictValue(event.payload.old.value, event.payload.field) }}</VideoPreviewLink>({{ formatRank(event.payload.old.rank) }}) → </template><VideoPreviewLink :id="event.payload.new.video_id">{{ formatStrictValue(event.payload.new.value, event.payload.field) }}</VideoPreviewLink>({{ formatRank(event.payload.new.rank) }})
                        </template>
                        <NewsAttachments v-if="category !== 'all'" :event="event" />
                    </span>
                </li>
            </ul>
        </div>
    </ElTabPane>
</template>

<script setup lang='ts'>
import { ElTabPane, vLoading } from 'element-plus';
import { computed, onMounted, ref, watch } from 'vue';
import { I18nT, useI18n } from 'vue-i18n';

import NewsAttachments from './NewsAttachments.vue';
import { newsRankingLink } from './newsRanking';
import NewsRankingLink from './NewsRankingLink.vue';

import PlayerName from '@/components/PlayerName.vue';
import VideoPreviewLink from '@/components/VideoPreviewLink.vue';
import i18n from '@/i18n';
import { fetchNews, formatEffValue } from '@/services/newsService';
import type { NewsCategory, NewsEvent, StrictNgNewsPayload } from '@/services/newsService';
import { pathColumns } from '@/services/pathRankingService';
import { tpeColumns } from '@/services/tpeRankingService';
import { utc_to_local_format } from '@/utils/system/tools';

const props = defineProps({
    category: { type: String, default: 'all' },
    // 未传入时视为始终激活，保持组件独立使用与单组件测试的行为。
    isActive: { type: Boolean, default: true },
});
const category = computed(() => props.category as NewsCategory);

const events = ref<NewsEvent[]>([]);
const loading = ref(false);
const loaded = ref(false);

function ensureLoaded() {
    if (props.isActive && !loaded.value) void refresh();
}

onMounted(ensureLoaded);
watch(() => props.isActive, ensureLoaded);

async function refresh() {
    if (loading.value) return;
    loading.value = true;
    // 请求发出即标记，避免来回切换 tab 时重复请求；手动刷新不受此标记限制。
    loaded.value = true;
    try {
        events.value = await fetchNews(category.value);
    } catch {
        events.value = [];
    } finally {
        loading.value = false;
    }
}

// 刷新按钮位于父级 tab 头部右侧，只调用当前激活 tab 的 refresh。
defineExpose({ refresh, loading });

function formatTime(timestamp: number): string {
    return utc_to_local_format(new Date(timestamp).toISOString());
}

function formatTimeValue(timems: number): string {
    return (timems / 1000).toFixed(3);
}

function formatLsfValue(lsf: number): string {
    return lsf.toFixed(2);
}

function formatRank(rank: number | null): string {
    return rank === null ? '--' : String(rank);
}

function formatPBField(field: string): string {
    const [mode, level, bv] = field.split(':');
    const levelName = i18n.global.t(`level.${level}`);
    const separator = i18n.global.locale.value.startsWith('zh') ? '' : ' ';
    // 中文示例「高级150NFPB」：NF 紧跟 BV 后直接接 PB；标准模式不标注，英文保持分词。
    const nf = mode === 'nf' ? `${separator}NF` : '';
    return t('local.pbField', { field: `${levelName}${separator}${bv}${nf}` });
}

function formatEffField(field: string): string {
    const [ranking, stat] = field.split(':');
    const separator = i18n.global.locale.value.startsWith('zh') ? '' : ' ';
    if (ranking === 'path') {
        const column = pathColumns.find((item) => item.stat === stat);
        return column ? `${column.label}${separator}${i18n.global.t(`level.${column.level}`)}` : field;
    }
    if (ranking === 'tpe') {
        const column = tpeColumns.find((item) => item.stat === stat);
        return column ? `${column.metric}${separator}${i18n.global.t(`level.${column.level}`)}` : field;
    }
    const rankingName = ranking === 'thrp_rkc'
        ? `${i18n.global.t('mode.code10')}${separator}${i18n.global.t('prop.thrp')}`
        : ranking === 'thrp' ? i18n.global.t('prop.thrp') : t('local.nfIOE');
    let statName = i18n.global.t(`level.${stat}`);
    if (stat === 'e_nf') statName = `${i18n.global.t('level.e')}${separator}${i18n.global.t('nf')}`;
    return `${rankingName}${separator}${statName}`;
}

function formatStrictValue(value: number, field: string): string {
    return field.endsWith('t') ? formatTimeValue(value) : value.toFixed(3);
}

function formatStrictField(payload: StrictNgNewsPayload): string {
    const { field: stat, ranking_name: rankingName } = payload;
    return [i18n.global.t('ranking.strict_ng.title'), rankingName === 'strict_ng_nf' ? 'NF' : '', i18n.global.t(`level.${stat[0]}`), i18n.global.t(`prop.${stat.endsWith('t') ? 'time' : 'bvs'}`)].filter(Boolean).join(' ');
}

const i18nMessages = {
    'zh-cn': { local: {
        news: '新闻',
        pb: 'PB榜',
        lsf: 'LSF',
        eff: '效率',
        nfIOE: 'NF IOE',
        empty: '暂无新闻',
        pbField: '{field}PB',
        pbImproved: '打破了{field}：',
        pbFirst: '首次取得{field}：',
        effImproved: '打破了{field}纪录：',
        effFirst: '首次取得{field}纪录：',
        lsfOfPlayer: '{videos}提升了{player}的{field}：{oldLsf}({oldRank}) → {newLsf}({newRank})',
        lsfFirstOfPlayer: '{videos}提升了{player}的{field}首次上榜：{newLsf}({newRank})',
    } },
    en: { local: {
        news: 'News',
        pb: 'PB',
        lsf: 'LSF',
        eff: 'Eff',
        nfIOE: 'NF IOE',
        empty: 'No news yet',
        pbField: '{field} PB',
        pbImproved: ' broke the {field}: ',
        pbFirst: ' set their first {field}: ',
        effImproved: ' broke the {field} record: ',
        effFirst: ' set their first {field} record: ',
        lsfOfPlayer: '{videos} raised {player}\'s {field}: {oldLsf}({oldRank}) → {newLsf}({newRank})',
        lsfFirstOfPlayer: '{videos} raised {player}\'s {field} entered the board: {newLsf}({newRank})',
    } },
    es: { local: {
        news: 'Noticias',
        pb: 'PB',
        lsf: 'LSF',
        eff: 'Ef',
        nfIOE: 'NF IOE',
        empty: 'Aún no hay noticias',
        pbField: '{field}',
        pbImproved: ' superó su marca personal de {field}: ',
        pbFirst: ' consiguió su primera marca personal de {field}: ',
        effImproved: ' batió su récord de {field}: ',
        effFirst: ' estableció su primer récord de {field}: ',
        lsfOfPlayer: '{videos} mejoró el {field} de {player}: {oldLsf} ({oldRank}) → {newLsf} ({newRank})',
        lsfFirstOfPlayer: '{videos} mejoró el {field} de {player} entró en la clasificación LSF: {newLsf} ({newRank})',
    } },
};

const { t } = useI18n({ messages: i18nMessages });
const label = computed(() => {
    const c = category.value;
    return c === 'pb' ? t('local.pb') : c === 'lsf' ? t('local.lsf') : c === 'eff' ? t('local.eff') : t('local.news');
});
</script>

<style scoped>
.news-body {
    min-width: 0;
}

.news-empty {
    display: grid;
    min-height: 200px;
    place-items: center;
}

.news-list {
    list-style: none;
    margin: 0;
    padding: 0;
}

.news-item {
    align-items: baseline;
    border-bottom: 1px solid var(--ui-border-color-lighter);
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    padding: 4px 0;
}

.news-sentence {
    flex: 1 1 240px;
    line-height: 1.6;
    min-width: 0;
    overflow-wrap: anywhere;
}
</style>
