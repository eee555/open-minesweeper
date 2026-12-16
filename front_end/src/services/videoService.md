# 录像信息缓存与字段结构对照

录像的稳定文件数据由 `videoInfoService.ts` 按 ID 获取，使用现有 `idb` 数据库持久化。查询接口负责当前结果集合、权限、排序、分页和网站动态字段；前端批量补全解析字段，再构造页面使用的 `VideoAbstract`。录像二进制不缓存。

增量重建通过 `fetchVideoInfos(rows, undefined, { refresh: true, skipMissing: true })` 绕过旧解析缓存，先失效本批 ID 再请求详情，正常缺失的条目直接跳过。失效在共享批次执行前进行，避免较早的在途请求重新写回旧值；刷新请求不复用失效前的在途读取。网络或会话错误继续抛出，不作为正常缺失处理；其他调用维持原来的缓存与缺失报错行为。

`VideoPreviewLink` 默认在文字前显示软件图标，只从调用方或录像解析缓存取得 `software`；缓存未命中时通过 `fetchVideoInfo` 复用批量解析接口，不请求 `abstractbulk`。悬停或聚焦时才创建 Tippy 中的 `VideoAbstractDisplay`，由摘要组件按 ID 从解析缓存补全其余统计字段。上传时间、状态等动态字段仅在调用方已提供时显示。已有完整摘要的调用方传入 `video`，无需额外请求；`showSoftware`、`showTooltip` 可关闭重复的图标或提示框。摘要兼容部分字段、空数据和无效日期，未知统计显示 `—`。

## 字段组

下表使用以下字段组，避免重复列出相同的长字段列表：

| 名称 | 完整字段 |
| --- | --- |
| `M`：网站元信息 | `id, player, upload_time, state, ongoing_tournament` |
| `P`：持久化的稳定字段 | `id, software, version, board, level, mode, end_time, file_size, timems, bv, left, right, double, left_ce, right_ce, double_ce, path, cpath, epath, ebspw, etpw, pluck, flag, op, isl, cell0, cell1, cell2, cell3, cell4, cell5, cell6, cell7, cell8, identifier, tournament_identifier` |
| `B`：原通用摘要 | `id, player, software, level, mode, state, cl, ce, right_ce, timems, bv, upload_time, end_time` |
| `U`：原个人页摘要 | `id, upload_time, level, mode, timems, bv, state, software, cl, ce, right_ce, file_size, end_time, ongoing_tournament, path, pluck` |
| `Q`：原数据库列表 | `id, upload_time, player__id, player__realname, timems, bv, bvs, state, level, mode, software, flag, op, isl, path, pluck, left, right, double, left_ce, right_ce, double_ce, cell0, cell1, cell2, cell3, cell4, cell5, cell6, cell7, cell8, left_s, right_s, double_s, left_ces, right_ces, double_ces, flag_s, ioe, thrp, cl_s, ce_s, video__id, video__identifier, video__tournament_identifier, stnb` |

`identifier` 和 `tournament_identifier` 来自 `ExpandVideoModel`，批量接口中使用扁平字段名。`tournament_identifier` 是文件中的比赛标识，不是网站比赛 ID。

`board` 是行主序、每字节低位在前的雷位图，未取得数据时为 `null`。API 使用带补位的标准 Base64；`videoInfoService` 收到响应后只解码一次，`ParsedVideoInfo`、`VideoAbstract` 和 IndexedDB 都保存 `Uint8Array | null`。打开摘要预览时直接从位图计算邻雷数字，不加载 ms-toollib WASM。`VideoAbstractDisplay` 在 description 下方直接内联 `vue3-minesweeper-board` 静态展示，渲染组件及样式按需加载；预览容器宽度为 100%，按雷盘宽高比确定高度，`size="auto"` 通过组件内置 ResizeObserver 自动适配宽高。缺失或无效雷盘不展示。`ebspw`、`etpw` 分别为每次胜利的期望解出 3BV、期望用时（秒），变化时也发布增量通知；Redis 仍仅保存动态快照和 ID 索引。

`cl, ce, bvs, iqg, left_s, right_s, double_s, cl_s, left_ces, right_ces, double_ces, ce_s, flag_s, ioe, thrp, corr, stnb` 由 `videoDisplayFields` 从基础字段恢复，不在 IndexedDB 中重复保存。`bv` 或点击字段为 `null` 时保留未知语义；自定义难度不套用标准难度 STNB 常数。

## 接口结构对照

以下均为 JSON 响应，实际路由没有结尾斜杠。仅包含录像列表的响应直接返回数组；有总数、排名、游标等额外信息的响应保留对象。接口不携带缓存版本；录像缓存版本随前端代码维护。

| 接口 | 修改前 | 修改后 |
| --- | --- | --- |
| `GET /api/video/staticdetailbatch?ids=1,2` | 不存在 | `[(P + ongoing_tournament)]`；最多 100 个 ID，不保证响应顺序，缺失或无权访问的 ID 不返回 |
| `GET /api/video/abstractbulk?first=1&count=10000` | 不存在 | `[{id, player, upload_time, state}]`；按连续 ID 范围查询公开录像的当前网站元信息，`count` 上限为 10000，不返回 `ongoing_tournament` |
| `GET /video/get_software/?id=...` | `{msg: software}` | 已移除；软件字段通过 `fetchVideoInfo` 和录像缓存获取 |
| `GET /api/userprofile/videolist?user_id=...` | `[U]` | `[M]` |
| `GET /api/video/query` | `{count, videos: [Q]}` | 当前为 `{videos: [{id, upload_time, state, ongoing_tournament, player_id, player__realname}]}`；请求用 `filters` / `sorts` 两个 JSON 数组参数（一个字段一个条件，排序按数组顺序），最多返回前 1000 条、不返回总数，由前端分页；排序字段限已索引列，`iqg` 不直接开放（仅由 `stnb` 换算使用），旧参数与未知参数一律 400 |
| 首页最近变更 | 旧最新录像队列 | `GET /api/video/updates/latest?since=...` → `{next_since, items: [M 或 {id}], since_index}`；`since` 可省略，默认 0，固定返回最近 1000 条变更，按修改时间降序返回，已删除 ID 也占位。`since_index` 是分界索引：`items` 前 `since_index` 条为 `updated_at >= since` 的新变更，其余为旧条目。前端只持久化游标，加载和手动刷新都带 `since`：新段强制重建解析缓存，旧段从 IndexedDB 补全静态字段、仅下载缺失项。详情正常缺失时跳过，网络失败不推进游标。 |
| 增量爬取 | 无 | `GET /api/video/updates?since=...` → `{next_since, items: [M 或 {id}]}`；按修改时间升序返回全部保留变更，包含时间边界，调用方先移除再按 ID 重建，避免重复。`next_since` 取本次读取的最大更新时间，未读取到记录时沿用 `since`，条目不返回 `updated_at`。已删除或缺少动态快照的条目仅含 ID；动态信息无需另调 `abstractbulk`，静态信息仍用 `staticdetailbatch`。首页已改用带 `since` 的 `latest`，此接口保留给站外客户端。 |
| `GET /api/video/review_queue` | `[B]` | `[M]`；继续从数据库查询待审录像 |
| `GET /api/common/video/{id}/analyzer-info` | `{video: VideoModel全部字段, expanded_video: ExpandVideoModel全部字段, tournament_ids, filename, rankings}` | `{video: M, tournament_ids, filename, rankings}`；前端补全稳定字段，比赛关联和名次仍每次获取 |
| `GET /api/customranking/pluck` | `{count, players: [{player_id, video_id, mode, pluck, timems, bv, upload_time}]}` | `{count, players: [{player_id, video_id, pluck, upload_time}]}`；`mode, timems, bv` 通过录像缓存补全 |
| `GET /api/video/infobulk`、`GET /api/video/detailbulk` | 连续 ID 区间的自包含数组，`count` 上限分别为 5000、1000 | `detailbulk` 增加 `board, version, cpath, epath, ebspw, etpw`；`count` 上限分别调整为 2000、500，继续用于公开数据导出 |
| `GET /api/video/query_by_id` | 用户录像的自包含导出数组 | 增加 `board, ebspw, etpw`，保留已有 `version, cpath, epath`；board 为 Base64 或 null |
| 比赛录像列表、管理员原始模型详情、历史补录响应 | 既有 Schema | 保持原结构及独立查看规则；本轮不放宽比赛数据的访问权限 |

批量解析接口 `staticdetailbatch` 允许读取公开录像；`ongoing_tournament=True` 的录像仅向录像本人返回，staff 身份不提供额外读取权限。原分析器和录像文件接口仍保留各自既有的访问规则。公共 CORS 路径包含 `staticdetailbatch`、`abstractbulk`、`updates` 及 `updates/latest`，以便站外客户端补全录像数据。

`abstractbulk`、`infobulk`、`detailbulk` 均使用 `first`、`count` 参数，查询范围为 `[first, first + count)`，只返回公开录像，登录本人或管理员时也不包含未公开录像。`first` 至少为 1，`count` 限制在 1 至各接口上限之间，超出上限时截断；不存在或未公开的 ID 不返回，也不会向后补足条数。`staticdetailbatch` 使用 `ids` 参数，上限为 100 个 ID。

数据库查询和待审队列按约定保留原有 staff 可见范围。它们返回他人未公开录像时，新缓存接口不会补全这些条目，当前页面会报加载失败；这两处列表的兼容处理暂未调整。

在线快照工具 `dangerzone/download_public_data.py` 接收录像数组；列表缺少 `timems` 等解析字段时，分批补全解析字段并保存为原有自包含快照；旧的完整列表直接保存。断点续传和 `--skip-details` 仍可使用。

## 浏览器存储与配置对照

| 项目 | 修改前 | 修改后 |
| --- | --- | --- |
| 数据库 `saolei-cache` | 版本 1；`meta, user-info` | 版本 2；增加 `video-info`，保留用户表 |
| `video-info` 行 | 不存在 | `{scope, id, data: P}`，主键 `[scope, id]`，`scope` 索引用于清理当前用户的未公开缓存 |
| 缓存作用域 | 不存在 | 公开录像：`public`；未公开录像：`user:{登录用户ID}`，仅用户开启后持久化 |
| 版本元信息 | `meta['storeVersions']` 记录用户表版本 | `video-info` 版本为 3；升级时用游标扫描一次全部作用域，删除缺少 `board, version, cpath, epath, ebspw, etpw` 任一字段或值为 undefined 的行，保留字段齐全的行（包括 null、0 和空版本字符串）。若完整行的 board 为 Base64，则原地转为 Uint8Array；无法转换的行删除。不清理用户表 |
| `service-config` | 仅用户缓存配置 | 增加 `videoInfoBatchSize=100`、`videoInfoBatchDelay=250`、`videoInfoCacheUnpublished=false`；原配置保留 |
| `latest-video-since-v1` | 不存在 | 首页最新录像的 `nextSince` 游标；列表与动态字段每次由 `latest` 接口返回，静态字段按需从 IndexedDB 补全；解析失败时忽略并重新开始 |

用户可调批量大小为 1～100，延迟为 250～60000ms；服务层会再次限制非法配置。每次只读取需要的 ID，缓存检查按小块处理，避免扫描全部录像表。批量请求在途去重，并依次发送；网络和存储错误不会留下永久失败的 Promise。

首次加载新缓存版本时，非空录像表的迁移显示全局进度弹窗，按已扫描记录数（包括删除项）显示 `已处理 / 总数`。弹窗在扫描及事务提交期间保持打开，界面更新按 100ms 节流；完成或失败后自动移除。空表及已迁移版本不弹窗，缓存版本仍为 3。进度状态独立于页面组件，初始化过程中开始的迁移也可在应用挂载后接续显示；普通录像下载继续使用菜单栏和表格的窄条。

未公开录像默认实时获取。开启缓存后按当前登录用户保存；关闭后删除当前用户作用域的记录，旧在途响应不能重新落库。登录会话切换后旧任务不返回给新用户。动态元信息不持久化到录像表。

网络补全在后台异步进行，菜单栏下缘用不占布局空间的 2px 窄条显示全局下载进度；切换页面后仍反映尚未完成的任务，不锁定滚动或焦点。多个调用方复用同一录像请求，进度按作用域和 ID 去重；全部命中时不显示全局下载条。

首页、个人录像表和录像查询先按需分块读取 IndexedDB，汇总全部有效缓存后，通过一次 `onBatch` 发布所有命中条目。之后每次补充已加载数量的 20%（向上取整），至少 100 条，以剩余数量为上限；例如已加载 1000 条时，下一次补充 200 条。表格批量与网络批量分开：service 仍按原配置（每次最多 100 条）排队下载，表格等待本批全部完成后再发布；强制刷新仍跳过缓存读取。`onProgress` 报告已处理的唯一 ID 数和总数；表头上方显示相同的 2px 窄条，也不增加进度文字或占位容器。个人页先按列表元数据中的上传时间降序排列下载顺序，首屏之外的缓存命中条目也一起显示。首页保持最近修改顺序，以 ID 替换重复项，详情正常缺失时跳过；已加载数量跨修改段和未修改段累计，整轮完成后才提交游标，失败可用原游标重试。

个人页的完整缓存与临时批次分开保存：只有补齐完成后才标记 `valid`，CSV 对比、概览与散点图仍等待完整数据。同一身份的手动刷新保留旧表格，失败保留已有内容；初次加载失败也保留已经显示的部分条目。共享请求可向后来加入的调用方重放已有批次和进度。每次回调均核对玩家、登录身份、请求编号及资料版本，旧身份的数据不会显示给新身份。后台下载继续写入原有公开/当前用户缓存，不改变缓存格式、接口限流或批量上限。

## Redis 字段对照

| key / 数据结构 | 修改前 | 修改后 |
| --- | --- | --- |
| `video:recent-updates` zset 与 `:metadata` Hash | 独立最新录像 Hash | 按修改时间索引并保存动态快照，原子批量维护。每小时清理超过 24 小时且不属于最近 1000 条的记录，删除也占位。旧 `newest_queue` 和管理员单独摘除入口已删除。 |
| `freeze_queue` Hash | 与最新队列相同的完整 JSON，持续写入 | 停止维护；原读取函数没有有效路由，部署命令删除旧 key |
| `review_queue` Hash | 与最新队列相同的完整 JSON，持续写入 | 停止维护；有效待审接口一直直接查询数据库，删除已无路由的旧审核函数及其读取依赖 |
| `customranking:pluck:{level}:detail` Hash | JSON `{video_id, mode, timems, bv, upload_time}` | JSON `{video_id, timems, upload_time}` |
| pluck 排序 zset、扫雷榜、PB、Thrp、top 等计算缓存 | 各模块现有分值、精确成绩、录像 ID、上传时间和名次 | 保持原结构与计算精度，避免为增量更新引入数据库回源 |

## 更新与部署

前后端接口需要一起部署。修改稳定字段名称、类型或解析计算含义时，递增前端 `database.ts` 中 `CACHE_STORE_DEFINITIONS['video-info'].version` 并更新对应迁移规则；需要重算历史数据时先准备数据。用户加载新前端后，`getDatabase()` 比较本地表版本，再扫描并删除不满足当前字段要求的录像缓存，缺失项按需下载。仅新增字段时不可用默认值伪造已补齐数据；计算或编码含义变化时需调整筛选规则使受影响的记录失效。普通前端更新无需递增缓存版本；IndexedDB 结构变化才递增 `CACHE_DB_VERSION`（当前仍为 2）。

Redis 存量压缩的执行步骤统一见[管理命令文档](../../../vitepress_doc/zh/guide/development/management-commands.md)。
