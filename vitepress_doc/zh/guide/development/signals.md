---
title: 信号触发关系 - 开源扫雷网
description: 开源扫雷网后端Django信号触发关系详解，包括录像、用户、比赛等模型的pre_save和post_save信号流程。
---

# 信号触发关系

## 录像增量爬取索引

`videomanager.signals.publish_video_updates_on_save` 监听 `VideoModel.post_save`：新建或公开字段实际变化时，注册 `transaction.on_commit(..., robust=True)`。旧值复用 `capture_video_update`；解析字段与输出 Schema 共享 `PARSED_VIDEO_FIELDS`，包含 `board, version, cpath, epath, ebspw, etpw`，还覆盖玩家、扩展记录引用、上传时间、审核状态和比赛标记。相同值保存、内部压缩维护及 fixture 的 `raw` 保存不发布。`capture_expansion_update` / `publish_expansion_update` 处理 `ExpandVideoModel` 的录像标识、比赛标识实际变化，不处理仅管理员可见的冻结原因。

`publish_bulk_video_updates` 复用 `videos_bulk_changed` 的固定 `video_ids`，覆盖标识绑定、解绑及比赛公开。提交后重新查询这批录像的当前公开状态，原子批量写入 `video:recent-updates` 及动态快照 Hash；发布时间不倒退，不逐条往返 Redis。批量入口不传 ID 就无法记录该批变更，后续新增入口须遵守这个事件契约。

`capture_deleted_video_visibility` 在 `pre_delete` 只读取删除前的可见性，避免删除后读取延迟字段；`publish_deleted_video_update` 在 `post_delete` 为公开录像注册提交后发布，只传 ID、刷新变更时间并以空 JSON 覆盖旧动态快照，不保存删除前的其他字段。实例删除、QuerySet 删除、扩展记录和用户级联删除均覆盖；隐藏录像不发布。API 再过滤当前隐藏录像，已不存在的录像仅返回 ID；客户端先移除变化 ID 的旧数据，再重建仍能获取元信息和详情的录像。

回滚不写入索引；Redis 发布失败只记日志，不阻断其他回调或录像保存。每小时清理由 APScheduler 直接执行 `common.apscheduler.cleanup_video_updates`，不经过 Django Tasks；录像保存同样不新增异步任务。记录窗口、故障边界及接口参数见 [缓存结构](./cache.md)。

## 录像分享图片清理

`videomanager.signals.delete_video_share_preview` 监听 `VideoModel.post_delete`，通过 `transaction.on_commit(..., robust=True)` 尽力删除当前绘图版本、当前 board/level 摘要对应的已知缩略图，并扣减 Redis 参考计数。事务回滚不删除图片；图片不存在、文件无法删除或 Redis 出错只记录/跳过，不阻断其他提交回调。缺少 board 或删除实例没有加载 board/level 时不回源查询，残留图片由后台按冷数据回收。

重新解析不新增清理信号：缓存文件名包含 board/level 内容摘要，新内容自动使用新文件名，旧请求的迟到写入不会覆盖新棋盘。旧摘要和旧绘图版本由同一后台任务回收；不在保存信号中扫描目录，也不增加并发锁。

## 邮件通知

`common.apps.CommonConfig.ready()` 注册 `common/email_notifications/signals.py` 的 `post_save` 接收器：新作品 `PENDING`；录像创建或实际转入 `FROZEN` / `PLAIN`；新建未验证关联；新建 `safe=False` 标识；金羊杯、小金羊杯和 General 新建 `PENDING` 申请。`notify_tournament_application` 通过三个子类装饰器共用，使用父表 `id` 而不是金羊杯的届数主键；两种直接创建的打卡赛不发申请通知。录像旧值复用 `videomanager.signals` 的捕获，不为通知新增事务内查询。fixture 的 `raw` 保存跳过；相同状态保存、修改冻结原因或重复遇到旧标识不通知。

同一个录像接收器还通知录像所属用户：创建或实际转入 `FROZEN` 时冻结通知，从 `FROZEN` 实际转出时解冻通知。其他个人通知使用各 APP 的业务事件，由 `send_robust` 发送给 `common` 接收器：

- `media.events.media_reviewed`：`verify_media` / `reject_media` 成功保存结果后发出。
- `accountlink.events.account_linked`：人工审核或自动认证关联实际成功后发出；重复回调不发出。
- `userprofile.events.players_verified`：`verify_player` 或站长批量操作实际新增认证关系时发出，传入认证人和被认证用户 ID。每条新关系都通知，不以用户此前是否已认证为条件；重复关系和仅修改认证状态不通知。
- `tournament.events.tournament_awarded`：金羊杯、小羊杯、竞速打卡赛、效率打卡赛及 General 实际转入 `AWARDED` 后发出，传入父表比赛 ID。worker 读取参赛者并逐个发送，未参赛主办方不收信；General 幂等收尾不重复发出事件。
- `tournament.events.tournament_state_changed`：通用审核/取消和旧打卡赛状态入口成功改变状态后发出。`notify_tournament_state` 在 `NORMAL` 时通知主办方过审，在 `CANCELLED` 时分别入队管理员与主办方取消通知；申请被拒也视为取消。不等待延迟的录像公开任务；普通保存、重复审核、失败或回滚不通知，也不增加查旧状态的查询。

接收器只注册 `transaction.on_commit(..., robust=True)`，回调只写入现有 Tasks 队列。回滚不入队，提交后入队失败不改变 API 成功结果，也不回退为同步发信。收件人查询、源对象复查、模板构造、额度锁与 SMTP 均在独立 worker 中执行。

worker 使用收件人当前的 `UserProfile.language`（默认英文，可设简体中文或西班牙语），生成同一语言的主题、纯文本与 HTML 正文。任务参数不保存语言，排队期间修改偏好会在发送时生效；不再使用 `multipart/multilingual`。

worker 跳过已删除或状态不再匹配的对象，以及已退订或无可用邮箱的用户；管理通知额外检查当前管理员身份。比赛申请须仍为 `PENDING`，过审须仍为 `NORMAL`，取消须仍为 `CANCELLED`。自动完成验证的关联只发本人成功通知，不发管理员待审核通知；如果先创建未验证行后在同一事务验证，待审核任务复查时也会跳过。个人通知严格按对象归属或比赛参赛关系确定收件人；主办方的过审/取消通知按当前 `host_id` 分组，不发给普通参赛者。正文不混入其他用户的详情。每位接收人只尝试一次，失败记日志后继续下一位，不自动重试或补发。通知随全站邮件开关 `EMAIL_SKIP` 启用，`E2E_TEST` 为真时同样跳过。

`QuerySet.update()`、`bulk_create()` 与 `bulk_update()` 不触发保存信号。当前进入 `FROZEN` / `PLAIN` 的写入走实例保存；新增批量入口时需显式发布等价通知，不能假定信号会覆盖。

## 模型信号概览

`tournament.signals.checkin_video_before_create` 按报名缓存中的标识和 upload_time 匹配参赛区间，`add_created_video_to_checked_tournaments` 在创建后保存比赛关联。当前时间超过个人 end_time 的历史导入仍可关联，但不会因已结束区间而新增隐藏；若还匹配另一未结束区间则隐藏。上传和报名回填不再持有比赛准入锁。重置或 General 删除要求个人区间结束满五分钟且无录像；颁奖/取消用一小时缓冲覆盖在途提交。完整流程见[缓存结构](./cache.md#比赛上传准入与管理操作)。

取消比赛保存 CANCELLED 后仍由 `update_cache_on_tournament_save` 在提交后移除比赛和报名缓存，不等待比赛准入锁。`enqueue_cancelled_tournament_reveal` 将公开任务安排在取消时刻一小时后，届时重新查询关联，包含在取消请求返回后才完成提交的旧准入录像；其他未颁奖比赛仍可阻止公开。该延迟不修改上传窗口，也不代替数据库行锁。

`userprofile.signals.revoke_qq_login` 接收 `QQConnectIdentity.pre_delete`，在删除事务内锁定对应 `UserProfile` 并立即撤销当前 QQ 绑定 state。它与绑定回调使用同一行锁，不能改成提交后撤销，否则在途回调可能重建刚删除的身份。覆盖本人解绑、QuerySet 删除及用户级联删除；删除回滚时身份保留，但需重新授权。昵称／头像不会写入公共资料，也不保留 access token。

`accountlink.signals.invalidate_github_authorizations_on_delete` 接收 `AccountGitHub.pre_delete`，显式读取并锁定对应 `UserProfile`，在删除事务内、释放用户行锁之前立即撤销当前 GitHub state，不使用 `on_commit`，避免解绑提交后、提交钩子执行前的在途回调重新建立关联。删除回滚时数据库关联保留，但授权仍失效，用户需重新发起授权。该用户行锁与 OAuth 提交共用，串行化依赖生产 MySQL 的行锁，SQLite 不提供该保证。本人专用解绑、旧通用解绑、管理员解绑、QuerySet 删除和用户级联删除均经过此信号。只影响未完成的 GitHub 授权，不撤销 GitHub 网站上的应用授权；相关临时键见 [缓存结构](./cache.md#github-授权临时状态)。

首页新闻由独立的 `news` APP 承担：`speedranking`、`effranking` 复用排行榜写入前后的成绩与名次快照，经 `news.services.emit` 发送 `news.events.news_event_detected`。`news.signals.record_news_event` 使用 `news.utils` 的独立门槛选择 general 和对应分项，并分别保存 payload；异常只记录日志，不影响排行榜更新。门槛及候选规则见 `back_end/saolei/news/README.md`，缓存结构与部署退役规则见 [cache.md](./cache.md)。

`msuser` 维护比赛、非比赛录像数量及文件空间统计与上传额度；新竞速榜由 `speedranking` 接收 `VideoModel.post_save/post_delete`，在事务提交后增量更新 Redis 或补位失效纪录。

`speedranking` 复用 `videomanager` 捕获的旧值。关注 player、level、mode、state、ongoing_tournament、bv、timems、flag、upload_time；提高成绩直接比较，变差/失去资格/删除时只重建由该录像保持的单项。类别迁移同时处理原玩家和新玩家，bvs、iqg 使用数据库保存的 GeneratedField；bv 或 timems 变化会触发这些派生指标的判断。标识绑定/解绑与比赛批量公开不触发保存信号，须显式调用 `add_videos_to_speed_ranks` / `remove_videos_from_speed_ranks`。

竞速入口同时协调 `speedranking.saolei`、`speedranking.pb` 与 `speedranking.top`：共用用户纪录读取和主要变更写入 pipeline，各自判断选优与补位。PB 按等级、3BV、普通/NF 分桶，日常比较编码 score；旧 member 的录像 id 来自用户 hash，按变更前、后的 member 排名确定范围，写入后只批量刷新该区间的 rank，加入或移除延伸至榜尾。top 各项保留最佳五条；只对已入选五条的失效或变差录像查库补位，写入后对变动小榜去重刷新锚点。单录像和批量更新、管理员修复、管理命令重建的错误统一记录上下文与堆栈后继续抛出，不使用 WATCH 或重试。

个人纪录的增量选优、补位查询和批量重建保持原有逻辑；仅在生成 Redis zset score 时使用四位小数 Bvs 和分钟级上传时间，并检查单项或总值的编码范围。超限仅移除对应 zset 条目，不触发个人纪录补位，hash 仍保存原始最佳成绩；总榜按总值独立判断。

top 原始十八项统一参与用户集合，并以变换后的均值作为降序索引。共同写入后先按已发布锚点局部更新该用户的软实力；实时锚点数值变化时发送 `speedranking.top.events.soft_refresh_requested`，由 `top.signals` 创建 `task_refresh_soft_ranks`。任务执行时有其他同路径 READY 任务就正常跳过，否则取得单机独占准入，九次加权合并后统一发布。相关 HTTP 写入口在事务前取得共享准入并覆盖 on_commit 回调；刷新期间新 HTTP 写请求返回有业务原因的 503，后台业务等待而不拒绝。接口、锁路径和运维限制见 `back_end/saolei/speedranking/README.md`。

top1 不新增接收器，沿用同一单录像与批量更新链路，从共享明细的首项生成二十四个索引。变更判断独立于 top5 均值，首项变化时即更新对应单项及 sum；成员加入或退出时同步全部 top1 索引。top1 自身不计算锚点或发布新闻，也不改变 LSF。

NF 是独立维度，由 `VideoModel.flag == 0` 判断，不再使用模式 `12`；`flag` 为空不视为 NF。`UserMS` 不维护 NF 或原模式的子计数。`videomanager` 捕获 `flag` 变化并更新队列；`customranking` 不需要 NF 信息，不监听此字段。批量转换旧模式后需显式刷新统计及缓存，步骤见 `back_end/saolei/msuser/refactor.md`。

效率榜由独立 `effranking.signals` 监听录像保存和删除，复用 `_old_values` 及 `update_fields` 分别判断五榜影响范围：两种 Thrp 监控有效点击、BV 和上传时间，按旧/新模式处理标准与弱可猜的退出和加入；仅标准 Thrp 使用 flag 判断高级 NF，弱可猜不建立该项。NF IOE、TPE 系列监控实际 `left/right/double`、BV 和用时，仅 NF IOE 另用 `flag=0` 判断 NF 资格；Path 监控 `path/cpath/epath`，不依赖 BV、用时或 NF。

提交后只读取一次持久化录像，五榜共用 Redis 读取/写入 pipeline，各自处理选优和必要补位。标准 Thrp 的高级 NF 项重建满分录像 ID 列表或最佳一局；NF IOE 满分单项比较用时，满分 sum 只比较高级用时；TPE 系列按各自公式独立选优，合计要求对应中高级均有纪录；Path 三指标各自选优，合计要求对应三级别齐备，NULL 独立排除、0 有效。回滚不更新 Redis。绑定/解绑标识和比赛公开显式调用批量 service。异常记录上下文和堆栈后继续抛出，见 `back_end/saolei/effranking/README.md`。五榜均在单录像与批量加入路径产生新闻候选，具体门槛及例外由 `news` 统一处理。

录像删除时，`videomanager.signals.delete_video_expansion` 在当前事务内清理扩展记录；从扩展记录发起的删除沿用 Django 级联，避免重复处理。`customranking` 不再维护数据库纪录模型；录像保存、删除信号均注册 `on_commit(..., robust=True)` 回调，读取当前录像与 Redis 纪录，仅对失效的最佳录像查库补位。复用捕获的旧玩家、级别处理分类迁移，回滚不发布变化；错误记录日志，不阻断其他提交回调，不新增并发锁或自动重试。批量状态更新显式调用 `customranking.services` 的 add/remove 入口。

首页加载和手动刷新都通过 `/api/video/updates/latest?since=...` 读取共享缓存中最近 1000 条变更，响应中的 `since_index` 标出游标之后的新变更段。前端对新段强制重建解析缓存，旧段从 IndexedDB 补全静态字段，正常缺失直接跳过，删除 ID 仍占位；仅游标持久化在 localStorage。每小时清理超过 24 小时且不属于最近 1000 条的索引和快照；低活跃时保留更早记录。独立最新队列和管理员摘除入口已删除。

纪念账号补录与 GSC 分别编排导入流程，复用现有标识绑定、文件比较及 `set_import_upload_time`，沿用原有统计、排行、勋章和比赛标识维护链；`is_memorial`、`is_active=False` 不排除合法录像的计分。

比赛录像普通删除清除录像及比赛关联，暂时保留已结算成绩、名次、积分和历史最好成绩，不在删除信号中自动重算。显式重算按赛种及成绩来源处理：打卡赛和 GSC 录像来源不再计入已删除录像；GSC 参赛者的 `manual_scores=True` 保留录入成绩，但仍参与全场排名及积分更新。各新赛种须提供自己的删除及重算规则。站长 `POST /api/video/admin/delete` 每次接收一个 ID，通过事务内实例 `delete()` 沿用这些信号，返回受影响比赛 ID 并记录日志警告；隐藏中文页面在警告确认后依次请求，遇错即停。未来通知主办方的私信尚未实现，方案见仓库 `back_end/saolei/tournament/VIDEO_DELETION_PLAN.md`。

```automaton
flowchart LR
    video_pre_save[VideoModel pre_save]
    video_post_save[VideoModel post_save]
    video_pre_delete[VideoModel pre_delete]
    tournament_post_save[Tournament post_save]
    tournament_post_delete[Tournament post_delete]
    gsc_post_save[GSCTournament post_save]
    weekly_post_save[WeeklyTournament post_save]
    weekly_eff_post_save[WeeklyEffTournament post_save]
    general_post_save[GeneralTournament post_save]
    general_participant_post_save[GeneralParticipant post_save]
    participant_post_save[TournamentParticipant post_save]
    gsc_participant_post_save[GSCParticipant post_save]
    weekly_participant_post_save[WeeklyParticipant post_save]
    weekly_eff_participant_post_save[WeeklyEffParticipant post_save]
    weekly_eff_participant_post_delete[WeeklyEffParticipant post_delete]
    participant_post_delete[TournamentParticipant post_delete]
    gsc_participant_post_delete[GSCParticipant post_delete]
    weekly_participant_post_delete[WeeklyParticipant post_delete]
    participant_pre_delete[TournamentParticipant pre_delete]
    weekly_participant_pre_delete[WeeklyParticipant pre_delete]

    video_pre_save --> capture_video_update[捕获字段旧值]
    capture_video_update --> video_post_save
    video_pre_save --> checkin_video_before_create[比赛录像检测]
    checkin_video_before_create --> video_post_save

    video_post_save --> publish_video_updates_on_save[发布最近变更与动态快照]
    video_post_save --> update_video_count_on_video_save[更新用户录像统计与上传额度]
    video_post_save --> add_created_video_to_checked_tournaments[将比赛录像挂载到比赛]
    video_post_save --> refresh_custom_pluck_rank_on_video_save[刷新pluck纪录]
    video_post_save --> speedranking_save[提交后更新竞速纪录与必要补位]
    video_post_delete[VideoModel post_delete] --> speedranking_delete[提交后补位竞速纪录]
    video_post_save --> effranking_save[提交后更新效率纪录与必要补位]
    video_post_delete --> effranking_delete[提交后补位效率纪录]
    video_post_delete --> delete_video_expansion[清理录像扩展记录]
    video_post_delete --> refresh_custom_pluck_rank_on_video_delete[提交后补位pluck纪录]

    video_pre_delete --> update_video_count_on_video_delete[删除用户录像统计]
    profile_post_delete[UserProfile post_delete] --> delete_user_ms[删除关联扫雷资料]
    profile_post_delete --> delete_derived_records[提交后清理 PB 衍生榜成绩]



    refresh_custom_pluck_rank_on_video_save --> pluck_redis[提交后更新Redis纪录与必要补位]
    refresh_custom_pluck_rank_on_video_delete --> pluck_redis
    minigame_post_delete[MiniGameBestScore post_delete] --> delete_cached_score[删除小游戏排行成绩]

    add_created_video_to_checked_tournaments -. m2m_changed .-> no_video_signal[无]

    tournament_post_save --> update_cache_on_tournament_save[更新比赛缓存]
    gsc_post_save --> update_cache_on_tournament_save
    weekly_post_save --> update_cache_on_tournament_save
    weekly_eff_post_save --> update_cache_on_tournament_save
    general_post_save --> update_cache_on_tournament_save
    tournament_post_delete --> update_cache_on_tournament_delete[删除比赛缓存]

    participant_post_save --> update_cache_on_participant_save[更新参赛缓存]
    gsc_participant_post_save --> update_cache_on_participant_save
    weekly_participant_post_save --> update_cache_on_participant_save
    weekly_eff_participant_post_save --> update_cache_on_participant_save
    general_participant_post_save --> update_cache_on_participant_save
    general_participant_post_save --> ensure_tournament_user_on_participant_create[创建用户比赛汇总]
    participant_post_save --> ensure_tournament_user_on_participant_create
    gsc_participant_post_save --> ensure_tournament_user_on_participant_create
    weekly_participant_post_save --> ensure_tournament_user_on_participant_create
    weekly_eff_participant_post_save --> ensure_tournament_user_on_participant_create
    weekly_eff_participant_post_save --> update_best_score_on_weekly_eff_participant_save[刷新效率赛历史最好]
    weekly_eff_participant_post_delete --> update_best_score_on_weekly_eff_participant_delete[重算效率赛历史最好]
    gsc_participant_post_save --> update_best_score_on_gsc_participant_save[刷新GSC历史最好]
    weekly_participant_post_save --> update_best_score_on_weekly_participant_save[刷新周赛历史最好]
    gsc_participant_post_delete --> update_best_score_on_gsc_participant_delete[重算GSC历史最好]
    weekly_participant_post_delete --> update_best_score_on_weekly_participant_delete[重算周赛历史最好]
    participant_pre_delete --> select_weekly_tournament_before_participant_delete[保留竞速赛制上下文]
    weekly_participant_pre_delete --> select_weekly_tournament_before_participant_delete
    select_weekly_tournament_before_participant_delete -.-> update_best_score_on_weekly_participant_delete
    select_weekly_tournament_before_participant_delete -.-> revoke_rank_score_on_participant_delete
    participant_post_delete --> remove_participant_cache_on_delete[删除参赛缓存]
    participant_post_delete --> revoke_rank_score_on_participant_delete[撤回已发比赛积分]
    participant_pre_delete --> capture_general_revoked_points[计算自定义比赛实际撤分]
    capture_general_revoked_points -.-> revoke_rank_score_on_participant_delete
    profile_pre_delete[UserProfile pre_delete] --> preserve_general_participant_identity[保留自定义比赛站外身份]
    update_cache_on_participant_save -->|created 且站内| add_existing_videos_to_participant_tournament[补录比赛录像]

    add_existing_videos_to_participant_tournament -. m2m_changed .-> no_participant_signal[无]

    click video_pre_save "#signal-function-map" "VideoModel 保存前触发"
    click video_post_save "#signal-function-map" "VideoModel 保存后触发"
    click delete_cached_score "#signal-function-map" "提交后删除小游戏 ZSET 和明细 Hash 中的玩家"
    click tournament_post_save "#signal-function-map" "Tournament 保存后触发"
    click tournament_post_delete "#signal-function-map" "Tournament 删除后触发"
    click gsc_post_save "#signal-function-map" "GSCTournament 保存后触发"
    click weekly_post_save "#signal-function-map" "WeeklyTournament 保存后触发"
    click participant_post_save "#signal-function-map" "TournamentParticipant 保存后触发"
    click gsc_participant_post_save "#signal-function-map" "GSCParticipant 保存后触发"
    click weekly_participant_post_save "#signal-function-map" "WeeklyParticipant 保存后触发"
    click participant_post_delete "#signal-function-map" "TournamentParticipant 删除后触发"
    click gsc_participant_post_delete "#signal-function-map" "GSCParticipant 删除后触发"
    click weekly_participant_post_delete "#signal-function-map" "WeeklyParticipant 删除后触发"

    click capture_video_update "#signal-function-map" "保存前记录录像旧状态，用于保存后判断副作用"
    click checkin_video_before_create "#signal-function-map" "录像创建前，根据用户参赛缓存判断是否属于比赛录像"
    click publish_video_updates_on_save "#signal-function-map" "提交后发布最近变更及动态快照"
    click update_video_count_on_video_save "#signal-function-map" "一次用户统计 UPDATE 合并数量、空间及需要提升的上传额度，归属转移使用条件 UPDATE"
    click add_created_video_to_checked_tournaments "#signal-function-map" "录像创建后写入命中的比赛录像关系"
    click refresh_custom_pluck_rank_on_video_save "#signal-function-map" "录像保存后刷新自定义 pluck 排行"
    click refresh_custom_pluck_rank_on_video_delete "#signal-function-map" "录像删除提交后从剩余合格录像补位自定义 pluck 纪录"
    click delete_video_expansion "#signal-function-map" "录像删除事务内清理扩展记录，扩展记录源的删除沿用原级联"
    click update_video_count_on_video_delete "#signal-function-map" "录像删除前按当前比赛标记及关联减少数量和空间"
    click profile_post_delete "#signal-function-map" "用户删除后触发关联扫雷资料清理"
    click delete_user_ms "#signal-function-map" "同一事务内按真实外键删除 UserMS，UserMS 发起的级联跳过重复清理"
    click delete_derived_records "#signal-function-map" "提交后清理 PB 衍生榜成绩 hash 与全部小榜 member"
    click pluck_redis "#signal-function-map" "通过 customranking.services.sync_video 提交后更新 Redis"
    click update_cache_on_tournament_save "#signal-function-map" "比赛保存后同步 NORMAL 比赛缓存"
    click update_cache_on_tournament_delete "#signal-function-map" "比赛删除后移除比赛缓存和相关参赛缓存"
    click update_cache_on_participant_save "#signal-function-map" "参赛关系保存后同步用户参赛缓存"
    click update_best_score_on_gsc_participant_save "#signal-function-map" "GSC 参赛成绩保存后刷新用户历史最好"
    click update_best_score_on_weekly_participant_save "#signal-function-map" "周赛参赛成绩保存后刷新用户历史最好"
    click update_best_score_on_gsc_participant_delete "#signal-function-map" "GSC 参赛成绩删除后重算用户历史最好"
    click update_best_score_on_weekly_participant_delete "#signal-function-map" "周赛参赛成绩删除后重算用户历史最好"
    click select_weekly_tournament_before_participant_delete "#signal-function-map" "删除前保存已定向的竞速比赛实例，避免级联删除后无法读取赛制"
    click remove_participant_cache_on_delete "#signal-function-map" "参赛关系删除后移除用户参赛缓存，跳过非站内参赛者"
    click revoke_rank_score_on_participant_delete "#signal-function-map" "参赛关系删除后按比赛结束时间衰减撤回原积分，数据库随删除事务更新，提交后刷新积分排行"
    click general_post_save "#signal-function-map" "GeneralTournament 保存后同步 NORMAL 比赛缓存，不自动刷新成绩"
    click general_participant_post_save "#signal-function-map" "GeneralParticipant 复用父类缓存、汇总创建与录像回填逻辑"
    click ensure_tournament_user_on_participant_create "#signal-function-map" "创建站内报名时在同一事务补建 TournamentUser，站外跳过"
    click capture_general_revoked_points "#signal-function-map" "删除前按原整场分母及有效权重计算实际已发积分，供维护级联撤分"
    click preserve_general_participant_identity "#signal-function-map" "账号删除前保留 General 记录和唯一注销名称，提交后清理旧用户缓存"
    click add_existing_videos_to_participant_tournament "#signal-function-map" "创建参赛关系后扫描并补录既有比赛录像"
```

<a id="signal-function-map"></a>

竞速打卡赛按经典、NF、强无猜、强无猜NF 四个 `tournament_format` 分别维护 best。保存信号先确认 AWARDED，再读取用户汇总与比赛子类；仅更新本场赛制的 best，普通报名不重复查询汇总。删除时也仅在同赛制的剩余已颁奖记录中重建 best，汇总行缺失时补建默认行，不恢复历史积分。

`weekly.signals.select_weekly_tournament_before_participant_delete` 同时接收父类和竞速子类的 `pre_delete`，为后续各自的 `post_delete` 缓存已定向的 `instance.tournament`。比赛级联删除时子表可能先消失，不能等 `post_delete` 再查赛制。该接收器只保留实例上下文，不撤分、不写 Redis；撤分仍只由父类 `post_delete` 执行一次。

`UserProfile.post_delete` 调用 `userprofile.signals.delete_user_ms`，在同一删除事务内按 `instance.userms_id` 清理关联 `UserMS`，并由已有外键删除其标识；覆盖实例、QuerySet 及 Admin 删除。`origin` 为 `UserMS` 实例或 QuerySet 时跳过，因为原收集器已经负责删除，避免重复信号。无关联资料时直接跳过，清理失败会回滚用户与资料删除。历史孤立资料使用 [cleanup_orphan_userms](./management-commands.md#cleanup-orphan-userms) 处理。

`tournament.signals.preserve_general_participant_identity` 在 `UserProfile.pre_delete` 中保留 General 报名，持有比赛行锁后按本场全部报名检查注销名称冲突，不限制 `user_id` 是否为空，与父表 `(tournament, display_name)` 唯一约束保持一致；提交后清理旧用户缓存。

`UserProfile.post_delete` 另由 `speedranking.pb_derived.signals.delete_derived_records` 在事务提交后清理该用户在三个 PB 衍生大榜成绩 hash 中的 field 及全部 132 个小榜 zset member；接收器在 `speedranking.apps.ready` 中注册，不新增 `VideoModel` 接收器。原 PB 缓存尚无同类用户删除清理，属于既有缺口，不在衍生模块内隐式改动。

`MiniGameBestScore.post_delete` 调用 `minigame.signals.delete_cached_score`，在事务提交后从该榜 ZSET 和明细 Hash 移除玩家，保留初始化标记；覆盖 Admin、QuerySet 和用户级联删除，回滚不改缓存。小游戏创建和改善由提交服务直接注册 `on_commit` 更新，不另设保存信号。

GSC 历史补录沿用默认 TournamentUser 创建和 best 保存信号，允许默认或手工成绩改善 best；匿名参赛者不调度参赛缓存更新。已颁奖 GSC 创建 participant 时不自动回填录像，由代传 service 显式关联，普通报名和周赛不变。补录接口的调用顺序和手工成绩规则见 [GSC 历史录像补录](./gsc-history-import.md)。

小金羊杯复用 GSC 的比赛/参赛者缓存与 TournamentUser 补齐信号，但 best 保存和删除由 `tournament.minigsc.signals` 单独监听 `MiniGSCParticipant`，只写 `minigsc_best`，不影响 `gsc_best`。成绩取 10B+5I+3E，`t18` 是持久化 generated field，三个 JSON 字段保存完整录像 ID 与成绩；按比赛结束时间撤回积分时按 `minigsc` 分类扣减 `minigsc_total`。公开成绩选择不走信号，仅在比赛期间写入 Redis 比赛缓存。

效率打卡赛的 Tournament/Participant 保存信号同样绑定公共缓存更新与 TournamentUser 补齐接收器；只保留父类的缓存删除和积分撤回接收器，避免重复撤分。`weekly_eff.signals` 单独维护原始浮点 best 与对应年/周：数据库在当前事务内保存，Redis 在提交后发布；无历史成绩时三个字段一起清空，移除 best zset 成员。已颁奖取消资格由同一 worker 执行 participant 删除，仍触发这些信号，不删除录像文件；重试已删除记录不重复扣分。

效率 best 保存信号仅在成绩字段相关且比赛已颁奖时查询用户汇总、定向比赛子类；普通报名只由公共创建信号补齐 `TournamentUser`，不重复做 best 查询。删除效率赛 participant 时，若用户汇总缺失则先补建默认行，再从剩余已颁奖成绩重建 best；补建不恢复已丢失的历史积分。

2026 年竞速打卡赛年度勋章由管理员发放。赛果结算、更正及取消参赛资格均不会自动发放或撤销这两枚勋章。

导入录像在 `create_from_parser` 中提前设置来源 `upload_time` 供 `pre_save` check-in 使用，创建后再次显式保存以覆盖 `auto_now_add`；既有文件仅当本次时间更早时保存。两种保存仍走状态队列和排行信号，不用 `QuerySet.update` 绕过副作用。

仅修改 `upload_time` 也会沿用录像保存信号入队勋章刷新。工人在发布摘要前核验受影响的当前及历史证据，即使成绩和档位未变，也会校正授予日期、证据和阶段日志；上传时间改早或改晚均适用。新手集合与三阶勋章保留完整的分项录像 id，任一分项改时都可重新计算首次完成时间。人工锁定的授予不被覆盖。

| 图中名称 | 函数 |
| --- | --- |
| 删除小游戏排行成绩 | `minigame.signals.delete_cached_score` |
| 捕获字段旧值 | `capture_video_update` |
| 比赛录像检测 | `checkin_video_before_create` |
| 发布最近变更 | `publish_video_updates_on_save` |
| 更新用户录像统计与上传额度 | `update_video_count_on_video_save` |
| 删除用户录像统计 | `update_video_count_on_video_delete` |
| 删除关联扫雷资料 | `userprofile.signals.delete_user_ms` |
| 提交后清理 PB 衍生榜成绩 | `speedranking.pb_derived.signals.delete_derived_records` → `services.remove_player` |
| 将比赛录像挂载到比赛 | `add_created_video_to_checked_tournaments` |
| 刷新pluck纪录 | `refresh_custom_pluck_rank_on_video_save` |
| 提交后补位pluck纪录 | `refresh_custom_pluck_rank_on_video_delete` |
| 清理录像扩展记录 | `videomanager.signals.delete_video_expansion` |
| 提交后更新效率纪录与必要补位 | `effranking.signals.refresh_ranks_on_video_save` |
| 提交后补位效率纪录 | `effranking.signals.refresh_ranks_on_video_delete` |
| 提交后更新pluck榜缓存与必要补位 | `customranking.services.sync_video` |
| 更新比赛缓存 | `update_cache_on_tournament_save` |
| 删除比赛缓存 | `update_cache_on_tournament_delete` |
| 更新参赛缓存 | `update_cache_on_participant_save` |
| 创建用户比赛汇总 | `ensure_tournament_user_on_participant_create` |
| 计算自定义比赛实际撤分 | `capture_general_revoked_points` |
| 保留自定义比赛站外身份 | `preserve_general_participant_identity` |
| 刷新GSC历史最好 | `update_best_score_on_gsc_participant_save` |
| 刷新周赛历史最好 | `update_best_score_on_weekly_participant_save` |
| 重算GSC历史最好 | `update_best_score_on_gsc_participant_delete` |
| 重算周赛历史最好 | `update_best_score_on_weekly_participant_delete` |
| 保留竞速赛制上下文 | `weekly.signals.select_weekly_tournament_before_participant_delete` |
| 刷新效率赛历史最好 | `weekly_eff.signals.update_best_score_on_weekly_eff_participant_save` |
| 重算效率赛历史最好 | `weekly_eff.signals.update_best_score_on_weekly_eff_participant_delete` |
| 删除参赛缓存 | `remove_participant_cache_on_delete` |
| 撤回已发比赛积分 | `revoke_rank_score_on_participant_delete` |
| 补录比赛录像 | `add_existing_videos_to_participant_tournament` |

录像数量的三个口径为非比赛 `video_num_total`、比赛 `video_num_tournament`、合计 `video_num_all`；文件空间对应 `video_size_total`、`video_size_tournament`、`video_size_all`，按实际存储的 `stored_file_size` 累计字节，空值回退到原始 `file_size`。两个合计字段均由数据库 `GeneratedField` 自动求和。

创建时在比赛 `pre_save` 检查完成后按 `ongoing_tournament` 归类。保存时复用 `videomanager` 捕获的旧值，处理 `stored_file_size`、回退使用的 `file_size` 及玩家归属变更，并即时查询该录像当前是否具有比赛标记或比赛关联。手动压缩使用 `QuerySet.update()` 切换文件后，在同一事务发送 `videomanager.events.video_storage_changed`；`msuser.signals.update_video_size_on_storage_change` 按当前归属增减空间差额，随转换一同提交或回滚，不触发用户全部录像聚合。删除时在 `pre_delete` 中读取当前存储大小及比赛归属，避免级联删除先清除比赛关联。

统计字段使用硬编码的 `if/else` 分支，通过 `F()` 更新。数量、空间及需要提升的上传额度合并为一次 `UserMS UPDATE`；归属转移用 `CASE WHEN` 在一条 SQL 中同时扣减原玩家、增加新玩家，额度仅允许提升新玩家。不涉及统计或额度变化时不发出用户统计 `UPDATE`。两个合计由数据库同步生成。

补录匹配及关联规则保持不变，比赛关联增删、清空和比赛删除均不立即调整统计；比赛公开也不直接改变统计。此后增删、大小或归属修改按录像当前比赛归属处理，允许统计产生临时偏差，统一由 `refresh_video_counts` 全量重算修复，不保存历史分类标记。重算通过 `EXISTS` 检查比赛关系，将比赛标记及任意比赛关联合并判断，每批事务仅写入用户统计，避免同一录像多比赛关联重复累计。绕过信号的批量导入或更新也通过重算命令补齐。上传额度计算规则保持不变，写入合并到 `update_video_count_on_video_save`。

`Tournament` 及 GSC、MiniGSC、Weekly、WeeklyEff、General 子类保存信号分别绑定同一个 `update_cache_on_tournament_save`，同步公共 allow_arbiter 属性。相应 participant 子类也共用 `update_cache_on_participant_save`，只在缓存字段变化时注册提交后刷新；创建站内记录时，在当前事务回填按 upload_time/标识匹配的录像，AVF 还要求定向后的比赛 allow_arbiter=True，不用 on_commit，不修改 ongoing_tournament。实时 AVF checkin 同样按该属性过滤比赛。`ensure_tournament_user_on_participant_create` 另在创建时确保 TournamentUser，站外跳过。General 仅更新 rank/rank_score/row_data 不触发报名缓存更新或回填，不新增 best 信号。

缓存删除只监听父类，多表继承删除仍触发父表接收器。需要 best 的赛种由各自 participant 子类信号处理，数据库 best 随当前事务更新，不能改为 on_commit。General 的默认成绩及手工成绩不影响其他赛种 best。

`preserve_general_participant_identity` 接收 UserProfile.pre_delete：读取本站用户的 General 参赛记录，按比赛 ID 顺序锁定父表，在同场站外名称中检查冲突并生成稳定的注销名称，直接 UPDATE display_name；随后沿用 user 外键 SET_NULL，不改成绩或重新分配份额，不触发 participant 保存信号。提交后 remove_user 清理该用户的报名和积分缓存，并重新读取其主办比赛更新 host_id 缓存。基础 userprofile app 不反向引用 tournament。

General 的维护级联删除由 `capture_general_revoked_points` 在父类 pre_delete 读取比赛状态、weight 及删除前全场 SUM(rank_score)，将归一化后的实际积分暂存到实例；所有 pre_delete 先于真正删行，不能使用删除后已缩小的分母。post_delete 撤回这个实际值，而不是原始 rank_score；NORMAL 未发分记录不撤分。AWARDED 的普通删除和取消资格 API 仍拒绝 General，维护路径不构成用户侧例外。

`revoke_rank_score_on_participant_delete` 仅监听父类 `TournamentParticipant.post_delete`，实例、QuerySet 和比赛级联删除都会执行一次，不重复绑定子类。匿名参赛者和 `rank_score=0` 跳过。其他赛种记录在删除事务内锁定既有 `TournamentUser`，调用 `add_score(-rank_score, tournament.end_time, category=...)` 撤回已发积分；当前积分按比赛结束时间衰减到该用户保留的 `last_updated`，历史总分与所属 GSC/竞速赛制/效率分类总分扣除未衰减原值，竞速同时扣除 `weekly_total`。数据库扣分不使用 `on_commit`，回滚会连同删除一起撤销；仅 Redis 积分排行在提交后刷新，仍使用既有年度锚点。保留 TournamentUser，不自动重排剩余选手；需要重排并修正其积分时运行 `refresh_tournament_scores`。有已发积分却缺少 TournamentUser 属于数据完整性错误，不静默跳过或补建零分账户。

勋章定义由 `medal/definitions.py` 静态提供，无配置表保存或目录缓存失效信号。`medal.signals.enqueue_medal_refresh_on_video` 监听 `VideoModel` 的保存和删除，事务提交后为当前玩家入队 `task_refresh_player_medals`，并记下这次碰到的录像 id。退审、成绩变差、换玩家和删除会带上受影响难度。保存时如果录像上已经记下旧的 `player_id`，旧玩家也入队。`medal.signals.enqueue_medal_refresh_on_profile` 检查实际模型字段 `_realname`，资料保存且实名可能变化时入队全量刷新。`medal.signals.enqueue_medal_refresh_on_saolei_link` 在扫雷网平台绑定保存或删除时入队全量刷新；其他平台不入队。标识批量绑定、解绑带上本批录像 id 入队增量刷新；解绑另带受影响难度并使新手集合过期，与单条录像退审一致。本批超过 `medal.utils.REFRESH_VIDEO_ID_LIMIT` 条、涉及多名玩家、未提供录像 id、未显式声明 `lost_qualification`（`True` 或 `False`），或声明失去资格却未附带 `lost_levels` 时，入队全量刷新。接收器不直接评估勋章，也不在 `userprofile` 或 `accountlink` 里引用勋章。

`medal.signals.invalidate_summary_on_evidence_delete`监听`VideoModel`及`TournamentParticipant`的`pre_delete`。在授予证据外键被`SET_NULL`前查询受影响玩家，按主键顺序取得玩家锁，并在同一删除事务内删除对应`PlayerMedalSummary`。事务提交后再删 `medal:display:v4:{user_id}`；删除回滚时摘要和状态键都还在。下次摘要读取补齐已置空的证据链接。自然进度和授予资格继续由既有后台评估处理；展示键删除不改变 `MedalScan`；下一次录像刷新仍增量处理受影响难度和证据，展示读取缺键时批量查摘要或授予回填，不回扫历史录像。

标识绑定、解绑和比赛录像公开保留 `QuerySet.update()`，它们不会触发 `post_save`。业务入口通过 `videomanager.events.videos_bulk_changed` 发送受影响的 `player_ids`，可选附带单名玩家的 `video_ids`、是否有录像失去资格的 `lost_qualification` 及其难度 `lost_levels`，由勋章接收器去重，并为每名玩家注册独立的 `transaction.on_commit(..., robust=True)` 回调；事务回滚不入队，单名玩家入队失败会记录错误日志，不阻断其他玩家或缓存更新。比赛批量公开的变更缓存及各排行也分别使用独立的 robust 提交回调，缓存与勋章入队互不依赖成功；这些回调暂不自动重试。入队函数在 MySQL 上以按「玩家 ID 加库名」命名的 `GET_LOCK` 串行化，在入队事务提交后释放，不锁玩家行，因此不等待正在运行的勋章评估；命名锁只在入队方之间竞争，正常持有毫秒级；等锁超过 `medal.utils.QUEUE_LOCK_TIMEOUT` 秒时不再等待、记录警告并照常入队，此时可能多排重复任务，任务在玩家行锁下串行执行，结果不变。释放结果不是成功时同样记录警告并关闭连接，避免持久连接上遗留的会话锁拖慢后续入队。非 MySQL 数据库不使用命名锁，改由入队事务锁定玩家行串行化。入队事务为 `durable`，嵌在外层事务中调用会直接报错，业务事务内须经 `transaction.on_commit` 入队。在数据库按任务路径、`READY` 状态和玩家参数判断是否已有任务，不读取全队列 JSON。新插入的 `task_refresh_player_medals` 优先级为 1，3 秒后才可执行；已有 `READY` 任务时合并参数，不推迟原有较早时间；异常过晚时间提前到当前 3 秒延迟上限。合并查询期间若任务已被 worker 领取，另排新任务承接变更。补发任务优先级仍是 0，创建后即可执行。`on_commit()` 回调仍同步执行，不能据此认定请求没有入队开销。

## 录像存储转换

新上传和导入在 `VideoModel.create_from_parser` 中先尝试压缩校验，成功保存归档，失败保存源文件并将压缩格式记为 `0`；创建录像仍正常触发已有的比赛、统计、排行和勋章信号。原始 `file_size` 和解析结果的含义不变。

`compress_video_files` 通过主键、原路径及原压缩格式作为条件执行 `QuerySet.update()`，不调用模型 `save()`，不触发保存信号。转换服务在提交后检查旧文件的数据库引用并清理文件。原始大小、哈希、审核状态及比赛信息保持不变，存储转换不重算排行或录像数量，也不依赖 django-cleanup 的保存信号完成路径切换。
