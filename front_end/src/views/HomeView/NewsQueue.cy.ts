import NewsQueueHost from './NewsQueueHost.vue';

import $axios from '@/http';
import i18n from '@/i18n';
import type { NewsCategory, NewsEvent } from '@/services/newsService';
import { pinia } from '@/store/create';
import { hashRouter, installHashHistoryCleanup } from '@cy/support/hashHistory';
import { mockVideoInfo, seedVideoInfoCache } from '@cy/support/videoInfo';

// NewsQueue 的根元素是 <ElTabPane>，强制要求父级为 <ElTabs>。这里用一个 .vue 包裹组件
// （模板 <ElTabs><NewsQueue/></ElTabs>，与生产 HomeView/App.vue 同结构，由 Vite 编译），
// 避免 runtime-only 构建下 .ts 模板字符串无法编译、以及运行时 slots 选项的不确定性。
// NewsQueue 渲染包含 <PlayerName>，其依赖链会读取 proxy.$axios.defaults.baseURL，
// 组件测试不执行 main.ts，必须显式注入 $axios 并用 mockPlayerNameFallback 拦截其 API；
// PlayerName 的 RouterLink 还需要 vue-router 实例，故用 hashRouter 注入并清理 history。

// VideoPreviewLink 默认开启软件图标，会批量拉取录像信息；这里按事件里出现的 video id
// 提供 mock，覆盖 PB 的前后两个成绩与 LSF 的多个共同提升录像。同时把这些录像预写进
// 缓存，避免软件图标依赖跨用例共享、带 250ms 延时的批量请求队列。
function newsVideoRows(events: unknown[]): Record<string, unknown>[] {
    const ids = new Set<number>();
    const add = (value: unknown) => {
        if (typeof value === 'number' && value > 0) ids.add(value);
    };
    for (const event of events) {
        const { payload } = event as { payload?: Record<string, unknown> };
        if (payload === undefined) continue;
        for (const key of ['old', 'new']) {
            const record = payload[key];
            if (record !== null && typeof record === 'object') add((record as Record<string, unknown>).video_id);
        }
        add(payload.video_id);
        if (Array.isArray(payload.video_ids)) {
            for (const id of payload.video_ids as unknown[]) add(id);
        }
        if (Array.isArray(payload.changes)) {
            for (const change of payload.changes as { old?: { video_id?: number }; new?: { video_id?: number } }[]) {
                add(change.old?.video_id);
                add(change.new?.video_id);
            }
        }
    }
    return [...ids].map((id) => ({ id, software: 'e' }));
}

function mountNews(events: unknown[], category: NewsCategory = 'all') {
    const rows = newsVideoRows(events);
    mockVideoInfo(rows);
    seedVideoInfoCache(rows);
    cy.intercept('GET', '**/api/news/events**', { statusCode: 200, body: events }).as('news');
    cy.mockPlayerNameFallback();
    const router = hashRouter({ initialPath: '/' });
    cy.wrap(router.isReady()).then(() => {
        cy.mount(NewsQueueHost, {
            props: { category },
            global: {
                plugins: [i18n, pinia, router],
                config: { globalProperties: { $axios } },
            },
        });
    });
    cy.wait('@news');
}

describe('<NewsQueue />', () => {
    installHashHistoryCleanup();

    beforeEach(() => {
        i18n.global.locale.value = 'en';
    });

    it('renders Chinese PB and LSF sentences, including the NF marker', () => {
        i18n.global.locale.value = 'zh-cn';
        const events: NewsEvent[] = [
            {
                id: 'pb-zh',
                occurred_at: 1_000_000,
                player_id: 9,
                category: 'pb',
                payload: {
                    field: 'std:e:170',
                    old: { timems: 100000, video_id: 101, rank: 7 },
                    new: { timems: 90000, video_id: 102, rank: 6 },
                },
            },
            {
                id: 'pb-nf-zh',
                occurred_at: 1_000_000,
                player_id: 9,
                category: 'pb',
                payload: {
                    field: 'nf:e:150',
                    old: { timems: 100000, video_id: 601, rank: 7 },
                    new: { timems: 90000, video_id: 602, rank: 6 },
                },
            },
            {
                id: 'lsf-zh',
                occurred_at: 1_000_000,
                player_id: 42,
                category: 'lsf',
                payload: {
                    video_id: 12345,
                    video_ids: [12345],
                    old: { lsf: 1234, rank: 5 },
                    new: { lsf: 1235, rank: 4 },
                },
            },
        ];
        mountNews(events);
        cy.get('[data-cy=news-pb]').eq(0).should('contain.text', '打破了高级170PB：100.000(7) → 90.000(6)');
        cy.get('[data-cy=news-pb]').eq(1).should('contain.text', '打破了高级150NFPB：100.000(7) → 90.000(6)');
        cy.get('[data-cy=news-lsf]').should('contain.text', '#12345提升了');
        cy.get('[data-cy=news-lsf]').should('contain.text', '的LSF：1234.00(5) → 1235.00(4)');
    });

    it('labels NF PB news while keeping standard PB wording unchanged', () => {
        const events: NewsEvent[] = [
            {
                id: 'pb-nf',
                occurred_at: 1_000_000,
                player_id: 9,
                category: 'pb',
                payload: {
                    field: 'nf:e:170',
                    old: null,
                    new: { timems: 90000, video_id: 701, rank: 6 },
                },
            },
            {
                id: 'pb-std',
                occurred_at: 1_000_000,
                player_id: 10,
                category: 'pb',
                payload: {
                    field: 'std:b:10',
                    old: null,
                    new: { timems: 12340, video_id: 702, rank: 3 },
                },
            },
        ];
        mountNews(events);
        cy.get('[data-cy=news-pb]').should('have.length', 2);
        cy.get('[data-cy=news-pb]').eq(0).should('contain.text', 'set their first Expert 170 NF PB: 90.000(6)');
        cy.get('[data-cy=news-pb]').eq(1).should('contain.text', 'set their first Beginner 10 PB: 12.340(3)');
        cy.get('[data-cy=news-pb]').eq(0).find('.news-ranking-link').should('have.attr', 'href', '#/ranking/speed/pb?level=e&bv=170&nf=1&page=1&page_size=20');
    });

    it('links every replay that jointly raised the LSF and formats values to two decimals', () => {
        const events: NewsEvent[] = [{
            id: 'lsf-1',
            occurred_at: 1_000_000,
            player_id: 42,
            category: 'lsf',
            payload: {
                video_id: 8001,
                video_ids: [8001, 8002, 8003],
                old: { lsf: 1.0, rank: 5 },
                new: { lsf: 2.0, rank: 1 },
            },
        }];
        mountNews(events);
        cy.get('[data-cy=news-lsf] .news-sentence .video-preview-link').should('have.length', 3);
        cy.get('[data-cy=news-lsf] .news-sentence .video-preview-link').eq(0).
            should('contain.text', '#8001').
            and('have.attr', 'href', '#/video/8001');
        cy.get('[data-cy=news-lsf] .news-sentence .video-preview-link').eq(1).
            should('contain.text', '#8002').
            and('have.attr', 'href', '#/video/8002');
        cy.get('[data-cy=news-lsf] .news-sentence .video-preview-link').eq(2).
            should('contain.text', '#8003').
            and('have.attr', 'href', '#/video/8003');
        cy.get('[data-cy=news-lsf]').should('contain.text', '1.00(5) → 2.00(1)');
    });

    it('links both PB times to their own replays and opens the ranking at the recorded new rank', () => {
        const events: NewsEvent[] = [{
            id: 'pb-1',
            occurred_at: 1_000_000,
            player_id: 9,
            category: 'pb',
            payload: {
                field: 'std:e:236',
                old: { timems: 40000, video_id: 201, rank: 81 },
                new: { timems: 35000, video_id: 202, rank: 63 },
            },
        }];
        mountNews(events);
        cy.get('[data-cy=news-pb] .news-sentence .video-preview-link').should('have.length', 2);
        cy.get('[data-cy=news-pb] .news-sentence .video-preview-link').eq(0).
            should('contain.text', '40.000').
            and('have.attr', 'href', '#/video/201');
        cy.get('[data-cy=news-pb] .news-sentence .video-preview-link').eq(1).
            should('contain.text', '35.000').
            and('have.attr', 'href', '#/video/202');
        cy.get('[data-cy=news-pb]').should('contain.text', '40.000(81) → 35.000(63)');
        const target = '#/ranking/speed/pb?level=e&bv=236&nf=0&page=4&page_size=20';
        cy.get('[data-cy=news-pb] .news-ranking-link').should('have.text', 'Expert 236 PB').and('have.attr', 'href', target).click();
        cy.location('hash').should('equal', target);
        cy.get('@news.all').should('have.length', 1);
    });

    it('renders efficiency news in the PB sentence shape with per-record replay links', () => {
        i18n.global.locale.value = 'zh-cn';
        const events: NewsEvent[] = [
            {
                id: 'eff-1',
                occurred_at: 1_000_000,
                player_id: 9,
                category: 'eff',
                payload: {
                    field: 'thrp:e',
                    old: { value: 0.8, video_id: 301, rank: 7, count: null, timems: null },
                    new: { value: 0.9, video_id: 302, rank: 6, count: null, timems: null },
                },
            },
            {
                id: 'eff-2',
                occurred_at: 1_000_000,
                player_id: 10,
                category: 'eff',
                payload: {
                    field: 'tpe:sum',
                    old: null,
                    new: { value: 1.5, video_id: null, rank: 2, count: null, timems: null },
                },
            },
            {
                id: 'eff-tpe',
                occurred_at: 1_000_000,
                player_id: 9,
                category: 'eff',
                payload: {
                    field: 'tpe:e',
                    old: { value: 50, video_id: 601, rank: 5, count: null, timems: null },
                    new: { value: 40, video_id: 602, rank: 2, count: null, timems: null },
                },
            },
        ];
        mountNews(events);
        cy.get('[data-cy=news-eff]').eq(0).should('contain.text', '打破了ThrP高级纪录：0.800(7) → 0.900(6)');
        cy.get('[data-cy=news-eff]').eq(0).find('.video-preview-link').should('have.length', 2);
        cy.get('[data-cy=news-eff]').eq(0).find('.video-preview-link').eq(0).
            should('contain.text', '0.800').
            and('have.attr', 'href', '#/video/301');
        cy.get('[data-cy=news-eff]').eq(0).find('.video-preview-link').eq(1).
            should('contain.text', '0.900').
            and('have.attr', 'href', '#/video/302');
        cy.get('[data-cy=news-eff]').eq(1).should('contain.text', '首次取得TPE总计纪录：1.500(2)');
        cy.get('[data-cy=news-eff]').eq(1).find('.video-preview-link').should('not.exist');
        cy.get('[data-cy=news-eff]').eq(0).find('.news-ranking-link').should('have.attr', 'href', '#/ranking/efficiency/thrp?sort=e&page=1&page_size=20');
        cy.get('[data-cy=news-eff]').eq(1).find('.news-ranking-link').should('have.attr', 'href', '#/ranking/efficiency/tpe?sort=sum&page=1&page_size=20');
        cy.get('[data-cy=news-eff]').eq(2).should('contain.text', '打破了TPE高级纪录：50.000(5) → 40.000(2)');
        cy.get('[data-cy=news-eff]').should('have.length', 3);
    });

    it('keeps perfect game counts and comparison times in efficiency news', () => {
        const events: NewsEvent[] = [
            {
                id: 'eff-nf-count',
                occurred_at: 1_000_000,
                player_id: 9,
                category: 'eff',
                payload: {
                    field: 'thrp:e_nf',
                    old: { value: 1.0, video_id: 501, rank: 3, count: 1, timems: null },
                    new: { value: 1.0, video_id: 504, rank: 1, count: 2, timems: null },
                },
            },
            {
                id: 'eff-ioe-time',
                occurred_at: 1_000_000,
                player_id: 10,
                category: 'eff',
                payload: {
                    field: 'nf_ioe:e',
                    old: { value: 1.0, video_id: 502, rank: 5, count: null, timems: 10000 },
                    new: { value: 1.0, video_id: 503, rank: 2, count: null, timems: 9000 },
                },
            },
        ];
        mountNews(events);
        cy.get('[data-cy=news-eff]').eq(0).should('contain.text', '1.000(3) → 1 x 2(1)');
        cy.get('[data-cy=news-eff]').eq(1).should('contain.text', '1.000 (10.000)(5) → 1.000 (9.000)(2)');
        cy.get('[data-cy=news-eff]').eq(0).find('.news-ranking-link').should('have.attr', 'href', '#/ranking/efficiency/thrp?sort=e_nf&page=1&page_size=20');
        cy.get('[data-cy=news-eff]').eq(1).find('.news-ranking-link').should('have.attr', 'href', '#/ranking/efficiency/nf-ioe?sort=e&page=1&page_size=20');
    });

    it('formats efficiency field names in English', () => {
        const events: NewsEvent[] = [{
            id: 'eff-en',
            occurred_at: 1_000_000,
            player_id: 9,
            category: 'eff',
            payload: {
                field: 'thrp:e_nf',
                old: null,
                new: { value: 1.0, video_id: 401, rank: 1, count: 1, timems: null },
            },
        }, {
            id: 'eff-rkc-en',
            occurred_at: 1_000_000,
            player_id: 9,
            category: 'eff',
            payload: { field: 'thrp_rkc:i', old: null, new: { value: 1.3, video_id: 402, rank: 1, count: null, timems: null } },
        }];
        mountNews(events);
        cy.get('[data-cy=news-eff]').eq(0).should('contain.text', 'set their first ThrP Expert NF record: 1.000(1)');
        cy.get('[data-cy=news-eff]').eq(1).should('contain.text', 'set their first Lucky ThrP Intermediate record: 1.300(1)');
        cy.get('[data-cy=news-eff]').eq(1).find('.news-ranking-link').should('have.attr', 'href', '#/ranking/efficiency/thrp-rkc?sort=i&page=1&page_size=20');
    });

    it('labels Path metrics and sums without NF IOE formatting and preserves zero', () => {
        const events: NewsEvent[] = ['e_cpath', 'sum_epath'].map((stat, index) => ({
            id: `path-${index}`,
            occurred_at: 1_000_000,
            player_id: 9,
            category: 'eff',
            payload: {
                field: `path:${stat}`,
                old: { value: 197.53072, video_id: index === 0 ? 801 : null, rank: 2, count: null, timems: null },
                new: { value: 0, video_id: index === 0 ? 802 : null, rank: 1, count: null, timems: null },
            },
        }));
        mountNews(events);
        cy.get('[data-cy=news-eff]').eq(0).should('contain.text', 'CPath Expert record: 12.346(2) → 0.000(1)').find('.video-preview-link').should('have.length', 2);
        cy.get('[data-cy=news-eff]').eq(1).should('contain.text', 'EPath Sum record: 12.346(2) → 0.000(1)').find('.video-preview-link').should('not.exist');
        cy.get('[data-cy=news-eff]').eq(1).find('.news-ranking-link').should('have.attr', 'href', '#/ranking/efficiency/path?sort=sum_epath&start=1&page_size=20');
    });

    it('shows PB attachments only when formatted values or historical ranks change', () => {
        const events: NewsEvent[] = [{
            id: 'pb-derived',
            occurred_at: 1_000_000,
            player_id: 9,
            category: 'pb',
            payload: {
                field: 'std:e:150',
                old: null,
                new: { timems: 90000, video_id: 802, rank: 40 },
                derived: [
                    { ranking: 'skill', field: 'std:e:s4', old: { value: 1.2, rank: 50 }, new: { value: 1.5, rank: 50 } },
                    { ranking: 'skill', field: 'std:e:total', old: { value: 1.50001, rank: 45 }, new: { value: 1.50002, rank: 45 } },
                    { ranking: 'typical_time', field: 'std:e:s4', old: { value: 100, rank: 20 }, new: { value: 100, rank: 20 } },
                    { ranking: 'typical_time', field: 'std:e:total', old: { value: 100.00001, rank: 20 }, new: { value: 100.00002, rank: 19 } },
                    { ranking: 'collection', field: 'std:e:probability', old: { value: 0.1, rank: 20 }, new: { value: 0.2, rank: 15 } },
                    { ranking: 'collection', field: 'std:e:count', old: { value: 0, rank: null }, new: { value: 1, rank: 100 } },
                ],
            },
        }];
        mountNews(events, 'pb');
        cy.get('[data-cy=news-attachments]').should('contain.text', 'Expert 150-159 Skill: 1.200(50) → 1.500(50)').
            and('contain.text', 'Expert TT: 100.000(20) → 100.000(19)').
            and('contain.text', 'BV Probability: 10%(20) → 20%(15)').
            and('contain.text', 'BV Count: 0(--) → 1(100)');
        cy.get('[data-cy=news-attachments] .news-attachment').should('have.length', 4);
        cy.contains('[data-cy=news-attachments] .news-ranking-link', 'Expert 150-159 Skill').should('have.attr', 'href', '#/ranking/speed/skill_tt?sort=skill:e:s4&nf=0&view=skill_e&page=3&page_size=20');
        cy.contains('[data-cy=news-attachments] .news-ranking-link', 'Expert TT').should('have.attr', 'href', '#/ranking/speed/skill_tt?sort=typical_time:e:total&nf=0&view=overview&page=1&page_size=20');
        cy.contains('[data-cy=news-attachments] .news-ranking-link', 'BV Count').should('have.attr', 'href', '#/ranking/speed/collection?sort=collection:e:count&nf=0&page=5&page_size=20');
    });

    it('shows Top5 averages and linked Top1 scores in the LSF section', () => {
        const events: NewsEvent[] = [{
            id: 'lsf-changes',
            occurred_at: 1_000_000,
            player_id: 9,
            category: 'lsf',
            payload: {
                video_id: 902,
                video_ids: [902],
                old: { lsf: 2000, rank: 60 },
                new: { lsf: 2100, rank: 55 },
                changes: [
                    { kind: 'top5', field: 'nf:et', old: { value: 100000, rank: 20 }, new: { value: 90000, rank: 19 } },
                    { kind: 'top1', field: 'std:bs', old: { value: 0.5, video_id: 901, rank: 30 }, new: { value: 1, video_id: 902, rank: 25 } },
                ],
            },
        }];
        mountNews(events, 'lsf');
        cy.get('[data-cy=news-attachments]').should('contain.text', 'Top5: 100.000(20) → 90.000(19)').
            and('contain.text', 'Top1: 18.000(30) → 36.000(25)');
        cy.get('[data-cy=news-attachments] a[href="#/video/902"]').should('contain.text', '36.000');
        cy.get('[data-cy=news-lsf] .news-sentence > .news-ranking-link').should('have.attr', 'href', '#/ranking/speed/lsf?sort=lsf&page=3&page_size=20');
        cy.contains('[data-cy=news-attachments] .news-ranking-link', 'Top5').should('have.attr', 'href', '#/ranking/speed/top?sort=et&nf=1&detail=et&page=1&page_size=20');
        cy.contains('[data-cy=news-attachments] .news-ranking-link', 'Top1').should('have.attr', 'href', '#/ranking/speed/top1?sort=bs&nf=0&start=21&page_size=20');
    });

    it('renders TPE2 and TPE3 and hides sums unchanged after formatting', () => {
        const events: NewsEvent[] = ['2', '3'].map((suffix) => ({
            id: `tpe-${suffix}`,
            occurred_at: 1_000_000,
            player_id: 9,
            category: 'eff',
            payload: {
                field: `tpe:e${suffix}`,
                old: null,
                new: { value: 40, video_id: 802, rank: 25, count: null, timems: null },
                sum: {
                    field: `tpe:sum${suffix}`,
                    old: suffix === '3' ? { value: 60.00002, video_id: null, rank: 30, count: null, timems: null } : null,
                    new: { value: 60.00001, video_id: null, rank: 30, count: null, timems: null },
                },
            },
        }));
        mountNews(events, 'eff');
        cy.get('[data-cy=news-eff]').eq(0).should('contain.text', 'TPE2 Expert record: 40.000(25)');
        cy.get('[data-cy=news-eff]').eq(1).should('contain.text', 'TPE3 Expert record: 40.000(25)');
        cy.get('[data-cy=news-attachments]').should('have.length', 1).
            and('contain.text', 'Sum: 60.000(30)').find('.video-preview-link').should('not.exist');
        cy.get('[data-cy=news-eff]').eq(1).find('[data-cy=news-attachments]').should('not.exist');
        cy.get('[data-cy=news-attachments] .news-ranking-link').should('have.attr', 'href', '#/ranking/efficiency/tpe?sort=sum2&page=2&page_size=20');
    });

    it('renders ordinary and NF strict NG singles in general news', () => {
        const events: NewsEvent[] = ['strict_ng', 'strict_ng_nf'].map((name, index) => ({
            id: `strict-${index}`,
            occurred_at: 1_000_000,
            player_id: 9,
            category: 'strict_ng',
            payload: { ranking_name: name as 'strict_ng' | 'strict_ng_nf', field: 'et', old: null, new: { value: 15000, video_id: 802, rank: 10 } },
        }));
        mountNews(events);
        cy.get('[data-cy=news-strict_ng]').should('have.length', 2).each(($item) => {
            cy.wrap($item).should('contain.text', 'Expert Time record: 15.000(10)');
        });
        cy.get('[data-cy=news-strict_ng]').eq(1).should('contain.text', 'NF');
        cy.get('[data-cy=news-strict_ng]').eq(1).find('.news-ranking-link').should('have.attr', 'href', '#/ranking/speed/strict_ng?sort=et&nf=1&page=1&page_size=20');
    });

    it('shows software icons and aligns player names, replay links and text on one baseline', () => {
        // 软件图标由 mountNews 预写入的缓存解析，不经过 staticdetailbatch 批量队列。
        const events: NewsEvent[] = [{
            id: 'pb-icons',
            occurred_at: 1_000_000,
            player_id: 9,
            category: 'pb',
            payload: {
                field: 'std:b:10',
                old: null,
                new: { timems: 35000, video_id: 91001, rank: 1 },
            },
        }];
        mountNews(events);
        cy.get('[data-cy=news-pb] .video-preview-software').should('have.length', 1);
        cy.get('[data-cy=news-pb] .video-preview-link').should('have.css', 'vertical-align', 'baseline');
        cy.get('[data-cy=news-pb] .news-ranking-link').should('have.class', 'link').and('have.class', 'text-regular').and('have.css', 'vertical-align', 'baseline');
        cy.get('[data-cy=news-pb] .player-name').parent().should('have.css', 'vertical-align', 'baseline');
        cy.get('[data-cy=news-pb] .player-name').should('have.css', 'vertical-align', 'baseline');
        cy.get('[data-cy=news-pb] .player-name a span').should('have.css', 'vertical-align', 'baseline');
        // 名称文字与句子里的普通文字应落在同一条基线上。
        cy.get('[data-cy=news-pb] .news-sentence').should(($sentence) => {
            const [root] = $sentence.toArray();
            const name = root.querySelector('.player-name a span');
            let plain: Text | undefined;
            for (const node of Array.from(root.childNodes)) {
                if (node.nodeType === Node.TEXT_NODE && (node.textContent ?? '').trim()) {
                    plain = node as Text;
                    break;
                }
            }
            if (name === null || plain === undefined) throw new Error('新闻句子缺少可比较的文本');
            const range = document.createRange();
            range.selectNodeContents(plain);
            const offset = Math.abs(range.getBoundingClientRect().bottom - name.getBoundingClientRect().bottom);
            expect(offset, '玩家名与普通文字的基线偏移').to.be.lessThan(2);
        });
    });

    it('shows the empty state when there are no events', () => {
        mountNews([]);
        cy.get('.news-empty').should('exist');
    });
});
