---
title: 缓存结构 - 开源扫雷网
description: 开源扫雷网Redis/Django缓存结构详解，包括录像队列、玩家排行、比赛缓存等数据结构和读写流向。
---

# 缓存结构

## 知乎关联资料

知乎关联不新增 Redis 或浏览器缓存。`accountlink.AccountZhihu` 保存 32 位字符串 ID、本站归属、昵称、`url_token` 和上次成功更新日期；未取得资料时日期为空，不保存头像、统计或原始响应。SDK 客户端仅在 worker 进程内复用以沿用其默认请求间隔，不缓存资料。

资料任务保存在既有 `DBTaskResult` 中，参数为知乎 ID、本站用户 ID 和申请行 ID；三者相同的 READY/RUNNING 任务复用。成功任务（含受控业务失败结果）保留七天，FAILED 保留排查；不使用 Redis 进度键。业务规则与部署见 [accountlink README](https://github.com/eee555/open-minesweeper/blob/dev/back_end/saolei/accountlink/README.md#知乎)。

## 录像分享预览

首版只上线后端，不展示分享 UI。维护者通过 `/video/<id>` 手动验证 QQ 卡片；当前图片接口为 `/api/video/share/v2/<id>.png`。两个端点都只允许 `ongoing_tournament=False` 的录像，不限制审核状态，与播放、下载的匿名可见性一致。缓存命中也校验可见性，本人及管理员也不能通过分享端点取得未公开比赛录像。

`VideoModel.board` 位图与 `level` 生成完成棋盘，最多 24×30、16px/格，直接取用随代码发布的 WinmineXP 原生像素图块；OG 宽高与绘图共用尺寸计算。缺少 board 时使用固定的 192×192 占位图。PNG 缓存在 `MEDIA_ROOT/thumbnail/<video_id>-v2-<board和level摘要>.png`，样式版本同时进入对外图片 URL。重新解析后的新摘要不会读取旧缓存，旧版本及旧摘要文件按冷数据回收。删除录像在提交后尽力删除当前已知缓存，不枚举目录。

图片始终通过 `X-Accel-Redirect` 交给现有 Nginx `/internal-media/` location；Django 响应体为空，包括 DEBUG 和占位图。目录不可写、生成失败或转发后文件被清理时允许请求失败，不提供 PNG 直返或 Nginx 错误回跳。图片响应使用 `Cache-Control: no-cache`；站外平台已有卡片的更新时机由平台决定。本地图片验证也需要 Nginx。

Redis 使用 `saolei_website` 连接，只有两个固定键：

| 键 | 值与生命周期 |
| --- | --- |
| `video:share-preview:count` | PNG 数量参考值，无 TTL；新增后递增，删除后尽力递减，允许并发失真。 |
| `video:share-preview:cleanup-pending` | 入队批次 token，`SET NX`，TTL 300 秒；合并重复入队，不作为执行锁。任务结束或入队失败后尽力释放本批次标记。 |

参考计数达到 2 万张，或缺失、无效、为负时，由图片请求入队 `videomanager.tasks.task_cleanup_share_previews`。请求不扫描目录，Redis/入队错误只记录日志。现有单 `db_worker_robust` 串行扫描实际 PNG 数量，达到阈值后按 mtime 从旧到新删除到约 1.6 万张，再重新扫描并回写数量；不凭 Redis 值决定删除量。允许扫描、生成、删除及回写之间的竞态，不使用文件锁或 Redis 执行锁，2 万张不是严格磁盘配额。

清理仅匹配本功能的文件名，不跟随符号链接，不删除临时文件、共用占位图或其他目录内容。手动清理和只校准计数也通过管理命令入队，见[管理命令](./management-commands.md)。首版部署前运行 `prepare_share_preview` 准备共用占位图；没有历史缩略图预热步骤。

## 邮件通知额度

邮件额度不放在 Redis，使用 `userprofile.EmailSentQuota` 的固定主键 `1`，只保存 `quota_date` 与当日保守占额数 `count`。通知与验证码共用 2000 封上限，跨日原地重置，不保存历史行。日期按 `EMAIL_QUOTA_TIME_ZONE` 计算，默认 `Asia/Shanghai`（UTC+8），已对齐确认的供应商重置时区。

并发首次创建先单独提交唯一主键插入，避免 MySQL 重复键共享锁与随后行锁升级产生死锁；随后在独立事务中锁行，重新读取日期、检查限额并加一，提交后才连接 SMTP。失败或超时不退额，同日重启不清零。首次部署应先同步平台当日已用量，之后不重复初始化。

订阅位保存在 `UserProfile.email_notification_mask`，通知语言保存在 `UserProfile.language`（`zh-cn`、`en`、`es`，默认 `en`）。两者只随本人登录及资料响应返回，不进入公开用户缓存；可分别修改，保存时锁定用户行，仅更新提供的偏好。通知复用现有 Django Tasks 数据库队列，没有通知项或摘要表，也不使用 Redis 待发缓存。

比赛邮件新增四个独立且默认关闭的订阅位：管理员申请 4096、管理员取消 8192、主办方过审 16384、主办方取消 32768，旧位保持不变。新申请接收器只读取已保存实例，审核/取消入口复用已有状态变化发布事件；提交后的回调仅入队。worker 使用父表比赛 ID 和当前状态查询 `Tournament`，批量 `select_subclasses()` 获取比赛名称，再预取 `UserProfile` 主办方；管理员通知查询当前管理员订阅者，主办方通知按当前 `host_id` 分组，不读取参赛者表或录像。正文渲染不再查询数据库，不新增缓存键或数据库字段；比赛结算的参赛者通知链路保持不变。

## QQ 登录临时状态

`userprofile/qqconnect/cache.py` 使用 Django 默认 cache，键前缀 `userprofile:qq:`，TTL 统一为 600 秒：`flow:{state}` 保存模式、appid、会话 HMAC 与绑定用户 ID；`active:{session_hmac}` 和 `user:{user_id}` 标识当前有效授权；`used:{state}` 一次性占用或标记撤销。原始 Session key 不进入这些缓存值。

`pending:{session_hmac}` 临时保存已确认的 appid/OpenID、可选 unionid 和昵称／头像，供匿名用户明确确认注册；不包含 token、code 或 secret。`registered:{state}` 防止重复确认。取消或重新开始会移除 pending，过期自动失效；未确认前不创建数据库账号。绑定与解绑按用户行锁串行化，删除身份立即撤销用户的在途授权。此处是短期授权状态，不是可恢复的任务队列或公开资料缓存。

本文记录项目当前使用的 Redis / Django cache 结构，以及缓存与数据库、API 之间的读写流向。数据库字段结构以各 app 的 `models.py` 为准，这里只记录缓存中实际保存的数据结构。

## GitHub 授权临时状态

GitHub 使用默认 Django cache（当前 Redis DB 1），所有键 TTL 为 600 秒，不保存访问令牌或公开资料。`accountlink:github:flow:{state}` 保存用户 ID、登录会话 HMAC 指纹和 PKCE verifier；`accountlink:github:active:{user_id}` 保存该用户最新的 state，新授权覆盖旧流程；`accountlink:github:used:{state}` 通过 `cache.add` 原子占用为 `True`，防止多个 worker 重复消费同一回调。只有匹配本人及会话的请求能占用状态。撤销时该 state 的 used 标记改为 `revoked` 并删除 flow 数据，不删除 active 指针；指针自然过期或被下一次授权覆盖，避免误删并发创建的新授权。删除已绑定账号在删除事务内持有用户行锁时立即撤销，不推迟到 `on_commit`，确保在途回调取得同一行锁后无法恢复关联。删除回滚保留数据库关联，但不恢复授权缓存，用户需重新发起授权；没有绑定账号可删除的本人取消操作也立即撤销。前端取消接口按 state、本人及会话校验，不影响较新的授权。清理缓存只会使未完成授权失效，用户重新发起即可，不影响已验证的数据库关联。

## 扫雷网绑定确认凭据

扫雷网绑定协议 v2 使用默认 Django cache（当前 Redis DB 1）保存短期确认凭据，键为 `accountlink:saolei:bind:{token}`，TTL 为 24 小时。值为 `{confirmer_id, uid, username, sync}`：分别表示本站确认者 ID、扫雷网 uid、确认时的扫雷网用户名和同步开关。只有绑定事务成功提交后才写入；`/api/accountlink/saolei/bind/status` 只接受本次令牌自己的凭据，并要求扫雷网 uid 一致、当前 `AccountSaolei.parent_id` 仍等于 `confirmer_id`。扫雷网侧取消申请时直接返回 pending；历史绑定、换绑后的旧凭据以及没有凭据的已核销申请均不视为本次确认。清理缓存不会影响数据库中的既有绑定，但尚未核销的申请需要在开源扫雷网授权页重新确认以生成新凭据。

## 录像与账号数据

扫雷网首批迁移由 [sync_saolei_api](./management-commands.md#sync-saolei-api) 串行执行。手动目录刷新由 `task_sync_saolei_catalogue` 执行，API 仅入队和查询，前端每两秒轮询；同账号、归属和刷新模式的 READY／RUNNING 任务复用。任务参数保存当时归属，执行及查询重新核对绑定；关闭窗口或停止等待不取消后台任务。复用 `DBTaskResult` 保存结果，成功任务保留七天，业务错误作为任务结果返回，框架失败保留排查；不增加 Redis 任务缓存。录像文件仍由前端逐条导入。`AccountSaolei.auto_sync=True` 的账号（默认开启）每日由 APScheduler 直接同步目录并每批最多 50 条刷新详情元数据，每小时由 Django Task 尝试导入未完成来源。目录与 `AccountSaolei.video_sync_cursor` 同数据库事务提交，`video_update_time` 仅标记目录扫描完成，不代表全部详情或文件成功；游标不等待详情或文件导入。创建本站录像和修正同主录像上传时间仍经过既有保存信号及排行缓存更新。

`saolei:throttle:data` 和 `saolei:throttle:download` 是网页、worker 和命令共享的上游节流键，只存常量 `1`，由 Redis `SET NX PX` 原子占用，分别在 2100ms、400ms 后自动过期。没有用户数据或密钥。各客户端竞争同一额度，最多等待 6 秒；不要手动清除正在使用的键。

`SaoleiApiVideo` 不保存录像文件地址，也没有单独的 URL 缓存：上游已恢复可选的 `fileUrl`，本站继续用 `remote_id` 请求 `https://saolei.wang/video/download/{id}`，文件名取下载响应的 `Content-Disposition`。目录与批量详情只维护元数据；详情缺项保留已有信息。自动导入和命令 videos 阶段不重复请求详情，前端单条手动导入仍先取得该条最新详情。

目录写入时临时使用响应中的 `hash2`（原始文件 SHA256 的前 96 位），来源表和缓存均不保存它。有效的 24 位十六进制字符串归一化为小写后，通过同一个加锁查询匹配同主、尚未关联的本站 `original_hash`；白名单内、未被拒收且未关联的来源可直接绑定，并沿用更早上传时间规则。匹配、时间修正、关联与本页游标同事务提交，排行准入覆盖提交回调。已有来源关联保持不变；无效摘要、未命中及异主匹配不影响目录落库，后续导入按实际下载文件计算摘要并检查冲突。

`SaoleiApiVideo.import_rejected` 在数据库中持久化，不使用缓存。单条手动导入仅记录导入服务明确报告的文件校验拒收，网络故障保留重试机会；自动任务和命令的批量导入在其他失败后也会单独设置标记，避免自动反复尝试，鉴权失败和限流除外。目录刷新及 `--full` 不清除此标记，网页和自动任务在下载前跳过。站长可通过 `sync_saolei_api` 的文件阶段强制重试（该阶段忽略标记），或在 Django shell 清除标记。

MSGames 手动列表同步使用 `accountlink.msgames.tasks.task_sync_msgames`，复用 Django Tasks 的 `DBTaskResult` 保存状态和业务结果，不增加 Redis 进度缓存。列表 API 仅入队／查询，前端每两秒轮询；单条录像保持同步导入和五秒超时，批量逐条等待响应。列表重复提交复用同一关联的 `READY/RUNNING` 任务。任务参数包含当时的账号归属，执行与查询均防止解绑重绑后误用旧任务。成功完成的任务保留七天，由既有任务清理流程分批删除；返回业务错误的任务同样适用，框架标记 `FAILED` 的任务保留用于人工排查。

录像解析字段现在由前端 IndexedDB 按 ID 缓存。普通查询返回 ID 和网站动态字段，再批量补全；`staticdetailbatch` 同时返回 `board, version, cpath, epath, ebspw, etpw`。API 的 `board` 是标准 Base64 雷位图或 `null`，service 在收到响应后解码一次，内存及 IndexedDB 保存 `Uint8Array | null`，预览直接读取二进制。录像表缓存版本为 3（数据库结构版本仍为 2）：升级时用游标扫描一次公开及用户作用域，删除缺少上述任一字段或值为 `undefined` 的记录，保留完整记录并将其中的 Base64 board 原地转为 `Uint8Array`；无法转换的记录删除。字段齐全且值为 `null`、`0` 或空版本字符串的记录保留，用户资料表不受影响。接口无需携带缓存版本。接口和 Redis 改动前后字段表见仓库 `front_end/src/services/videoService.md`。部署后运行 [compact_video_cache](./management-commands.md#compact-video-cache) 压缩存量载荷。

`VideoModel.ebspw`、`etpw` 是可空数据库字段，分别对应 ms-toollib 的 `expected_bbbv_solved_per_win`、`expected_time_per_win`（秒），由详情接口返回并进入浏览器缓存。这两个字段实际变化时也发布录像增量通知，Redis 变更快照仍只保存动态元信息。历史数据使用现有 [refresh_videos](./management-commands.md#refresh-videos) 手动全量刷新。

录像缓存首次升级扫描非空表时显示全局进度弹窗，包含删除项在内，按实际扫描记录数报告 `已处理 / 总数`；每 100ms 至多刷新一次，末条完成立即更新。弹窗在事务提交后关闭，失败时也清除进度状态，后续读取可重试。空表及已完成迁移的版本不显示弹窗，普通录像下载仍使用菜单栏和表格的窄条；数据库结构版本 2、录像缓存版本 3 均不因进度展示而递增。

`GET /api/video/{id}/board` 独立返回 `{level, board}`，其中 `board` 是现有数据库位图的标准 Base64，历史缺失数据为 `null`。接口按主键读取雷盘及权限字段，不读取录像文件、不写入 Redis 或浏览器缓存，响应使用 `Cache-Control: no-store`。可见性沿用录像详情接口：公开录像匿名可读，未公开录像仅本人可读。生产 Nginx 将该路径加入公开 GET 的 CORS 白名单，并处理 OPTIONS 预检；部署时需同步配置并重载 Nginx。格式及用法见[数据爬取指南](./data-crawling.md#获取单个录像的雷盘)。

旧竞速排行榜及新闻的读写逻辑已移除，可运行`python manage.py delete_legacy_speedranking_cache`清理旧个人纪录hash、排行zset及`news_queue`。支持`--dry-run`预览，具体范围见[管理命令文档](./management-commands.md#delete-legacy-speedranking-cache)。

`UserMS` 的录像数量及文件空间保存在数据库，不按级别、模式或 NF 分类，也不涉及 Redis 清理。创建时按 `ongoing_tournament` 归类；全量重算时，`ongoing_tournament=True` 或关联到任意比赛的录像属于比赛口径，包括已公开、已结束比赛的录像。同一录像关联多个比赛只计算一次。空间按实际存储的 `VideoModel.stored_file_size` 求和，空值回退到原始 `file_size`，单位为字节；已压缩录像统计压缩后的大小。

| 口径 | 数量字段 | 文件空间字段 |
| --- | --- | --- |
| 非比赛录像 | `video_num_total` | `video_size_total` |
| 比赛录像 | `video_num_tournament` | `video_size_tournament` |
| 全部录像 | `video_num_all` | `video_size_all` |

两个 `*_all` 字段均为持久化 `GeneratedField`，由数据库计算比赛与非比赛口径之和，不直接写入。上传额度 `video_num_limit` 独立维护，额度检查继续使用非比赛数量 `video_num_total`。

删除 `UserProfile` 时，`userprofile.signals.delete_user_ms` 在同一删除事务内按真实 `userms_id` 删除关联 `UserMS`，其 `Identifier` 按外键级联删除。实例和 QuerySet 删除均生效；从 `UserMS` 发起的级联沿用原删除收集器，避免重复清理。历史上没有关联用户的 `UserMS` 可用 [cleanup_orphan_userms](./management-commands.md#cleanup-orphan-userms) 分批清理；该命令不写 Redis，已关联用户的记录保留。

纪念账号没有专用缓存，旧身份及 Redis 残留由站长在服务器上使用已有工具清理，也需核对录像变更缓存中保留的删除记录。公开姓名与头像沿用现有更新周期，不在网站启动时强制失效；`is_memorial` 行缓存列缺省为 false，其他浏览器可在正常更新前暂时显示旧姓名。建档和补录像规则见 `back_end/saolei/userprofile/README.md`。

用户数据库页 `/database/users` 通过 `GET /api/userprofile/query` 直接读库，不使用用户资料 IndexedDB 缓存：录像统计变化不会更新 `UserProfile.date_updated`。查询集中在 `common.services`，每个非空页执行计数、用户及统计、当前页已验证关联 ID 三次查询。`AccountLinkQueue(platform, identifier)` 联合索引用于平台 ID 精确查询，用户外键索引用于分页后的批量读取。接口用法见仓库 `back_end/saolei/userprofile/README.md`。

玩家认证改为有向边表 `UserVerifyEdge`：`(from_user, to_user)` 唯一约束防止同向重复边，两个外键索引分别支持查入边与出边，允许多入边、多出边和环。图结构与节点状态直接读库，不缓存到 Redis；三类写入（普通主动认证、管理员设置 `verified`、站长完整批次）都在请求内的单个数据库事务完成，公开资料缓存仍按 `infoupdated` 的正常周期失效；本人响应提供实名与 `verified`，前端 `UserProfile.canSubmitReplays` 根据有效用户 ID、实名或认证即时计算，不另存准入状态。后端上传与比赛接口仍独立校验实际准入。Redis 只保存站长维护会话状态与写入串行锁两个短 TTL key（前缀 `userprofile:verification:`）：会话超时自动恢复服务，提交批次或站长主动结束立即释放，Redis 重启后会话消失、服务按未开启处理；锁带 TTL，进程异常退出后自动释放。读会话状态是无锁的纯读操作，过期或损坏的数据直接视为「未开启」，不在读路径删除 key（否则可能删掉读取之后新建的会话），残留交给 TTL 清理；主动删除只在持有写入锁的结束/提交流程中执行。规则见仓库 `back_end/saolei/userprofile/PLAYER_VERIFICATION_PLAN.md`。

补录逻辑及延迟重算行为保持不变：比赛关联变化不立即调整统计。删除、文件大小及玩家归属变更按该录像当前的比赛标记和关联归类，允许与原先计入的口径存在偏差，统一由 [refresh_video_counts](./management-commands.md#refresh-video-counts) 全量重算修复；不保存历史统计分类字段。迁移后需先运行重算命令补齐历史统计。

保存信号中数量、文件空间及需要提升的上传额度合并到一次 `UserMS UPDATE`；归属变化通过一条 `CASE WHEN UPDATE` 同时处理两位玩家。手动压缩切换 `stored_file_size` 后，在同一事务发送 `video_storage_changed`，只查询该录像当前比赛归属，再按存储大小差额更新对应口径，不重算该用户的全部录像，也不修改原始 `file_size`。所有统计字段使用固定字段名与 `if/else` 分支，不动态拼接。部署此统计口径变更后，运行一次 `refresh_video_counts` 修正已有统计。

旧 World 监控页面及其 CPU/网络 IO 采集已移除，不再读写历史采样；旧 `/monitor/io_cpus/` 和 `/monitor/capacity/` 不恢复。部署并停止旧采集进程后，可按固定名称清理 `saolei_website` Redis DB 中的五个遗留 key，无需遍历其他 key：

```bash
redis-cli -n 0 DEL io_s_old io_r_old io_s_spds io_r_spds cpus
```

扫雷网旧站爬取及旧来源列表、统计查询已关闭，账号关联保留。首批仅由管理命令使用新来源结构同步目录和导入文件；旧爬取任务不会访问外站或写入业务数据。具体入口见仓库 `back_end/saolei/accountlink/README.md`。

## 作品排行

作品页 `/api/media/works` 直接查询 MySQL，支持类型和语言筛选，默认 `sort=submitted` 按投稿时间 `submitted_at` 倒序，也支持按热度、累计投喂或发表时间 `created_at` 倒序，以原始排序值和 ID 进行游标分页。没有 COUNT / OFFSET，不缓存单件作品排行。四个排序索引为 `(hot_value DESC, id DESC)`、`(likes DESC, id DESC)`、`(created_at DESC, id DESC)`、`(submitted_at DESC, id DESC)`，均不包含 `status`；类型复用 `(format, suffix)` 唯一索引前缀，语言新增单列索引，允许 MySQL 选择过滤和额外排序。旧 `/ranking` 已移除，管理员仍使用 `/latest`。

Redis 只保留三个固定键：作者汇总榜 `media:rank:user:hot`、`media:rank:user:likes`，以及存储 Redis 热度基准 `T_r` 的 `media:hot:anchor`，没有 TTL。两个 ZSET 只汇总 `verified` 作品；全表统一的 `T_db = Media.hot_value_updated_at` 是数据库基准，作者缓存热度按 `decay(T_db, T_r)` 折算。作品游标接口不再读取或返回 anchor，作者榜响应 anchor 仍为 `T_r`。三个键均纳入监控固定内存清单。

投喂已审核作品、审核通过和站长硬删除后，通过 `services.sync_user_scores()` 在数据库聚合作者已审核作品总分，使用 `cache.set_user_scores()` 在一个 `pipeline(transaction=True)` 中覆盖作者两个绝对分数，无剩余作品则移除该作者。请求路径保留 1 秒 Redis 超时；失败只记日志，不回滚业务、不排任务或重试。待审核投稿不改变作者榜，不触发同步。

低频人工 [refresh_media_rankings](./management-commands.md#refresh-media-rankings) 继续支持 `--reference` 推进全表 `T_db`，并重建作者两榜和 `T_r`；`--rebuild-only` 只纠偏，`--check` 只读比较作者榜与数据库。重建先写 `media:rebuild:*` 临时键，再原子发布；并发增量被重建覆盖的短暂漂移沿用原有约定。推进 `T_db` 是罕见维护事件，不兼容此时查询竞态，不额外检测或使游标失效。

新版本上线且旧进程全部退出后，定向删除废弃键 `media:rank:hot`、`media:rank:likes`。不要连带删除作者两榜或 anchor。GitHub 来源仍使用 `g_r` 与仓库数字 ID，不增加外站缓存或同步任务。

## 服务器监控快照

`GET /api/monitor/summary` 一次返回 `{videosummary, tasksummary, diskusage, memoryusage}`，前端服务器页面只请求一次，再分发给各张卡片。APScheduler 的 `refresh_monitor_snapshot` 启动时立即执行，此后每 5 分钟复用 `monitor/services.py` 的采集函数，发布监控 JSON。开发环境默认写入 `BASE_DIR/runtime/monitor.json`；生产环境写入与 `STATIC_ROOT` 同级的 `runtime/monitor.json`，与源码目录分离。生产 Nginx 直接提供该文件；本地 Ninja 接口也只读文件，不在请求中采集。文件不存在时返回 503。

前三项沿用原有统计字段，增加 UTC `sampled_at`；`memoryusage` 包含 `memory` 和 `redis`，各自保留采样时间。首次采集失败的统计项为 `null`；内存块仍使用下文的 `unavailable` 结构。后续某项采集失败时保留其上次成功结果及原时间，其他项正常更新。内存两块也独立保留旧样本。读取采样时间可以判断调度停止或持续失败导致的数据过期。

发布前按 `monitor/schema.py` 校验，在同目录完整写入临时文件，再用 `os.replace` 原子替换，失败不破坏正式文件。Nginx 对精确路径设置 JSON 类型、`Cache-Control: no-cache` 和 `open_file_cache off`，避免替换后继续使用旧文件描述符；请求限流由 Nginx 执行。目录需可遍历，文件以 0644 权限发布，确保 Nginx worker 可读。部署路径变化时同步修改 `default.conf`；可通过 `MONITOR_SNAPSHOT_PATH` 覆盖采样与本地读取路径。

采样与 Nginx 的 `alias` 必须指向同一文件。若只更新代码而未同步实际 Nginx 配置，或两者使用了不同路径，即使采样日志显示发布成功，请求仍可能返回 503。`start.sh` 会部署 `default.conf` 并重载 Nginx；手动部署时需同步配置，执行 `nginx -t` 检查通过后再重载。

旧的四个独立监控接口和 Redis 结果缓存已移除，旧结果 key 会按原 300 秒 TTL 自动过期。管理员任务页使用独立的 `GET /api/common/tasks/summary`，仅管理员可访问，每次直接查询数据库，不读取快照；任务删除、重启和清理不触发整份监控数据重算。首次部署或本地调试可执行 [refresh_monitor_snapshot](./management-commands.md#refresh-monitor-snapshot) 手动生成文件，再重启 APScheduler、检查并重载 Nginx。

### 内存采集口径

每块包含 `status`、UTC `sampled_at`、固定错误码 `reason`、非负整数 `total_bytes` 和固定分类 `groups`。进程按 uWSGI（含 master/workers）、本项目 APScheduler、Redis、MySQL、db_worker、其他进程聚合。Linux 统一采集 PSS，其他平台统一 RSS；RSS 可能重复计算共享页。合计仅覆盖进程驻留内存，主机总内存/可用内存单独放在 `memory.host`，不包含在图中合计内。本机 Redis 服务进程按进程名或可执行文件名汇总，Redis/MySQL 连接配置为远程或已知容器隔离时，进程块返回范围不足。

Redis 分类只读取业务代码直接确定的 DB 0 key，不执行 `SCAN`、`scan_iter`、`KEYS` 或排行榜成员枚举：

| 分类 | key 来源 |
| --- | --- |
| PB 榜 | `PBRankingCache.counts_key`；固定 hash 的 `HKEYS` 经校验后构造小榜 key；从 `UserProfile` 主键顺序每批最多 1,000 个 ID 构造用户 hash key。PB 衍生榜另由 `PBDerivedCache().keys()` 枚举 3 个成绩 hash 与 132 个小榜 key，均计入 `pb_rankings` 分类。元数据缺失不发现 key、不触发重建。 |
| 其他排行榜 | 扫雷网与强无猜各自的 `SpeedRankingCache(name, stats=RANK_STATS).keys`（各两个大榜，共 36 个 key）、`TopRankingCache().keys`（包含二十四个 top1 索引）、`ThrpRankingCache().keys`、`ThrpRKCRankingCache().keys`、`NFIOERankingCache().keys`、`TPERankingCache().keys`、`PathRankingCache().keys`、`MiniGameRankingCache().keys`、`MEDIA_CACHE_KEYS`（3 个作者统计键）、四种自定义 pluck 配置的 rank/detail key、比赛用户榜 key 和积分时间 key。 |
| 录像最近变更 | `video_updates_cache.key` 及 `video_updates_cache.metadata_key`，分别保存时间索引和动态快照。 |
| 其他 | `INFO memory.used_memory` 减去前三类；包含其他业务、会话、同实例 DB 1 通用缓存、孤立/历史/临时 key 和 Redis 开销，不枚举 DB 1。 |

所有已知 key 去重后以 `pipeline(transaction=False)` 每批最多 100 个执行 `MEMORY USAGE ... SAMPLES 5`，不存在的 key 为 0。该结果为估算，`redis.estimated=true`、`redis.samples=5`；总量为实例 `used_memory`，不同于进程 RSS/PSS。分类合计大于实例总量时不发布分布。两块共享 5 秒协作式采集预算，另限制最多 5,000 个进程和 50,000 个 key；阻塞中的 socket/查询仍受各自超时控制，因此 5 秒不是硬中断时限。

进程采集中退出的 PID 跳过；存活进程权限不足时整块不可用，并通过 `memory.unreadable_processes` 记录数量，不能当作零。不可用块的时间、总量和分类为 `null`，另一块可独立成功；已有成功样本时发布器保留旧值和时间。采集器日志仅记录安全原因、耗时和数量，不记录 PID、命令行、key 名或业务值。上线需以实际 APScheduler 用户验证 Linux `/proc` 权限，并抽查采集耗时、Redis 计量结果及文件更新时间。HTTP 请求失败时前端继续显示当前页面的上次成功结果。

## 总览

### 小游戏 `minigame`

每个白名单榜单使用 `minigame:rank:v1:{ranking_key}` ZSET（玩家 ID → 原始整数毫秒）、`minigame:detail:v1:{ranking_key}` Hash（玩家 ID → `{score, achieved_at}` JSON）及 `minigame:ready:v1:{ranking_key}` String（`1` 表示整榜初始化完成）。29 榜共 87 个固定键，均无 TTL，计入服务器内存统计的其他排行榜。反应训练新增六榜，复用相同键结构、初始化与重建逻辑。

分类请求一次返回左键或多指 9 列、标双 2 列或漏雷 3 列，以组内任一列排序。已初始化时用两轮 pipeline 读取标记、人数、页内玩家和全部列明细，不查询成绩表。空榜也保存初始化标记；单条上传不设置标记。未初始化时从数据库加载完整榜单；Redis 故障时整次请求批量回源数据库。

小游戏页排行榜抽屉仅读取所选配置的首页 20 人及登录用户位置，复用上述键，不初始化同组其他榜单或增加缓存键。含个人位置的响应禁止共享缓存，接口详情见后端 README。

成绩创建或严格改善后通过 `on_commit` 写 ZSET 和 Hash，删除后移除成员并保留初始化标记。管理员在「小游戏纪录」删除单项成绩及回放时也复用该信号，不影响其他配置的缓存。接受并发和重建的偶发覆盖；运行 `manage.py rebuild_minigame_ranks [--ranking-key key]` 可恢复缓存，不改数据库成绩。完整接口与取舍见 `back_end/saolei/minigame/README.md`。

最佳成绩对应的 v1 JSON 回放压缩为 7z，仅保存在 `MiniGameBestScore.replay_archive` BinaryField，不进入 Redis。缓存重建和排行榜数据库回源用 `defer('replay_archive')` 排除二进制回放字段。

### 用户姓名与隐私

前端 `user-info` 的姓名列直接兼容隐藏标记 `hidden`，无需调整数据库版本或检查间隔。资料保存成功后，`invalidateUserInfo(id)` 删除该用户的本地缓存并通知已挂载的 `PlayerName` 重新读取公开姓名；失效前发出的响应不会写回旧值。缓存删除失败时不影响已保存的设置，跳过该用户的旧缓存并重置检查时间以便重试。资格及隐藏状态变更更新 `date_updated`，其他浏览器仍由现有 `infoupdated` 流程按正常周期更新。Redis 排行继续只引用用户 ID。缓存流程见仓库 `front_end/src/services/userService.md`；授权、展示与迁移约定见 `back_end/saolei/userprofile/README.md`。

独立的本地初始化脚本 `dangerzone/init_local_test.py` 会清空本地 `saolei_website` Redis 数据库（包含会话），然后根据导入的公开录像重建竞速榜（扫雷网普通/NF、强无猜普通/NF、PB 普通/NF、PB 衍生三大榜、top 十八项及锚点）、效率榜（标准/弱可猜 Thrp、NF IOE、TPE、Path）、pluck 纪录缓存和录像状态队列。PB 衍生榜由 `rebuild_pb_ranks` 末尾统一重建，不单独扫描录像表。在 `back_end/saolei` 目录使用 `python -m dangerzone.init_local_test` 启动。只允许本地测试配置，并拒绝存在 `.production` 标记的环境；不注册 `import_public_data` 管理命令。详情及数据缺失限制见[本地公开数据快照](./management-commands.md#本地公开数据快照)。

### 标识管理

数据库标识页对普通用户仅查询 `safe=True` 的标识；管理员可查询全部标识并取得 `safe` 字段。管理员通过 `POST /api/identifier/safe` 设置安全状态，通过 `POST /api/identifier/bind` 设置归属用户，`id=0` 表示解绑并保留标识记录。已绑定的标识必须先解绑，才能设为不安全。

绑定和解绑复用 `identifier.services`，同步更新用户标识列表、相关录像审核状态、最新录像队列和排行榜。原管理员添加、删除/解绑、过审接口已由上述两个 Ninja API 替代；普通用户管理本人标识的入口保持不变。

### 新竞速榜 `speedranking`

扫雷网规则使用 `speedranking:{ranking_name}:records` hash 保存个人纪录，使用 `speedranking:{ranking_name}:{stat}` zset 保存以玩家 id 为 member 的排序索引，由 `speedranking.saolei.cache.SpeedRankingCache` 管理。PB 是一般约定的例外：每个 `(普通/NF, level, bv)` 一个 zset，每个用户一个包含用时、录像 id 和 rank 的 hash，由 `speedranking.pb.cache.PBRankingCache` 管理。

共享缓存层提供连接及 pipeline，扫雷网、PB 和 top 的业务分别位于对应子目录。一次更新或每个批处理段共同读取用户纪录，独立判断后共同写入；PB 查询旧 score、刷新变化小榜的 rank，以及 top 更新锚点是依赖前序结果的后续批量阶段。必须补位的单项按各榜规则查询。

top 由 `speedranking.top.cache.TopRankingCache` 管理，包含用户前五明细、十八个均值索引、二十四个 top1 索引、九个软实力/LSF 索引及锚点。top1 与 top5 共用明细 hash，不新增成绩存储；全量 top 重建会一并生成 top1，已有完整明细时也可仅执行 [top1 重建命令](./management-commands.md#rebuild-top1-ranks)。缓存结构、后台发布与单机准入、前端启动快照约定统一见 `back_end/saolei/speedranking/README.md`。

排序编码、精度与数值范围、纪录更新及缓存升级约定统一维护在仓库的 `back_end/saolei/speedranking/README.md`，此处不再重复。重建命令用法见[管理命令](./management-commands.md#rebuild-speed-ranks)。

PB 只读接口不自动回源，初始化和修复用法见 [PB 重建命令](./management-commands.md#rebuild-pb-ranks)。前端 PB 排行页面已实现，分页上传时间直接由 zset score 解码，不增加查询或 hash 字段。

PB 另使用 `speedranking:pb:counts` hash 汇总各小榜人数，可通过 `GET /api/speedranking/pb/counts` 一次读取，随 rank 刷新同步更新；前端用于筛选网格的人数显示。已有缓存通过 PB 重建命令补齐。具体 field 及空榜约定见 app README。

中高级 BV 频率表使用完整精确分布，后端保留整数、前端保留对应 Number 副本。更新频率表会改变收集概率、战力与典型时的缓存；暂停相关读写并重启加载新常量的进程后，执行 `python manage.py rebuild_pb_derived_ranks` 整榜重建，再恢复服务。PB 原榜本身正确时无需运行 `rebuild_pb_ranks`，也不能只等待有新 PB 的用户逐个刷新。

PB 衍生榜由 `speedranking.pb_derived.cache.PBDerivedCache` 管理：三个 `speedranking:pb_derived:{collection|skill|typical_time}:records` hash 保存用户全部衍生成绩，132 个 `speedranking:pb_derived:{ranking}:{field}` zset 各自保存一个用户排序索引；前后端分段配置分别硬编码，不设置 version，Redis 也没有版本 key。它与 PB 原榜共用同一次 `sync_video` / `_update_videos` 的共享读写 pipeline（单条与批量路径同样适用）：三次 HMGET 中 `skill` hash 的分段战力是计算分段典型时及其差量的必要输入，缺失时该次变更回退全量重算；日常变更以旧成绩为基准，直接加减变化 PB 桶的贡献——收集三列与分段/级别战力按 `ΔW = p_l[v] * ΔBvs` 线性累加，分段典型时由分段战力反推 `W_I` 重算后把变化量累加到合计——只写入发生变化的成绩 hash 与 zset，不额外维护中间量、不重算全部 132 项；反复加减的 double 累计误差按约定忽略，但分段贡献归零是例外：必须精确置零并把分段典型时直接复位为 `999.999` 秒、用对应差量累加合计，否则 `H_I / 浮点残差` 会被放大到天文数字并污染后续合计。录像 id 或上传时间变化但 BV、用时不变时不刷新索引；成绩 hash 缺失或类别不一致时该次变更回退全量重算，但没有 PB 变更的用户不会自愈。刷新 PB rank、新闻快照与 top 锚点不递归触发衍生重算。只读 API 不扫描数据库、不自动重建；分段或频率表变更后成绩按旧口径计算，必须执行 `rebuild_pb_derived_ranks` 整榜重建，缓存未命中只由管理员单项修复或整榜重建补齐。数学口径与键名见 `back_end/saolei/speedranking/pb_derived/README.md`。

管理员页面的“排行纪录重建” tab 可按大榜、小榜和用户 ID 修复单项缓存，对应接口为 `POST /api/speedranking/admin/rebuild_record`；具体更新范围和并发约定见上述 README。

### 效率榜 `effranking`

标准 Thrp 使用一个个人纪录 hash 和五个排序 zset，弱可猜 Thrp 独立使用一个 hash 和四个 zset，NF IOE 独立使用一个 hash 和四个 zset，TPE/TPE2/TPE3 共用一个 hash 和九个 zset，Path 独立使用一个 hash 和十二个 zset，见下方数据结构表。编码、选优和事务边界统一见 `back_end/saolei/effranking/README.md`；首次部署及缓存丢失后执行指定大榜的 [rebuild_eff_ranks](./management-commands.md#rebuild-eff-ranks)，查询不自动回源。

```dot
digraph cache {
    graph [
        layout=neato,
        model=subset,
        overlap=prism,
        splines=true,
        outputorder=edgesfirst,
        bgcolor="transparent",
        start=7
    ];

    node [
        shape=box,
        style="rounded,filled",
        fillcolor="${#f8fafc|#1f2937}",
        color="${#94a3b8|#64748b}",
        fontcolor="${#0f172a|#e5e7eb}",
        fontsize=12
    ];

    edge [
        color="${#64748b|#94a3b8}",
        fontcolor="${#475569|#cbd5e1}",
        fontsize=9,
        arrowsize=0.7
    ];

    // Degree 较大的节点增大最小尺寸，减少 neato 布局中高密度连边贴边重叠。

    subgraph api_nodes {
        get_account_links [label="/api/accountlink/{user_id}"];
        create_account_link [label="/api/accountlink/create/"];
        delete_link [label="/api/accountlink/delete/"];
        update_link [label="/api/accountlink/update/"];
        view_saolei_get_import_list [label="/accountlink/saolei/videolist/get/"];
        view_saolei_get_import_summary [label="/accountlink/saolei/videoimport/stat/"];
        task_summary [label="/api/common/tasks/summary (staff)"];
        monitor_summary [label="/api/monitor/summary (Nginx)"];
        video_upload [label="/api/common/uploadvideo"];
        pluck_rank [label="/api/customranking/pluck"];
        minigame_score [label="POST /api/minigame/{ranking_key}/score"];
        minigame_rank [label="/api/minigame/{game}/rank\n/api/minigame/{game}/player/{id}"];
        player_pluck_records [label="/api/customranking/pluck/player"]
        add_identifier [label="/identifier/add/"];
        del_identifier [label="/identifier/del/"];
        get_tournament_list [label="/api/tournament/get_list"];
        get_tournament [label="/api/tournament/get"];
        set_tournament [label="/api/tournament/set"];
        get_participant_list [label="/api/tournament/participants"];
        reset_participant [label="POST /api/tournament/participant/{id}/reset"];
        disqualify_participant [label="POST /api/tournament/participant/{id}/disqualify"];
        get_disqualification_task [label="GET /api/tournament/disqualification-task/{id}"];
        get_participant_videos [label="/api/tournament/get_videos/participant"];
        reveal_video [label="POST /api/tournament/video/{video_id}/reveal"];
        get_tournament_news [label="/api/tournament/get_news"];
        get_gsc_results [label="/api/tournament/gsc/results"];
        create_gsc_participant [label="/api/tournament/gsc/participant"];
        register_gsc_participant_identifier [label="/api/tournament/gsc/participant/identifier"];
        get_weekly_results [label="/api/tournament/weekly/results"];
        create_weekly_participant [label="/api/tournament/weekly/participant"];
        get_weekly_eff_results [label="/api/tournament/weekly-eff/results"];
        create_weekly_eff_participant [label="/api/tournament/weekly-eff/participant"];
        get_general_results [label="GET /api/tournament/general/results"];
        get_general_task [label="GET /api/tournament/general/task"];
        get_tournament_videos [label="GET /api/tournament/get_videos/tournament\ncursor + total"];
        create_general [label="POST /api/tournament/general/new"];
        configure_general [label="POST /api/tournament/general/set"];
        configure_general_columns [label="POST /api/tournament/general/columns"];
        create_general_participant [label="POST /api/tournament/general/participant\n/participant/supplement"];
        register_general_identifier [label="POST /api/tournament/general/participant/identifier"];
        save_general_result [label="POST /api/tournament/general/results"];
        delete_general_participant [label="DELETE /api/tournament/general/participant/{id}"];
        award_general [label="POST /api/tournament/general/award"];
        get_user_info [label="/api/userprofile/info/{user_id}"];
        get_user_info_bulk [label="/api/userprofile/infobulk"];
        get_user_info_updated [label="/api/userprofile/infoupdated"];
        get_user_identifier [label="/api/userprofile/identifier"];
        get_user_avatar [label="/api/userprofile/avatar/{user_id}"];
        get_user_videos [label="/api/userprofile/videolist"];
        update_user_profile [label="/api/userprofile/update_profile"];
        update_user_avatar [label="/api/userprofile/update_avatar"];
        user_login [label="/userprofile/login/"];
        user_retrieve [label="/userprofile/retrieve/"];
        user_register [label="/userprofile/register/"];
        check_collision [label="/userprofile/checkcollision/"];
        refresh_captcha [label="/userprofile/refresh_captcha/"];
        get_email_captcha [label="/userprofile/get_email_captcha/"];
        get_review_queue [label="/api/video/review_queue"];
        get_video_info_bulk [label="/api/video/infobulk"];
        get_video_detail_bulk [label="/api/video/detailbulk"];
        get_static_video_detail_batch [label="/api/video/staticdetailbatch"];
        get_video_abstract_bulk [label="/api/video/abstractbulk"];
        video_preview [label="/api/video/preview"];
        video_download [label="/api/video/download/{video_id}"];
        video_query [label="/api/video/query"];
        video_query_by_id [label="/api/video/query_by_id"];
        latest_video_updates [label="/api/video/updates/latest\n/api/video/updates"];
    }

    subgraph db_nodes {
        node [shape=cylinder, fillcolor="${#e0f2fe|#0f172a}"];
        captcha_db [label="CaptchaStore"];
        task_db [label="DBTaskResult", width=2.0, height=0.8];
        accountlinkqueue_db [label="AccountLinkQueue\nplatform accounts"];
        accountlinkplatform_db [label="AccountSaolei\nAccountMinesweeperGames\nAccountBilibili\nAccountWorldOfMinesweeper\nAccountQQ", width=3.0, height=1.4];
        videosaolei_db [label="VideoSaolei"];
        minigame_db [label="MiniGameBestScore"];
        identifier_db [label="Identifier"];
        userms_db [label="UserMS", width=3, height=3, fontsize=30];
        tournament_db [label="Tournament\nGSC / MiniGSC\nWeekly / WeeklyEff\nGeneralTournament", width=3, height=1.8];
        participant_db [label="TournamentParticipant\nGSCParticipant / MiniGSCParticipant\nWeeklyParticipant / WeeklyEffParticipant\nGeneralParticipant", width=3.5, height=1.8];
        tournament_user_db [label="TournamentUser", width=2.2, height=0.8];
        userprofile_db [label="UserProfile", width=4, height=4, fontsize=40];
        email_otp_db [label="EmailVerifyRecord"]
        video_db [label="VideoModel\nExpandVideoModel", width=4, height=4, fontsize=30];
    }

    subgraph cache_nodes {
        node [shape=box, fillcolor="${#dcfce7|#14532d}"];
        pluck_rank_cache [label="customranking:pluck:{level}:rank\nzset"];
        pluck_detail_cache [label="customranking:pluck:{level}:detail\nhash"];
        minigame_cache [label="minigame:{rank|detail|ready}:v1:{ranking_key}\nzset / hash / string"];
        video_updates_cache [label="video:recent-updates\nzset + metadata Hash"];
        tournament_cache [label="tournament:normal\nhash\nsubclass + data", width=2.6, height=1.0];
        participant_cache [label="tournament:normal:participants\nhash", width=3.2, height=0.9];
        tournament_user_rank_cache [label="tournament:user:{field}\nzset\nmember = user_id", width=3.4, height=1.0];
        tournament_user_score_time_cache [label="tournament:user:score_current:last_updated\nstring\n年度锚点：1 月 1 日 UTC", width=4.2, height=1.0];
    }

    minigame_score -> minigame_db [label="保存最佳成绩及回放 JSON"];
    minigame_db -> minigame_cache [label="on_commit 更新 / 删除；重建"];
    minigame_cache -> minigame_rank [label="分组批量读"];
    minigame_db -> minigame_rank [label="Redis 故障降级"];

    subgraph file_nodes {
        node [shape=folder, fillcolor="${#e0f2fe|#0f172a}"];
        video_files [label="video files"];
        avatar_files [label="avatar files"];
        monitor_snapshot [label="runtime/monitor.json"];
    }

    monitor_sampler [label="APScheduler refresh_monitor_snapshot\nstartup + every 5 minutes"];

    subgraph signal_nodes {
        node [
            shape=box,
            fillcolor="${#fef3c7|#713f12}",
            color="${#f59e0b|#d97706}"
        ];
        capture_video_update [label="capture_video_update"];
        publish_video_updates_on_save [label="publish_video_updates_on_save"];
        delete_video_expansion [label="delete_video_expansion"];
        update_video_count_on_video_save [label="update_video_count_on_video_save"];
        update_video_count_on_video_delete [label="update_video_count_on_video_delete"];
        refresh_custom_pluck_rank_on_video_save [label="refresh_custom_pluck_rank_on_video_save"];
        refresh_custom_pluck_rank_on_video_delete [label="refresh_custom_pluck_rank_on_video_delete"];
        checkin_video_before_create [label="checkin_video_before_create"];
        add_created_video_to_checked_tournaments [label="add_created_video_to_checked_tournaments"];
        update_cache_on_tournament_delete [label="update_cache_on_tournament_delete"];
        update_cache_on_tournament_save [label="update_cache_on_tournament_save"];
        update_cache_on_participant_save [label="update_cache_on_participant_save"];
        update_best_score_on_gsc_participant_save [label="update_best_score_on_gsc_participant_save", width=3.4, height=0.8];
        update_best_score_on_weekly_participant_save [label="update_best_score_on_weekly_participant_save", width=3.7, height=0.8];
        update_best_score_on_gsc_participant_delete [label="update_best_score_on_gsc_participant_delete", width=3.5, height=0.8];
        update_best_score_on_weekly_participant_delete [label="update_best_score_on_weekly_participant_delete", width=3.8, height=0.8];
        select_weekly_tournament_before_participant_delete [label="select_weekly_tournament_before_participant_delete", width=4.2, height=0.8];
        update_best_score_on_weekly_eff_participant_save [label="update_best_score_on_weekly_eff_participant_save", width=3.9, height=0.8];
        update_best_score_on_weekly_eff_participant_delete [label="update_best_score_on_weekly_eff_participant_delete", width=4.0, height=0.8];
        remove_participant_cache_on_delete [label="remove_participant_cache_on_delete"];
        revoke_rank_score_on_participant_delete [label="revoke_rank_score_on_participant_delete", width=3.4, height=0.8];
        ensure_tournament_user_on_participant_create [label="ensure_tournament_user_on_participant_create"];
        capture_general_revoked_points [label="capture_general_revoked_points"];
        preserve_general_participant_identity [label="preserve_general_participant_identity"];
    }

    subgraph task_nodes {
        node [
            shape=box,
            fillcolor="${#ede9fe|#4c1d95}",
            color="${#8b5cf6|#a78bfa}"
        ];
        task_gsc_finish [label="task_gsc_finish"];
        task_gsc_refresh_best [label="task_gsc_refresh_best"];
        task_award_tournament [label="task_award_tournament"];
        task_weekly_finish [label="task_weekly_finish"];
        task_weekly_refresh_best [label="task_weekly_refresh_best"];
        task_weekly_eff_finish [label="task_weekly_eff_finish\nend_time + 1 hour"];
        task_weekly_eff_refresh_best [label="task_weekly_eff_refresh_best"];
        task_disqualify_participant [label="task_disqualify_participant"];
        task_general_award [label="task_general_award\nfinish_general"];
        task_general_reweight [label="task_general_reweight\nreweight_general"];
        refresh_tournament_score_reference [label="APScheduler\nrefresh_tournament_score_reference"];
        rebuild_tournament_current_score_cache [label="manage.py\nrebuild_tournament_current_score_cache"];
    }

    // accountlink API
    accountlinkqueue_db -> get_account_links;
    accountlinkplatform_db -> get_account_links;
    create_account_link -> accountlinkqueue_db;
    accountlinkqueue_db -> delete_link;
    delete_link -> accountlinkqueue_db;
    delete_link -> accountlinkplatform_db;
    accountlinkplatform_db -> update_link;
    update_link -> accountlinkplatform_db;
    userprofile_db -> view_saolei_get_import_list;
    accountlinkplatform_db -> view_saolei_get_import_list;
    videosaolei_db -> view_saolei_get_import_list;
    task_db -> view_saolei_get_import_list;
    accountlinkplatform_db -> view_saolei_get_import_summary;
    videosaolei_db -> view_saolei_get_import_summary;
    task_db -> view_saolei_get_import_summary;

    // monitor API
    task_db -> task_summary;
    task_db -> monitor_sampler;
    video_db -> monitor_sampler;
    userprofile_db -> monitor_sampler [label="PB user IDs"];
    video_updates_cache -> monitor_sampler [label="MEMORY USAGE"];
    monitor_sampler -> monitor_snapshot -> monitor_summary;

    // common API
    video_upload -> video_db [label="create after is_completed check"];
    video_upload -> video_files [label="write after is_completed check"];

    // customranking API
    pluck_rank_cache -> pluck_rank
    pluck_detail_cache -> pluck_rank
    pluck_rank_cache -> player_pluck_records
    pluck_detail_cache -> player_pluck_records

    //identifier API
    userms_db -> add_identifier;
    video_db -> add_identifier;
    add_identifier -> identifier_db;
    add_identifier -> userms_db;
    add_identifier -> pluck_rank_cache [label="on_commit"];
    add_identifier -> pluck_detail_cache [label="on_commit"];
    userms_db -> del_identifier;
    video_db -> del_identifier;
    del_identifier -> identifier_db;
    del_identifier -> userms_db;
    del_identifier -> pluck_rank_cache [label="on_commit"];
    del_identifier -> pluck_detail_cache [label="on_commit"];


    // tournament API
    tournament_db -> get_tournament_list;
    tournament_cache -> get_tournament_list;
    tournament_db -> get_tournament;
    userprofile_db -> set_tournament;
    tournament_db -> set_tournament;
    set_tournament -> tournament_db;
    tournament_db -> get_participant_list;
    participant_db -> get_participant_list;
    identifier_db -> get_participant_list;
    video_db -> get_participant_list [label="EXISTS has_videos"];
    participant_db -> reset_participant [label="read personal end_time"];
    tournament_db -> reset_participant [label="host/state read (join)"];
    video_db -> reset_participant [label="any video EXISTS"];
    reset_participant -> participant_db [label="delete expired registration"];
    participant_db -> disqualify_participant [label="read"];
    tournament_db -> disqualify_participant [label="host/AWARDED read"];
    disqualify_participant -> task_db [label="enqueue"];
    disqualify_participant -> task_disqualify_participant [label="enqueue"];
    task_db -> get_disqualification_task [label="read scoped task"];
    tournament_db -> get_disqualification_task [label="host read"];
    participant_db -> task_disqualify_participant [label="read/delete"];
    tournament_db -> task_disqualify_participant [label="FK state read"];
    task_disqualify_participant -> participant_db [label="delete; triggers best/refund signals"];
    userprofile_db -> get_participant_videos;
    tournament_db -> get_participant_videos;
    participant_db -> get_participant_videos;
    video_db -> get_participant_videos;
    video_db -> reveal_video [label="read / lock / owner check"];
    reveal_video -> video_db [label="save ongoing_tournament=False"];
    tournament_cache -> get_tournament_news;

    // tournament gsc API
    tournament_db -> get_gsc_results;
    participant_db -> get_gsc_results;
    identifier_db -> get_gsc_results [label="select_related"];
    video_db -> get_gsc_results [label="EXISTS has_videos"];
    tournament_db -> create_gsc_participant;
    userprofile_db -> create_gsc_participant;
    create_gsc_participant -> participant_db;
    userprofile_db -> register_gsc_participant_identifier;
    tournament_db -> register_gsc_participant_identifier;
    participant_db -> register_gsc_participant_identifier;
    identifier_db -> register_gsc_participant_identifier;
    register_gsc_participant_identifier -> identifier_db;
    register_gsc_participant_identifier -> participant_db;
    register_gsc_participant_identifier -> userms_db;
    register_gsc_participant_identifier -> video_db;

    // tournament weekly API
    tournament_db -> get_weekly_results;
    participant_db -> get_weekly_results;
    tournament_db -> create_weekly_participant;
    userprofile_db -> create_weekly_participant;
    create_weekly_participant -> participant_db;
    tournament_db -> get_weekly_eff_results;
    participant_db -> get_weekly_eff_results;
    tournament_db -> create_weekly_eff_participant;
    userprofile_db -> create_weekly_eff_participant;
    create_weekly_eff_participant -> participant_db;

    // userprofile API
    userprofile_db -> get_user_info;
    userprofile_db -> get_user_info_bulk;
    userprofile_db -> get_user_info_updated;
    userprofile_db -> get_user_identifier;
    userms_db -> get_user_identifier;
    userprofile_db -> get_user_avatar;
    avatar_files -> get_user_avatar;
    userprofile_db -> get_user_videos;
    video_db -> get_user_videos;
    userprofile_db -> update_user_profile;
    userms_db -> update_user_profile;
    update_user_profile -> userprofile_db;
    userprofile_db -> update_user_avatar;
    userms_db -> update_user_avatar;
    update_user_avatar -> userprofile_db;
    update_user_avatar -> avatar_files;
    captcha_db -> user_login;
    userprofile_db -> user_login;
    userms_db -> user_login;
    video_db -> user_login;
    email_otp_db -> user_retrieve;
    userms_db -> user_retrieve;
    video_db -> user_retrieve;
    userprofile_db -> user_retrieve;
    user_retrieve -> userprofile_db;
    user_retrieve -> email_otp_db;
    email_otp_db -> user_register;
    userms_db -> user_register;
    video_db -> user_register;
    userprofile_db -> user_register;
    user_register -> userprofile_db;
    user_register -> email_otp_db;
    userprofile_db -> check_collision;
    refresh_captcha -> captcha_db;
    captcha_db -> refresh_captcha;
    captcha_db -> get_email_captcha;
    get_email_captcha -> captcha_db;

    // General result writes preserve replay associations and use the shared model signals.
    tournament_db -> get_general_results [label="host/window permission read"];
    participant_db -> get_general_results [label="whole result list"];
    tournament_db -> get_general_task [label="host + task_id"];
    task_db -> get_general_task [label="FK query"];
    tournament_db -> get_tournament_videos [label="state / General live_update"];
    video_db -> get_tournament_videos [label="select_related(video); cursor page + count"];
    userprofile_db -> create_general [label="host SELECT FOR UPDATE"];
    tournament_db -> create_general [label="pending quota check"];
    create_general -> tournament_db [label="create PENDING; empty row_type"];
    tournament_db -> configure_general [label="SELECT FOR UPDATE"];
    task_db -> configure_general [label="task status FK query"];
    configure_general -> tournament_db [label="save metadata; preserve row_type"];
    tournament_db -> configure_general_columns [label="SELECT FOR UPDATE; state check"];
    task_db -> configure_general_columns [label="task status FK query"];
    configure_general_columns -> tournament_db [label="save row_type only; preserve metadata / row_data"];
    tournament_db -> create_general_participant [label="SELECT FOR UPDATE"];
    participant_db -> create_general_participant [label="identity lookup"];
    create_general_participant -> participant_db [label="get_or_create; shared post_save"];
    tournament_db -> register_general_identifier [label="window + task conflict"];
    participant_db -> register_general_identifier [label="read / save Arbiter FK"];
    identifier_db -> register_general_identifier [label="verify + lock identifier"];
    userprofile_db -> register_general_identifier [label="participant.user FK"];
    userms_db -> register_general_identifier [label="create if missing"];
    register_general_identifier -> identifier_db [label="bind_identifier"];
    register_general_identifier -> participant_db [label="save arbiter_identifier"];
    tournament_db -> save_general_result [label="host/state/task check; lock"];
    participant_db -> save_general_result [label="existing identity only"];
    save_general_result -> participant_db [label="replace rank / raw score / row_data"];
    tournament_db -> delete_general_participant [label="host/NORMAL; lock after drain"];
    participant_db -> delete_general_participant [label="read; recheck videos"];
    video_db -> delete_general_participant [label="exists by user + tournament"];
    delete_general_participant -> participant_db [label="delete if empty"];
    tournament_db -> award_general [label="host/end/task check; lock"];
    participant_db -> award_general [label="validate saved results"];
    award_general -> task_db [label="enqueue current award task"];
    award_general -> tournament_db [label="save task reference"];
    tournament_db -> task_general_award [label="lock; current task / state"];
    participant_db -> task_general_award [label="raw scores; external shares included"];
    tournament_user_db -> task_general_award [label="ensure users; SELECT FOR UPDATE"];
    task_general_award -> tournament_user_db [label="apply_general_points: full credit"];
    task_general_award -> tournament_db [label="AWARDED in same transaction"];
    task_general_award -> tournament_user_rank_cache [label="after commit: refresh_general_point_cache"];
    task_general_award -> video_db [label="reveal_videos_for_tournament"];
    tournament_db -> task_general_reweight [label="SELECT FOR UPDATE; old weight"];
    participant_db -> task_general_reweight [label="frozen raw scores"];
    tournament_user_db -> task_general_reweight [label="SELECT FOR UPDATE"];
    task_general_reweight -> tournament_db [label="new weight"];
    task_general_reweight -> tournament_user_db [label="apply_general_points: target difference"];
    task_general_reweight -> tournament_user_rank_cache [label="after commit: refresh_general_point_cache"];
    participant_db -> ensure_tournament_user_on_participant_create [label="post_save"];
    ensure_tournament_user_on_participant_create -> tournament_user_db [label="created site user: get_or_create"];
    participant_db -> capture_general_revoked_points [label="pre_delete"];
    tournament_db -> capture_general_revoked_points [label="FK state / weight"];
    participant_db -> capture_general_revoked_points [label="SUM raw scores before collector deletes"];
    capture_general_revoked_points -> revoke_rank_score_on_participant_delete [label="actual credited points in memory"];
    userprofile_db -> preserve_general_participant_identity [label="pre_delete"];
    participant_db -> preserve_general_participant_identity [label="General identities; all-participant name collision query"];
    tournament_db -> preserve_general_participant_identity [label="lock; hosted tournament IDs"];
    preserve_general_participant_identity -> participant_db [label="stable deleted display_name"];
    preserve_general_participant_identity -> participant_cache [label="on_commit: remove_user"];
    preserve_general_participant_identity -> tournament_user_rank_cache [label="on_commit: remove_user"];
    preserve_general_participant_identity -> tournament_cache [label="on_commit: refresh hosted tournaments"];

    // tournament finish tasks
    task_db -> task_gsc_finish [label="status/read"];
    tournament_db -> task_gsc_finish [label="read/write"];
    participant_db -> task_gsc_finish [label="read/write/delete"];
    video_db -> task_gsc_finish [label="score: OFFICIAL only; reveal: read/write"];
    tournament_user_db -> task_gsc_finish [label="ensure_tournament_users: read"];
    task_gsc_finish -> participant_db [label="score/rank"];
    task_gsc_finish -> tournament_db [label="state write"];
    task_gsc_finish -> tournament_user_db [label="ensure_tournament_users: create missing"];
    task_gsc_finish -> video_updates_cache [label="publish updates"];
    task_gsc_finish -> freeze_cache [label="publish updates"];
    task_gsc_finish -> review_cache [label="publish updates"];
    task_gsc_finish -> pluck_rank_cache [label="restore pluck"];
    task_gsc_finish -> pluck_detail_cache [label="restore pluck"];
    task_gsc_finish -> task_award_tournament [label="enqueue"];
    task_gsc_finish -> task_gsc_refresh_best [label="enqueue"];

    task_db -> task_award_tournament [label="status/read"];
    tournament_db -> task_award_tournament [label="read"];
    participant_db -> task_award_tournament [label="read/write rank_score"];
    tournament_user_db -> task_award_tournament [label="read/write score"];
    task_award_tournament -> tournament_user_db [label="ensure_tournament_users / award_tournament_rank_scores"];
    task_award_tournament -> tournament_user_rank_cache [label="write score zsets"];
    tournament_user_score_time_cache -> task_award_tournament [label="read reference time"];
    tournament_user_rank_cache -> task_award_tournament [label="EXISTS only if reference missing"];
    task_award_tournament -> tournament_user_score_time_cache [label="init only when empty"];
    tournament_user_score_time_cache -> refresh_tournament_score_reference [label="read old anchor"];
    tournament_user_rank_cache -> refresh_tournament_score_reference [label="ZUNIONSTORE score_current"];
    refresh_tournament_score_reference -> tournament_user_rank_cache [label="annual rescale"];
    refresh_tournament_score_reference -> tournament_user_score_time_cache [label="set annual anchor"];
    tournament_user_db -> rebuild_tournament_current_score_cache [label="read score_current / last_updated"];
    rebuild_tournament_current_score_cache -> tournament_user_rank_cache [label="atomic rebuild score_current only"];
    rebuild_tournament_current_score_cache -> tournament_user_score_time_cache [label="set annual anchor"];

    task_db -> task_gsc_refresh_best [label="status/read"];
    tournament_db -> task_gsc_refresh_best [label="read"];
    participant_db -> task_gsc_refresh_best [label="read"];
    tournament_user_db -> task_gsc_refresh_best [label="read/write best"];
    task_gsc_refresh_best -> tournament_user_db [label="ensure_tournament_users / refresh_gsc_best_scores"];
    task_gsc_refresh_best -> tournament_user_rank_cache [label="write best zset"];

    task_db -> task_weekly_finish [label="status/read"];
    tournament_db -> task_weekly_finish [label="read/write"];
    participant_db -> task_weekly_finish [label="read/write/delete"];
    video_db -> task_weekly_finish [label="score: OFFICIAL only; reveal: read/write"];
    tournament_user_db -> task_weekly_finish [label="ensure_tournament_users: read"];
    task_weekly_finish -> participant_db [label="score/rank"];
    task_weekly_finish -> tournament_db [label="state write"];
    task_weekly_finish -> tournament_user_db [label="ensure_tournament_users: create missing"];
    task_weekly_finish -> video_updates_cache [label="publish updates"];
    task_weekly_finish -> freeze_cache [label="publish updates"];
    task_weekly_finish -> review_cache [label="publish updates"];
    task_weekly_finish -> pluck_rank_cache [label="restore pluck"];
    task_weekly_finish -> pluck_detail_cache [label="restore pluck"];
    task_weekly_finish -> task_award_tournament [label="enqueue"];
    task_weekly_finish -> task_weekly_refresh_best [label="enqueue"];

    task_db -> task_weekly_refresh_best [label="status/read"];
    tournament_db -> task_weekly_refresh_best [label="read"];
    participant_db -> task_weekly_refresh_best [label="read"];
    tournament_user_db -> task_weekly_refresh_best [label="read/write best"];
    task_weekly_refresh_best -> tournament_user_db [label="ensure_tournament_users / refresh_weekly_best_scores"];
    task_weekly_refresh_best -> tournament_user_rank_cache [label="write best zset"];

    tournament_db -> task_weekly_eff_finish [label="read/state write"];
    participant_db -> task_weekly_eff_finish [label="read/delete empty"];
    video_db -> task_weekly_eff_finish [label="OFFICIAL STD query time/IOE²; reveal"];
    tournament_user_db -> task_weekly_eff_finish [label="ensure users"];
    task_weekly_eff_finish -> participant_db [label="float scores/ranks"];
    task_weekly_eff_finish -> tournament_db [label="AWARDED"];
    task_weekly_eff_finish -> video_updates_cache [label="publish updates"];
    task_weekly_eff_finish -> task_award_tournament [label="enqueue"];
    task_weekly_eff_finish -> task_weekly_eff_refresh_best [label="enqueue"];
    participant_db -> task_weekly_eff_refresh_best [label="read"];
    tournament_db -> task_weekly_eff_refresh_best [label="FK year/week"];
    tournament_user_db -> task_weekly_eff_refresh_best [label="read"];
    task_weekly_eff_refresh_best -> tournament_user_db [label="write float best/year/week"];
    task_weekly_eff_refresh_best -> tournament_user_rank_cache [label="on_commit raw float ZADD/ZREM"];

    // videomanager API
    video_db -> get_review_queue;
    video_db -> get_video_info_bulk;
    video_db -> get_video_detail_bulk;
    video_db -> get_static_video_detail_batch;
    video_db -> get_video_abstract_bulk;
    video_db -> video_preview;
    userprofile_db -> video_preview;
    video_files -> video_preview;
    video_db -> video_download;
    userprofile_db -> video_download;
    video_files -> video_download;
    userprofile_db -> video_query;
    video_db -> video_query;
    userprofile_db -> video_query_by_id;
    video_db -> video_query_by_id;
    video_updates_cache -> latest_video_updates;

    // videomanager signals
    video_db -> capture_video_update [label="pre_save"];
    video_db -> capture_video_update [label="read"];
    video_db -> publish_video_updates_on_save [label="post_save"];
    video_db -> publish_video_updates_on_save [label="O2O read"];
    userprofile_db -> publish_video_updates_on_save [label="FK read"];
    publish_video_updates_on_save -> video_updates_cache [label="write/delete"];
    video_db -> delete_video_expansion [label="post_delete"];
    delete_video_expansion -> video_db [label="delete expansion in transaction"];

    // msuser signals
    video_db -> update_video_count_on_video_save [label="post_save"];
    tournament_db -> update_video_count_on_video_save [label="membership read on size/owner change"];
    userprofile_db -> update_video_count_on_video_save [label="FK read"];
    userms_db -> update_video_count_on_video_save [label="O2O read"];
    update_video_count_on_video_save -> userms_db [label="one UPDATE: statistics + limit"];

    video_db -> update_video_count_on_video_delete [label="pre_delete"];
    tournament_db -> update_video_count_on_video_delete [label="m2m exists"];
    userprofile_db -> update_video_count_on_video_delete [label="FK read"];
    userms_db -> update_video_count_on_video_delete [label="O2O read"];
    update_video_count_on_video_delete -> userms_db [label="write"];





    // customranking signals
    video_db -> refresh_custom_pluck_rank_on_video_save [label="post_save"];
    video_db -> refresh_custom_pluck_rank_on_video_save [label="on_commit read current / backfill"];
    pluck_rank_cache -> refresh_custom_pluck_rank_on_video_save [label="read current record"];
    pluck_detail_cache -> refresh_custom_pluck_rank_on_video_save [label="read current record"];
    refresh_custom_pluck_rank_on_video_save -> pluck_rank_cache [label="on_commit write/delete"];
    refresh_custom_pluck_rank_on_video_save -> pluck_detail_cache [label="on_commit write/delete"];
    video_db -> refresh_custom_pluck_rank_on_video_delete [label="post_delete / on_commit read remaining"];
    refresh_custom_pluck_rank_on_video_delete -> pluck_rank_cache [label="on_commit write/delete"];
    refresh_custom_pluck_rank_on_video_delete -> pluck_detail_cache [label="on_commit write/delete"];

    // tournament signals
    video_db -> checkin_video_before_create [label="pre_save"];
    video_db -> checkin_video_before_create [label="O2O read"];
    participant_cache -> checkin_video_before_create [label="read"];
    tournament_db -> checkin_video_before_create [label="query; AVF select_subclasses / allow_arbiter"];
    checkin_video_before_create -> video_db [label="write field"];

    video_db -> add_created_video_to_checked_tournaments [label="post_save"];
    add_created_video_to_checked_tournaments -> tournament_db [label="m2m write"];

    tournament_db -> update_cache_on_tournament_delete [label="post_delete"];
    update_cache_on_tournament_delete -> tournament_cache [label="delete"];
    participant_cache -> update_cache_on_tournament_delete [label="scan/read"];
    update_cache_on_tournament_delete -> participant_cache [label="write/delete"];

    tournament_db -> update_cache_on_tournament_save [label="post_save"];
    tournament_db -> update_cache_on_tournament_save [label="subclass read"];
    update_cache_on_tournament_save -> tournament_cache [label="write/delete"];
    participant_cache -> update_cache_on_tournament_save [label="scan/read"];
    update_cache_on_tournament_save -> participant_cache [label="write/delete"];

    participant_db -> update_cache_on_participant_save [label="post_save"];
    participant_cache -> update_cache_on_participant_save [label="read"];
    tournament_db -> update_cache_on_participant_save [label="FK/subclass allow_arbiter; m2m read"];
    identifier_db -> update_cache_on_participant_save [label="FK read"];
    video_db -> update_cache_on_participant_save [label="query read"];
    update_cache_on_participant_save -> participant_cache [label="write/delete"];
    update_cache_on_participant_save -> tournament_db [label="m2m write"];

    participant_db -> update_best_score_on_gsc_participant_save [label="post_save"];
    tournament_db -> update_best_score_on_gsc_participant_save [label="FK/subclass read"];
    tournament_user_db -> update_best_score_on_gsc_participant_save [label="read/create"];
    update_best_score_on_gsc_participant_save -> tournament_user_db [label="write best"];

    participant_db -> update_best_score_on_weekly_participant_save [label="post_save"];
    tournament_db -> update_best_score_on_weekly_participant_save [label="FK/subclass read"];
    tournament_user_db -> update_best_score_on_weekly_participant_save [label="read/create"];
    update_best_score_on_weekly_participant_save -> tournament_user_db [label="write best"];

    participant_db -> update_best_score_on_gsc_participant_delete [label="post_delete"];
    participant_db -> update_best_score_on_gsc_participant_delete [label="query best"];
    tournament_db -> update_best_score_on_gsc_participant_delete [label="FK/subclass read"];
    tournament_user_db -> update_best_score_on_gsc_participant_delete [label="read"];
    update_best_score_on_gsc_participant_delete -> tournament_user_db [label="write best"];

    participant_db -> update_best_score_on_weekly_participant_delete [label="post_delete"];
    participant_db -> update_best_score_on_weekly_participant_delete [label="query best"];
    participant_db -> select_weekly_tournament_before_participant_delete [label="pre_delete"];
    tournament_db -> select_weekly_tournament_before_participant_delete [label="FK/subclass read"];
    select_weekly_tournament_before_participant_delete -> update_best_score_on_weekly_participant_delete [label="instance.tournament / format"];
    select_weekly_tournament_before_participant_delete -> revoke_rank_score_on_participant_delete [label="instance.tournament / format"];
    tournament_user_db -> update_best_score_on_weekly_participant_delete [label="read/create"];
    update_best_score_on_weekly_participant_delete -> tournament_user_db [label="write best"];

    participant_db -> update_best_score_on_weekly_eff_participant_save [label="post_save"];
    tournament_db -> update_best_score_on_weekly_eff_participant_save [label="FK state; AWARDED: subclass year/week"];
    tournament_user_db -> update_best_score_on_weekly_eff_participant_save [label="AWARDED: read/create"];
    update_best_score_on_weekly_eff_participant_save -> tournament_user_db [label="write best/year/week"];
    update_best_score_on_weekly_eff_participant_save -> tournament_user_rank_cache [label="on_commit float best"];
    participant_db -> update_best_score_on_weekly_eff_participant_delete [label="post_delete"];
    participant_db -> update_best_score_on_weekly_eff_participant_delete [label="query remaining best"];
    tournament_db -> update_best_score_on_weekly_eff_participant_delete [label="FK/subclass read"];
    tournament_user_db -> update_best_score_on_weekly_eff_participant_delete [label="read/create"];
    update_best_score_on_weekly_eff_participant_delete -> tournament_user_db [label="create if missing; write/clear best and edition"];
    update_best_score_on_weekly_eff_participant_delete -> tournament_user_rank_cache [label="on_commit float best"];

    participant_db -> remove_participant_cache_on_delete [label="post_delete"];
    participant_cache -> remove_participant_cache_on_delete [label="read"];
    remove_participant_cache_on_delete -> participant_cache [label="write/delete"];

    participant_db -> revoke_rank_score_on_participant_delete [label="post_delete"];
    tournament_db -> revoke_rank_score_on_participant_delete [label="FK read end_time/subclass"];
    tournament_user_db -> revoke_rank_score_on_participant_delete [label="SELECT FOR UPDATE"];
    revoke_rank_score_on_participant_delete -> tournament_user_db [label="write decayed refund/totals"];
    tournament_user_score_time_cache -> revoke_rank_score_on_participant_delete [label="on_commit read anchor"];
    tournament_user_rank_cache -> revoke_rank_score_on_participant_delete [label="on_commit EXISTS if anchor missing"];
    revoke_rank_score_on_participant_delete -> tournament_user_rank_cache [label="on_commit write/remove score zsets"];
    revoke_rank_score_on_participant_delete -> tournament_user_score_time_cache [label="on_commit init only when empty"];
}
```

<a id="cache-data-structure"></a>

## 缓存数据结构

首页与爬虫统一使用最近变更缓存。删除录像只发布 ID，以空 JSON 覆盖旧动态快照，计入最近 1000 条；客户端先移除变化 ID 的旧条目和解析缓存，再重建仍能获取元信息及详情的录像，正常缺失直接跳过，不补齐名额。API 层统一过滤当前隐藏录像，已不存在的录像仅返回 ID。

报名 HSET 的 field 仍按用户划分；`update_participant`、`remove_participant` 及比赛结束清理用同一 `WATCH / MULTI / EXEC` 读改写路径。清理扫描只枚举用户，修改时重读当前列表，避免覆盖另一场新报名；同时监听 NORMAL 比赛 HSET，避免比赛已移出缓存后迟到的保存回调重新加入报名。删除回调携带旧 participant ID，不删除同场后来重新创建的报名。这里没有新增 Redis 锁 key。

已颁奖取消资格由仅主办方可调用的 API 排队，`task_disqualify_participant` 在同一个串行 worker 中执行删除及积分/best 信号；API 受理不等于任务成功。比赛中重置仅允许主办方或管理员操作个人窗口结束满五分钟且无任意本场录像的报名，在请求内完成，不与取消资格共用状态分支。

结算、积分、best 和取消资格任务共用单 worker 串行执行；人工重算和缓存重建应避开这些写任务。取消资格只删除对应报名并撤回本人积分，不重排其他选手；后续任务重新查询现存报名，重复取消不重复扣分。未来增加 worker 或允许人工维护并行时，须重新评估跨场积分与 best 一致性。

自动结算赛种的结束任务最早在原 `end_time + 1 小时` 执行，期间保留 NORMAL 和报名缓存；GSC 重启同样遵守该下限。这里只缓冲截止前已经进入保存流程的上传，不延长比赛/个人窗口，不改变积分衰减时间。报名重置使用个人截止后五分钟缓冲；取消立即清理缓存，并将公开任务延迟至取消时刻一小时后。

### General 自定义比赛

名称、描述及成绩列 label 在写入前合并 JSON 审查，更新时跳过未变文本；新建站外参赛者的姓名单独审查，重复补建不重审。拒绝或审查服务异常均在模型保存前退出，不触发缓存同步；row_data 的字符串和单元格 text 不审查。费用及超长分段规则见 `back_end/saolei/tournament/general/README.md`。

General 复用两个 NORMAL hash，不单独缓存 row_data 或名次/原始分。公开报名输出不含 rank、rank_score、row_data；五类自定义成绩通过独立 results 接口读取。General 的 live_update 只开放本场主办方提前取数，不解除录像隐藏。整场导出改为 VideoFullOut 游标分页，返回 total；前端每页间隔至少一秒，每次重新获取，失败丢弃本次部分数据。其他赛种仍只在 AWARDED 公开整场导出。

正常报名及赛后补建复用保存信号：站内创建 TournamentUser、同步用户报名缓存并在创建事务内回填既有录像；站外不进该缓存，不匹配全部无主录像。站内 display_name 在库中为 NULL，报名及成绩 API 仍输出空字符串，不改变缓存结构；父表普通 `(tournament, display_name)` 唯一约束保证同场站外名称唯一，并保留 `(tournament, user)` 约束。名称、描述、赛程、报名形式、个人时长、live_update、allow_arbiter 在审核通过后冻结；NORMAL 的配置修改仅允许列定义，提交后更新比赛缓存，但不读取或重写既有 row_data。后端不因删列或改 key 清理、迁移参赛者数据；类型变化不转换既有值，后续成绩保存及颁奖仍按当前列定义校验。成绩单行保存不回填录像、不发积分、不更新 best 或报名缓存。NORMAL 即使已结束也不设 TTL，不通过清缓存公开录像。

前端列与成绩共用一个草稿，通过弹窗编辑，身份与计算积分只读；导入 JSON 必须包含 tournament_id、row_type 和 results。删除列只清理前端当前草稿行中的对应单元格，改 key 也只迁移当前草稿数据，不执行后端全局清理或迁移。整体保存仅在列定义改变时先 POST columns，再串行逐行 POST results，各请求独立提交，失败暂停且不回滚已成功步骤。只有实际经普通 results 接口提交的行才完整替换 rank、rank_score、row_data，未提交或未包含在导入中的参赛者数据库记录保持不变。元数据仍独立保存，文字审查范围及缓存同步方式不变，无新增 API、缓存键或迁移。

allow_arbiter 作为比赛公共布尔属性出现在缓存和 TournamentOut 顶层，只有 General 存数据库字段（默认 False）；GSC/小金羊杯固定 True，竞速/效率固定 False。General 关闭时，注册 Arbiter 标识在绑定前返回 403。AVF 实时 checkin 对原本要查的比赛批量 select_subclasses，并按该属性排除禁用比赛，不为每场单独查库；非 AVF 保持原父表查询。报名回填有 Arbiter FK 时会定向子类检查该属性，必要时额外查询子表，禁用时不读取标识文本、不关联 AVF。禁止的是本场收集，普通录像上传不受影响。

live_update 同样通过公共属性进入缓存和 TournamentOut：只有 General 保存数据库字段，默认 False；小金羊杯固定 True，GSC、竞速打卡赛、效率打卡赛固定 False。详情及数据库列表先定向到子类，缓存构建也先定向，避免读取父类默认值。部署该字段迁移后需重建 NORMAL 比赛缓存，使已有小金羊杯缓存更新为 True；本次无 General 历史记录，不迁移旧父表中的开关值。

General 确认颁奖后，任务最早在确认时刻一小时后执行；READY/RUNNING 期间禁止主办方继续写入，读取不受影响。任务在同一数据库事务中按冻结原始分向上取整发放实际积分并进入 AWARDED，之后刷新积分 zset 和公开录像。AWARDED 后改权重任务重新读旧 weight，按新旧目标积分差额更新 TournamentUser 并保存新 weight；原始 rank_score 不变。两类任务共用现有单 worker。提交后失败不重复发分，重跑幂等收尾或按当前数据重建缓存。重启旧改权重任务仍代表重新提交旧目标，不按请求时间拒绝。

账号删除在 tournament 信号中保留 General 记录和原始成绩、生成本场不重名的注销名称，提交后清理旧 user_id 的报名及积分缓存，刷新失去主办方的比赛缓存。维护删除 AWARDED General 记录时，先用删除前的完整原始分总和计算实际撤分；正常 NORMAL 删除不撤回尚未发放的原始分。详见[信号触发关系](./signals.md)与[自定义比赛指南](../general-tournament.md)。

### 比赛上传准入与管理操作

比赛准入不使用额外文件锁或 Redis 暂停键。`checkin_with_token` / `checkin_with_arbiter` 只从报名缓存按标识和 upload_time 匹配窗口，再批量读取比赛；缓存未命中不回落数据库。当前时间超过个人 end_time 的历史导入仍可归档，但不会因为该场而设 ongoing_tournament；同时匹配其他未结束个人窗口时仍隐藏。上传响应仍只返回录像 ID 与 state，不增加前端校正请求。

重置及 General 删除在事务内锁定比赛行，复核权限、状态及实际录像关联，要求个人 end_time 已过满五分钟且没有任意本场录像，否则返回 403；提交后移除对应报名缓存。普通赛种还要求整场仍在进行，General 要求 NORMAL 且没有 READY/RUNNING 颁奖任务。报名、配置、成绩和状态写入保留数据库行锁，上传不会等待比赛准入锁。

取消比赛事务内写 CANCELLED，提交后的比赛信号移除比赛及报名缓存。通用取消、审核拒绝和周赛状态修改中的取消共用 `enqueue_cancelled_tournament_reveal`，将 `task_reveal_tournament` 安排在取消时刻一小时后，重新查询录像关联，覆盖此前已匹配、稍后才提交的录像；其他未颁奖比赛仍可阻止公开。General 手动颁奖同样等待一小时，期间冻结主办方写操作但不停止读取。

五分钟和一小时是业务缓冲，不是严格排空保证：异常超长事务及与重置同时发生的历史时间导入仍可能产生迟到关联，需人工核对；新历史导入直接公开避免漏收尾后永久隐藏。缓存故障由显式 `rebuild_tournament_cache` 修复，不增加自动数据库回落。

```dot
digraph tournament_admission {
    rankdir=LR;
    upload [label="新录像上传 / 导入"];
    participants [label="报名缓存", shape=cylinder];
    visibility [label="当前个人窗口未结束：隐藏\n历史时间导入：公开"];
    ordinary [label="未匹配时\n按普通录像保存", shape=cylinder];
    videos [label="录像及比赛关联提交", shape=cylinder];
    management [label="删除 / 重置报名"];
    recheck [label="事务内锁比赛行\n个人结束满五分钟且无录像"];
    sync [label="提交后移除报名缓存"];
    cancel [label="取消比赛"];
    cancelled [label="事务内写入 CANCELLED\n仅数据库行锁", shape=cylinder];
    normal_cache [label="移除比赛及报名缓存", shape=cylinder];
    delayed_reveal [label="公开任务\n取消时刻 + 1 小时"];
    reveal [label="按执行时录像关联公开\n仍受其他比赛约束"];
    upload -> participants [label="checkin_with_token / checkin_with_arbiter"];
    participants -> visibility [label="匹配 upload_time 与标识"];
    participants -> ordinary [label="未匹配"];
    visibility -> videos [label="checkin_matched_participants"];
    management -> recheck [label="validate_participant_removal"];
    recheck -> sync [label="post_delete -> on_commit"];
    cancel -> cancelled [label="select_for_update"];
    cancelled -> normal_cache [label="post_save -> on_commit"];
    cancelled -> delayed_reveal [label="enqueue_cancelled_tournament_reveal"];
    delayed_reveal -> reveal [label="task_reveal_tournament"];
    videos -> reveal [label="包括迟到的比赛关联"];
}
```

自定义 pluck 纪录仅存 Redis。录像保存、删除和批量状态更新在事务提交后比较当前缓存；只有失效录像保持的分类才从剩余合格 `VideoModel` 补位，回滚不发布。更新失败记录日志，不阻断其他提交回调；不加 WATCH、锁或自动重试，异常纪录由管理员修复。

比赛录像普通删除不立即重算，暂时保留已结算成绩、名次、积分和历史最好成绩，不刷新对应比赛积分与 best 排行。显式重算按赛种及成绩来源处理：打卡赛和 GSC 录像来源排除已删除录像，GSC 手工来源保留输入成绩，但两种来源均参与全场排名及积分更新。各新赛种须定义自己的删除、重算及 best 维护规则。站长 API 已返回受影响比赛 ID 并记录日志警告，隐藏中文页面已提供删除警告和确认；未来通知主办方的私信尚未实现，方案见仓库 `back_end/saolei/tournament/VIDEO_DELETION_PLAN.md`。

`POST /api/video/admin/delete` 仅允许 superuser，会话请求校验 CSRF；JSON 请求体为 `{"id": 123}`，每次删除一个录像。`videomanager.services.delete_video_by_id` 在数据库事务内调用实例 `delete()`，触发现有扩展清理、录像计数及排行更新信号，不直接删除 Redis 队列项。排行重建期间，HTTP 准入在任何删除发生前返回 503；服务自身的共享准入覆盖数据库提交及删除回调。同路径 GET 仅检查 superuser 并初始化 CSRF cookie/token，响应禁止缓存。

隐藏页面 `/#/superuser/delete-videos` 固定使用中文，不加入菜单或管理员标签页。页面在后端权限确认后接受 ID 列表，校验去重并逐个等待删除响应，显示删除、已不存在和受影响比赛。每次请求独立提交；错误、超时或手动停止会阻止后续请求，不自动重试，不恢复此前已成功项。单条请求仍会同步执行提交回调，不把 `on_commit` 当作后台任务。

| 所属 app | key | Redis 类型 | 数据结构 |
| --- | --- | --- | --- |
| `minigame` | `minigame:rank:v1:{ranking_key}` | zset | `member = player_id`，score 为原始整数毫秒。 |
| `minigame` | `minigame:detail:v1:{ranking_key}` | hash | `field = player_id`，value 为 `{score, achieved_at}` JSON。 |
| `minigame` | `minigame:ready:v1:{ranking_key}` | string | `1` 表示整榜已初始化；空榜也保留，无 TTL。 |
| `videomanager` | `video:recent-updates:metadata` | hash | field 为录像 ID；JSON 保存玩家 ID、上传时间、审核状态和公开标记。删除时仅发布 ID，以空 JSON 覆盖旧快照；快照缺失时仍返回变化 ID，不增加删除标记。通过 django-redis 原生连接的 `transaction()` 和事务 pipeline 与时间索引原子批量更新和清理，不使用 Lua；WATCH 两个 key，并发冲突时重读后提交。首页与爬虫共享，不再维护 `newest_queue`。 |
| `videomanager` | `video:recent-updates` | zset | member 为录像 ID，score 为不倒退的 Unix 毫秒发布时间。`GET /api/video/updates?since=...` 按修改时间升序返回全部保留变更，包含边界且不截断；`GET /api/video/updates/latest?since=...` 固定返回最近 1000 条变更，按修改时间降序返回，删除同样占位，并额外返回 `since_index`：前 `since_index` 条为 `updated_at >= since` 的新变更，其余为旧条目。`since` 为包含边界的毫秒时间戳，latest 可省略，默认 0。两个接口均返回 `{next_since, items}`，latest 另含 `since_index`，条目不带 `updated_at`；游标取本次读取的最大更新时间，未读取到记录时沿用 `since`。首页加载和手动刷新都请求带 `since` 的 latest，新段强制重建解析缓存，旧段从 IndexedDB 补全静态字段，仅持久化游标。每小时由 APScheduler 直接原子删除超过 24 小时且不属于最近 1000 条的索引和快照；不足 1000 条全部保留，不设置 key TTL。写入失败记日志、读取失败返回 503，不自动重试或回填历史；两份 key 计入 `latest_videos` 内存分类。 |
| `effranking` | `effranking:thrp:records` | hash | `field = player_id`；完整个人纪录 JSON。普通 `b/i/e` 为 `null` 或 `{value, video_id, upload_time}`；`e_nf` 为 `null` 或 `{value, video_ids}`，满分时含全部达成录像，否则只含最佳一局。sum 不重复存储。 |
| `effranking` | `effranking:thrp:{stat}` | zset | `stat = b/i/e/sum/e_nf`；`member = player_id`。原有四项编码六位小数成绩和分钟级达成时间；高级 NF 使用负 Thrp，满分后使用负达成局数。统一升序读取，不用于恢复成绩。 |
| `effranking` | `effranking:thrp_rkc:records` | hash | 弱可猜个人 `b/i/e`，各为 `null` 或 `{value, video_id, upload_time}`；sum 不重复存储，不含高级 NF 字段。 |
| `effranking` | `effranking:thrp_rkc:{stat}` | zset | `stat = b/i/e/sum`；`member = player_id`，复用普通 Thrp 的六位小数/分钟编码，升序读取；独立于标准榜。 |
| `effranking` | `effranking:nf_ioe:records` | hash | `field = player_id`；完整 `b/i/e` 纪录，每项为 `null` 或 `{value, video_id, timems}`；sum 从原始成绩计算，不重复存储。 |
| `effranking` | `effranking:nf_ioe:{stat}` | zset | `stat = b/i/e/sum`；`member = player_id`；score 取业务分值的负数，满分单项比较用时，满分总和只比较高级用时。 |
| `effranking` | `effranking:tpe:records` | hash | `field = player_id`；完整 `i/i2/i3/e/e2/e3` 纪录，各自为 `null` 或 `{value, video_id}`；value 为对应公式未舍入的秒数，三个合计不重复存储。 |
| `effranking` | `effranking:tpe:{stat}` | zset | `stat = i/i2/i3/e/e2/e3/sum/sum2/sum3`；`member = player_id`；score 直接用对应公式值，升序且不编码 tie-breaker。每个合计要求对应中高级均有纪录，零值有效。 |
| `effranking` | `effranking:path:records` | hash | `field = player_id`；九项 `{b/i/e}_{path/cpath/epath}`，各为 `null` 或 `{value, video_id}`；不重复存储合计。 |
| `effranking` | `effranking:path:{stat}` | zset | `stat = {b/i/e/sum}_{path/cpath/epath}`；`member = player_id`，score 为原始值，升序。各指标独立选优，0 有效，NULL 缺失；对应三级别齐备才入合计。 |
| `customranking` | `customranking:pluck:{level}:rank` | zset | `member = player_id`；`score = pluck`，当 `pluck == 0` 时使用 `timems - MAX_TIMEMS` 降低 0 碰撞风险。 |
| `customranking` | `customranking:pluck:{level}:detail` | hash | `field = player_id`；JSON 包含 `video_id`、`timems`、`upload_time`。展示用的模式和 3BV 通过录像缓存补全；排序 zset 保持原编码。 |
| `tournament` | `tournament:normal` | hash | `field = tournament_id`；`CachedTournament JSON` 保存 `id/state/subclass/host_id/start_time/end_time/live_update/allow_arbiter/weight/data`。allow_arbiter 必填，部署后需显式重建旧缓存。GSC/小金羊杯 data 为 `order/token`，竞速为 `year/week/tournament_format`，效率为 `year/week`；General 为多语言 `name/description`、`row_type`、`registration_mode`、`participant_duration`，不含共用 `_token`。 |
| `tournament` | `tournament:normal:participants` | hash | `field = user_id`；`value = list[CachedNormalParticipant] JSON`，每项包含 `id`、`token`、`arbiter_identifier`、`tournament`、`start_time`、`end_time`。 |
| `tournament` | `tournament:minigsc:publicize:{tournament_id}` | hash | `field = user_id`；`value = 1` 表示参赛者选择在主办方网站公开成绩，`0`/缺失表示不公开。只在比赛期间由本人写入，不入库；公开接口按届读取全体参赛者选择，比赛移出缓存或参赛者删除时清理。 |
| `tournament` | `tournament:user:score_current` | zset | `member = user_id`；`score = score_current × tournament_score_decay_factor(last_updated, 缓存时间基准)`；所有成员使用同一时间基准。数据库 `score_current = 0` 时不写入。 |
| `tournament` | `tournament:user:score_current:last_updated` | string | 带时区的 ISO datetime；当前积分 zset 的年度统一锚点，正常为当年 1 月 1 日 00:00 UTC。由年度 APScheduler 任务更新；普通积分发放不推进。调度任务延迟时继续统一使用旧锚点。 |
| `tournament` | `tournament:user:score_total` / `general_total` / `gsc_total` / `gsc_best` / `minigsc_total` / `minigsc_best` / `weekly_total` / `weekly_{classic,nf,qwc,qwc_nf}_{total,best}` / `weekly_eff_total` / `weekly_eff_best` | zset | `member = user_id`；score 为对应字段值，total 默认 0 不入榜。General 存实际已入账整数积分，不是原始 rank_score，不设 best。GSC/小金羊杯/竞速 best 默认整数哨兵、效率 best 默认 NULL 不入榜；效率 best 直接存原始浮点成绩，不编码年/周。 |
| `article` | `articles` | list | 文章目录项字符串，来自 `assets/article` 或静态目录下的文章文件。 |
| `news` | `news:queue:all:v2` | list | general 独立保存主新闻，不含分项附加数据，最多 100 条。 |
| `news` | `news:queue:pb:v2` | list | PB 主新闻及 8/12 项衍生附加数据，最多 100 条。 |
| `news` | `news:queue:lsf:v2` | list | LSF 主新闻及变化的 Top5 均值、Top1 单项附加数据，最多 100 条。 |
| `news` | `news:queue:eff:v2` | list | 效率主新闻及适用的 sum 附加数据，最多 100 条。 |

每条新闻保留 `id/category/occurred_at/player_id/payload`；`category` 表示来源 `pb/lsf/eff/strict_ng`，不是查询频道。general 与分项由 `news.utils` 独立判断门槛，不要求互为子集。同一事件共用 id、毫秒发布时间和主新闻信息，但各队列分别保存自己的完整 JSON，general 不存分项扩展字段。每次写入在同一事务 pipeline 中执行 `LPUSH`、`LTRIM 0 99`；按实际入队顺序读取，不设 TTL、去重或定时清理。API 通过一次 `LRANGE` 读取对应队列，默认 50、最多 100 条，不回源或拼接其他频道。

新闻门槛、候选及附加信息统一见 `back_end/saolei/news/README.md`。部署切换到空的 v2 队列，不迁移旧新闻；更新全部发布进程后，旧 `news:events:v1`、`news:idx:all:v1`、`news:idx:cat:{pb,lsf,eff}:v1` 等待已有 TTL 清理或按这些准确 key 手动删除，不通配清空其他新闻数据。

`TournamentUser` 是比赛积分持久化汇总表，Redis 用 18 个 zset 排序；total 降序，GSC、小金羊杯、四种竞速赛制和效率 best 均升序。站内用户创建任意已支持赛种的 participant 时，信号在当前数据库事务内补建 `TournamentUser`，删除报名不删除该用户汇总。匿名用户数据库为 NULL，API 输出 user_id=0，不进入积分排行。竞速每周仅一场，format 为经典 `c`、NF `n`、强无猜 `q` 或强无猜NF `f`，各自维护 total/best；`weekly_total` 是四个分项总积分之和。仅更新比赛所属赛制，不按录像是否同时满足其他赛制重复发分或刷新 best。

GSC、竞速及效率 finish 任务先补齐用户汇总，再清理无录像参赛者、刷新成绩和名次、设为 AWARDED、批量公开录像，并排队独立的积分和 best 任务。结束任务不早于原 end_time 后一小时，个人时间窗口和积分衰减仍使用原结束时间。worker 单进程串行，后续两项任务没有顺序依赖；人工重算、缓存重建避免与其重叠。积分按新旧 rank_score 差额修正，批量写库，提交后批量刷新相关 zset。

效率赛只统计 OFFICIAL、标准模式的中高级录像，用原始 `timems * cl² / (1000 * bv²)` 浮点值选取 2 高 5 中，分别以 240、60 为严格上限及缺项值。效率 best 及其独立年/周字段一起写库，无成绩时为 NULL；GSC 和竞速 best 保留原整数编码及 MAX_TOURNAMENT_BEST 哨兵。各类型保存信号只比较当前成绩；删除信号从现存已颁奖 participant 重建 best。数据库 best 更新在当前事务完成，效率赛的 Redis 发布延至提交后；批量结算不触发保存信号，使用独立 best 任务。日志沿用 tournament logger。

`refresh_tournament_user_stats` 重建各类 total 与 best（含四套竞速分项和效率 best 年/周），不修改 score_current；`rebuild_tournament_user_cache` 重建全部积分 zset。`refresh_tournament_scores` 支持四类已颁奖比赛及全部四种竞速赛制，从现存录像按各赛种规则重算，并修正积分差额和所属赛制 best；不会恢复已删除报名。

GSC 历史补录不新增缓存，管理接口不画入公共 API 图。创建参赛者仍执行默认 TournamentUser 创建及 best 更新；匿名选手不写用户积分 zset。标识绑定、录像创建或提前上传时间仍通过原信号维护队列和排行；已结束个人窗口的历史导入不会新增隐藏约束。列表的 `has_videos` 使用相关 EXISTS 子查询，GSC 结果标识使用 `select_related('arbiter_identifier')`，不逐人读取用户表。完整流程见 [GSC 历史录像补录](./gsc-history-import.md)。

小金羊杯（MiniGSC）沿用 GSC 的报名、标识绑定、补录和结算流程，但使用独立模型、独立积分与历史最佳字段（`minigsc_total` / `minigsc_best`），不写 `gsc_total` / `gsc_best`。成绩取 10B+5I+3E，`t18` 是数据库持久化 generated field 并建立索引；`bt_videos` / `it_videos` / `et_videos` 三个 JSON 字段保存完整的 `[录像ID, 毫秒成绩]` 列表，缺项用 `(0, 默认值)` 占位。求和字段仍保留用于排名，但赛后公开成绩接口只返回每名用户的 18 条 ID+成绩，不返回求和字段。比赛积分 300，标识为 `k` 加四位数字。主办方按时间游标取本场录像的接口只向小金羊杯主办方或管理员开放；参赛者是否公开成绩只在比赛期间写入 `tournament:minigsc:publicize:{tournament_id}`，不增加数据库字段。写入接口只从 `tournament:normal:participants` 判断参赛者是否存在，不查参赛者表；公开读取接口直接查库枚举该届参赛者，非高频路径以简化逻辑。

participant 删除时，`revoke_rank_score_on_participant_delete` 在删除事务内锁定并更新 TournamentUser，提交后仅刷新受影响的积分 zset；扣至 0 的成员移除，年度锚点不变。数据库回滚时不发布撤分缓存。衰减及分类扣分规则见[信号触发关系](./signals.md#signal-function-map)。

比赛批量公开 `reveal_videos_for_tournament` 先在事务内更新录像公开标记，提交后才按本批固定录像 ID 发布共享变更快照、更新竞速榜、custom pluck 纪录及其 Redis 缓存、效率榜。每项更新使用独立的 `transaction.on_commit(..., robust=True)` 回调；事务回滚不发布缓存，提交后的单项失败由 Django 记录错误日志，不撤销公开状态，也不阻断其他缓存或勋章入队回调。勋章批量入队回调同样隔离异常，缓存更新不依赖入队成功。目前不自动重试失败的回调，相关缓存或勋章任务需通过现有重建、重算入口恢复。

当前积分 zset 使用固定年度锚点。`update_tournament_users` 读取缓存锚点，仅换算本批用户，不再根据用户 `last_updated` 推进基准或整体衰减其他成员。空缓存首次写入时初始化为当年 1 月 1 日 00:00 UTC。折算使用 `tournament_score_decay_factor(last_updated, 锚点)`，负时间差通过负指数自动兼容；因此年内新积分折算到年初时会放大，但所有成员共用锚点，排序等价于实时积分。锚点读取和本批写入使用 redis-py `transaction`（`WATCH` / `MULTI` / `EXEC`），年度更新并发发生时重试。数据库仍保留用户各自的 `score_current` / `last_updated`，API 回表输出这些原始值，前端按 `globalNow` 衰减显示；统一锚点只影响 Redis 排序。更新其他 total / best 字段不会改变当前积分基准。

`common.apscheduler.refresh_tournament_score_reference` 在每年 1 月 1 日 00:00 UTC 调用 `TournamentCache.refresh_tournament_score_reference`，使用 `ZUNIONSTORE` 权重将当前积分 zset 整体折算到新锚点，并在同一 Redis 事务中设置锚点；其他排行和数据库不变。同一年重复执行无副作用。调度器启动时也执行一次，补齐跨年停机；尚未补齐时，结算仍沿用旧锚点，不会混用年份。读取旧锚点、整体折算及设置新锚点采用 `WATCH` / `MULTI` / `EXEC`，与结算写入并发时保持一致。

`rebuild_tournament_current_score_cache` 从数据库按当年年初锚点重算并原子替换当前积分 zset 和锚点，不改其他 17 个排行或数据库；并发缓存写入触发重试，提交前仍可读旧榜。重算期间暂停积分结算和历史修正；`rebuild_tournament_user_cache` 清理并分批重建全部 18 个 zset 和锚点，期间暂停其他排行写入。非空当前积分 zset 缺少锚点时报错，显式重建，不做数据库 fallback。

每批排行缓存更新按字段汇总：每个 zset 最多执行一次多成员 `ZADD` 和一次多成员 `ZREM`，分别写入非默认分数与移除默认分数成员，不再为每个用户单独排入命令。缓存重建按 `batch_size` 分批读取。

`ensure_tournament_users` 按本场 participant 的非空 `user_id` 去重并执行 `get_or_create`，不覆盖已有记录；默认积分为 0，GSC/竞速 best 为 `MAX_TOURNAMENT_BEST`、效率 best 为 NULL，因此补建本身不写入排行 zset。此步骤兼容早期只有 participant、尚无 `TournamentUser` 且未发放积分的历史数据，不负责恢复已丢失的历史积分。新 participant 仍由创建信号保证关联完整。竞速和效率赛 best 保存信号先检查 AWARDED，再读取汇总与定向子类，普通报名不重复查询或补建汇总；best 删除信号在汇总缺失时补建默认行，再重算剩余历史 best。GSC 删除路径仍依赖任务入口补齐。每次任务会记录补建数量，无需额外管理命令。

`GSCParticipant.t37` 是数据库持久化 generated field，并建立 `gsc_t37_idx` 索引，服务于 GSC 排名和历史最好成绩查询。保存信号使用当前 participant 实例上的临时 `t37` 值进行 best 增量比较，因此不会为了读取 generated field 再查询一次 participant。

## 勋章图鉴

勋章规则由 `medal/definitions.py` 与代码中的静态阈值提供，不保存数据库配置，也不使用 Redis 目录缓存。目录按 code 查询与排序均在进程内完成；用户相关的可见性仍读取授予记录。

2026 年竞速打卡赛的两枚年度勋章由管理员发放。自动刷新保留已有授予及佩戴记录。管理员操作仍由同一事务更新勋章摘要，并在提交后发布佩戴缓存。

玩家摘要持久化到MySQL的`medal_playermedalsummary`，每名玩家一行，以玩家ID为主键。JSON只含有效授予的公开事实、进度数值、佩戴顺序和首次扫描状态；定义、隐藏条件和计分读取当前静态规则。摘要已建立时，`player_summary()`通过连接玩家表和摘要表的1次查询返回结果。此计数不包含认证、会话、Redis访问和中间件。

后台评估、单项授予、人工决定和佩戴服务在同一玩家锁、同一数据库事务中更新业务记录和摘要；内容相同时不改写摘要。首次读取旧玩家时从现有勋章表补齐，不扫描录像。录像或比赛参加记录删除前，在同一玩家锁和删除事务内移除关联摘要。事务提交后再删掉该玩家的 `medal:display:v4:{user_id}`；删除回滚时摘要和键都还在。下次读取从完成外键置空的记录补齐摘要。维护原始勋章表的脚本必须使用服务入口，或在相同玩家锁和事务中删除受影响摘要；现有管理员重算入口也会同步重建摘要。

录像状态查询使用组合索引 `video_state_player_level_idx(state, player_id, level)`，玩家外键由独立的 `player_id` 索引维护。原生 InnoDB 如果用包含 `state` 的组合索引检查外键，绑定、解绑更新录像状态时也可能等待勋章评估持有的玩家行锁。将 `state` 放在首列可避免这种竞争，参见 [MySQL 外键索引锁说明](https://bugs.mysql.com/bug.php?id=94148)。部署时照常运行 `makemigrations` 和 `migrate`，由 Django 替换旧组合索引并按需补建外键索引。

录像补传或上传时间修改触发的刷新，在发布摘要前校正授予日期、证据和阶段日志；摘要仍在同一事务更新，状态键在提交后按数据库中的新日期重建。已有勋章也会处理时间变化，不要求成绩改善或档位变化。新手集合及三阶勋章记录完整分项证据，任一分项改时都可以重算完成时间。

前端侧栏与勋章页通过共享服务复用按玩家保存的摘要和进行中的请求。首次扫描未完成时有限轮询；切换玩家或停用页面时取消该组件订阅，旧请求不得覆盖新玩家。保存佩戴后使相关摘要失效并通知活跃订阅者刷新。名字悬停另读 `medal:display:v4:{user_id}`；浏览器里的悬停缓存只活在当前页面会话。

普通录像上传成功后，同一浏览器启动一条共享的有限状态检查。每次等待间隔依次为 1、2、3、5、8、13、20、30 秒，最多 8 次；连续上传合并，不重置次数，慢请求不并发。`GET /api/medal/refresh-status` 只允许登录用户查询本人，使用一次 EXISTS 检查刷新和补发任务是否 READY/RUNNING，不返回任务参数、不入队、不查询录像。每次状态请求超时 5 秒；请求失败或次数耗尽后停止，下一次成功上传可以重新启动。后台队列停止或延迟超过等待上限时，不保证本轮自动同步。

任务不再待执行时，前端使对应玩家的摘要失效，活跃勋章页和佩戴栏共享一次新摘要请求；同时清除名字悬停缓存。已经打开过提示的名字会重新读取，其余名字留到下次显示。上传前仍在进行的旧请求不得写回缓存。没有活跃摘要订阅者时只使摘要失效，下次进入再读取。Redis 展示键仍由后台任务提交后更新，前端不重复计算或强制重建 Redis。该通知只影响发起上传的浏览器页面，其他浏览器没有推送。

管理员人工决定保存在 `medal_medaloverride`，操作记录追加到 `medal_medaloverridelog`。撤销规则只保存在数据库；展示缓存移除被撤销的授予，不保存锁定标记或理由。管理页提交后使同一浏览器内目标玩家的摘要失效，其他玩家缓存不变。恢复自动需要后台任务完成后重新加载；其他浏览器已打开的页面不会收到推送。详细优先规则见 [管理员勋章决定](./medal-overrides.md)。

## 勋章状态

勋章系列、类型、方向、玩法使用 `config.text_choices.Medal_TextChoices` 的短码，前端对应 `utils/medal_const.ts`；名称、说明和寄语以枚举值直接查找前端翻译字典，图片目录和勋章 code 不变。系列值最长 2 字符，其他上述枚举值为单字符。枚举成员直接引用，不在 `medal/utils.py` 另设同值别名。

逻辑 key 为 `medal:display:v4:{user_id}`，TTL 300 秒，只服务 `GET /api/medal/players/state` 展示。Redis 不保存计算状态；原始股东的最小录像 ID、未完成的新手难度和模式集合、能力自然档位、人工覆盖均从本次已读取的数据库状态取得。是否完成初始化只看 `MedalScan`，缺键或 Redis 故障不会触发全量评估。

值只含玩家佩戴的已授予短记录，顺序与佩戴列表一致，时间为 Unix 秒。没佩戴时为 `{"grants":[]}`：

```json
{"grants":[{"code":"ability.time.b","stage":20000,"timestamp":1761123456,"scope":"","tournament":null,"rank":null}]}
```

- `code` 为定义，`stage` 为当前档，`timestamp` 为 `granted_at`。
- `scope` 为 `scope_key`，普通勋章为空；`tournament`、`rank` 来自赛事授予。
- 不保存 `value`、`levels`、`modes`、`locked`、录像 ID、阈值、分数或人工理由。未入档和已撤销的条目不写入。
- 扫描后一枚都没有时可以缓存 `{"grants":[]}`；未扫描的玩家不建展示键。

后台计算一次加载有效定义、玩家进度、全部授予和人工覆盖。普通录像按主键批量读取，与数据库自然档位及新手集合比较。同档从 48 秒提升到 46 秒不改授予证据；补传更早录像或修改时间仍按需校正发放日期、证据和阶段日志。证据失效只重算受影响难度；首次扫描、显式完整刷新和既有批量变更入口仍完整评估该玩家。旧数据库进度缺少集合时查询一次历史补齐。

摘要在业务事务内更新。佩戴列表、其中的公开短记录或扫描状态变化才注册提交后发布；内部集合变化或结果完全不变均不发布。发布时重新取得同一玩家锁，连接读取最新摘要，在持锁期间批量写 Redis；旧提交回调和缓存回填也遵守此锁，防止旧快照覆盖新结果。业务回滚不发布。证据删除提交后删键，下次刷新仍根据 `MedalScan` 走增量。

状态接口先批量读 Redis。缺失的 ID 一起在玩家锁内读取摘要：摘要齐全时 1 次 SELECT，部分摘要缺失时再用 1 次批量授予查询补齐展示；不查询历史录像。未扫描或不存在的玩家返回空列表，不在此接口启动扫描，首次补发仍由详情接口和 [enqueue_medal_backfill](./management-commands.md#enqueue-medal-backfill) 入队。命中缓存时没有业务 SQL。

Redis 连接和读写异常记录日志，计算及数据库摘要不回滚，状态接口返回数据库结果。发布失败时尝试删除旧值，下次请求重新回填；如果 Redis 连删除也不可用，旧值最多保留到剩余 TTL 到期。这里的重试依赖下一次缓存未命中的读取，没有新增独立发布队列。

当前浏览器标签页内，管理员授予、撤销或恢复自动的请求成功后，以及保存佩戴或上传同步完成后，共用 `refreshPlayerMedals` 使目标玩家的摘要和名字悬停缓存一起失效。已打开的悬停提示通过版本通知重新批量读取，未打开的留到下次悬停；失败的管理请求不清缓存，也不新增定时轮询。

## 写入与重建入口

| 缓存 | 主要写入入口 | 重建 / 清理入口 |
| --- | --- | --- |
| 录像最近变更 | 保存、扩展标识变更、删除及 `videos_bulk_changed`，提交后发布 | APScheduler 每小时直接执行 `common.apscheduler.cleanup_video_updates`，清除过期且不属于最近 1000 条的索引和快照；初始为空，无历史回填。 |
| 效率标准/弱可猜 Thrp / NF IOE / TPE / Path 排行 | `effranking.signals` 与批量 services，提交后更新 | `rebuild_eff_ranks --ranking-name thrp/thrp_rkc/nf_ioe/tpe/path` 指定大榜重建；管理员对应大榜的 `admin/rebuild_record` 修复单项，sum 仅从个人 hash 重算。 |
| 自定义 pluck 排行 | `customranking.services.sync_video` 提交后增量更新或按需补位；批量状态变更显式调用 add/remove service | `manage.py rebuild_custom_pluck_cache` 从 `VideoModel` 直接选优重建；正常部署保留原有 Redis 数据，无需重建。 |
| NORMAL 比赛 | `TournamentCache.update_tournament` | `manage.py rebuild_tournament_cache` 查询全部 `NORMAL` 子类，含 General，并重建。 |
| NORMAL 参赛关系 | `TournamentCache.update_participant` / `remove_participant` | `manage.py rebuild_tournament_cache` 按 `user_id` 分组重建。 |
| 比赛积分排行 | `TournamentCache.update_tournament_user` / `update_tournament_users`；APScheduler 年度锚点更新 | `manage.py rebuild_tournament_user_cache` 重建全部 18 个 zset（含 general_total）；`manage.py rebuild_tournament_current_score_cache` 原子重算当前积分 zset 和年度锚点。 |
| common 摘要 | 对应 API 内部 `cache.set` | TTL 到期自动失效。 |
| 勋章图鉴 | 静态代码规则 | 无目录缓存、数据库定义表或初始化写入；规则随代码发布。 |
| 勋章状态 | 佩戴列表、佩戴中的公开授予或扫描状态改变后，提交时读取最新摘要写 `medal:display:v4:{user_id}` | 缺键按需批量回填展示，不扫描录像；摘要删除提交后删键。`manage.py enqueue_medal_backfill` 默认给未扫描玩家入队，使用 `--all` 时也包括已扫描玩家。 |
| 文章目录 | `article.views.update_list` | 管理员手动调用 `update_list` 全量刷新。 |

## 读取约定

- NORMAL 比赛列表只读 `tournament:normal`，不在缓存未命中时回落数据库；缓存与数据库不同步视为写路径 bug。`GET /api/tournament/get_list` 的 `subclass`、`state` 可重复传入多个值，并与 `category` 取交集；`category=normal` 在缓存结果上筛选，其他分类在数据库查询时筛选后再读取子类数据。比赛页的四个类型标签只按赛种筛选，例如金羊杯使用 `category=all&subclass=g&subclass=m`；审核中、已取消分别使用 `category=all&state=p`、`category=all&state=c`。标签栏右侧的刷新按钮只重新请求当前标签。
- 共享录像变更缓存仅发布公开录像，API 层统一过滤当前隐藏记录。
- 参赛 checkin 先读 `tournament:normal:participants`，命中后再按 tournament id 查询数据库对象，用于写入录像的多对多关系。
- `customranking:pluck:{level}:rank` 只保存排序所需数据，展示字段来自同级 `detail` hash。

## 录像物理存储

录像压缩仅改变 `file`、`original_filename`、`stored_file_size`、`compression_format`、`compression_failed` 等存储字段。原始 `file_size`、`original_hash` 和解析结果保持不变，不升级前端录像缓存版本，也不将压缩容器写入 IndexedDB。

服务器磁盘摘要和 `UserMS` 文件空间均汇总 `stored_file_size`；尚未补齐的原始录像回退到 `file_size`。新上传和导入在创建录像前尝试压缩校验，成功保存压缩文件，失败保存源文件并记录 `compression_format=0`、`stored_file_size=file_size` 及失败标记，两种情况均走原有创建信号；历史文件由管理员运行 `compress_video_files` 手动转换，并在文件切换事务中同步用户空间差额，不注册 APScheduler 压缩任务。

preview 仅凭数字 ID 返回当前存储的文件，客户端按容器版本解压；download 在请求中恢复原始录像字节，复用 `original_file` 的输出大小及内存限制，不写临时文件、不缓存解压结果、不改动存储文件。两者每 IP 分别限流 `20/m` 和 `5/m`；生产 preview 及未压缩文件下载继续走 `X-Accel-Redirect`，压缩文件下载由 Django 以内存字节响应发送解压结果。

生产的 CORS 白名单、预检及公开响应头统一配置在 `default.conf`，按原始 `$request_uri` 判断，因此 `X-Accel-Redirect` 后仍保持原 API 的跨域范围。内部媒体继承 HTTPS server 的 CORS 头，并从上游变量恢复 `X-Replay-Container-Version`。DEBUG 本地开发和 Cypress 仍由 Django CORS 中间件处理。先校验、重载完整 Nginx 配置，再更新生产后端，避免切换期间缺少跨域头。
