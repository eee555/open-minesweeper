# videomanager 事件流说明

本文档记录 `VideoModel` 创建、修改、删除时需要触发的逻辑，以及会互动的 app。当前代码仍处在解耦过程中，后续修改事件逻辑时应先更新本文档。

## 核心模型

- `VideoModel`：录像主表，保存玩家、文件、审核状态、级别、模式、成绩、`pluck`、比赛标记等信息。
- `VideoModel.version`：原样保存 ms-toollib 的 `software` 字符串（软件名及版本信息），不单独提取版本号。最长 128 字符，不允许 `NULL`，默认为空字符串。新上传、导入及重新解析时填充；存量记录迁移后为空字符串，不自动解析回填。
- `ExpandVideoModel`：录像扩展信息，保存录像内标识 `identifier`、比赛标识列表 `tournament_identifier` 和冻结原因 `freeze_reason`（不设长度上限的文本，旧记录默认为空字符串）。

`VideoModel` 是多个 app 的事实事件源。任何保存 `VideoModel` 的代码都应尽量使用 `save(update_fields=[...])`，让信号接收器能判断本次修改的影响范围。

## Vibiter 录像支持

Vibiter 使用 EVF 容器及 `.evf` 扩展名，本站软件编码为 `v`。前后端根据解析所得软件名的 `Vibiter ` 前缀识别它，不依赖文件名或固定版本白名单；其他 EVF 沿用 `e`。普通解析、元数据解析、隔离解析和前端 Analyzer 均保留实际 `mode`。

当前解析依赖固定为 ms-toollib 1.6.10，支持版本见[扫雷软件说明](../../../vitepress_doc/zh/guide/software.md)。审核继续使用解析库的 `is_valid()` 结果；库内部已检查 `translated` 标记，标记为转码来源时返回不通过，映射为冻结。暂不使用 `is_valid_report()`，该版本存在 AVF 报告结论与 `is_valid()` 不一致的问题。

Vibiter 0.3.0、0.3.1、0.5.0、0.5.1 已加入审核名单；Vibiter 0.2.2 的录像开始时间截止至 2027-01-03 00:00:00 UTC。Arbiter 0.49.3、0.49.4 的截止时间分别收紧至 2013-03-15、2013-04-16 00:00:00 UTC，新增 Arbiter 0.49.5。轨迹不足的录像仍可能返回 `3`，映射为 `PLAIN`，例如 0 毫秒、1 BV 的 Vibiter 0.3.1 样本。

本次升级不修改数据库和缓存结构，也不自动重审历史录像。`refresh_videos` 不按 `parser.state` 统一重写审核状态；如需根据新规则处理存量，必须单独复核，保留人工审核决定。

Vibiter 与其他非 AVF 录像一样，通过比赛 token 归入比赛，沿用现有报名、时间窗口和计分规则。历史误记为 `e` 的录像不自动回填；已有 BBBvSummary 软件筛选设置不迁移，新默认值包含 `v`。资源页 `/resources/vibiter` 提供介绍及本站下载链接。

## 录像最近变更与首页列表

`GET /api/video/updates?since=<Unix 毫秒时间戳>` 匿名可用，返回 `{next_since, items}`。`items` 包含录像 ID 及仍可用的玩家、上传时间、审核状态、`ongoing_tournament=false`；已删除或缺少动态快照的条目仅含 `id`。按更新时间升序，每个 ID 只保留最新一次变更，不逐条返回 `updated_at`。`next_since` 为本次读取的最大更新时间，在权限过滤前计算；未读取到记录时沿用传入的 `since`。下次请求直接使用 `next_since`，`since` 包含边界；调用方先移除变化 ID 的本地条目和解析缓存，再通过元信息及 `staticdetailbatch` 重建仍可获取的录像，正常缺失直接跳过，不追加重复行。不分页或静默截断；动态字段直接由缓存提供。接口对每个 IP 限流为每 2 秒 1 次，禁止 HTTP 缓存。

Redis 的 `video:recent-updates` zset 保存录像 ID 和发布时间，`video:recent-updates:metadata` Hash 保存动态快照；两者原子批量更新。删除时只发布 ID，用空 JSON 覆盖旧快照，不保存删除前的动态字段或额外状态标记。发布时间不倒退，查询包含边界，支持爬虫按时间续爬。上传时间保留原有精度，不新增数据库更新时间字段。新建录像、公开字段实际变化、重新解析、扩展标识变化及比赛公开均在数据库提交后发布。`PARSED_VIDEO_FIELDS` 同时供输出 Schema 和变更字段清单复用；内部压缩维护、相同值保存、仅修改管理员冻结原因不发布。

写入和清理复用 django-redis 的 `get_redis_connection()` 连接及 redis-py `transaction()`：WATCH 索引和快照两个 key，读取当前状态后通过事务 pipeline 批量执行 `ZADD/HSET` 或 `ZREM/HDEL`，不使用 Lua。并发变更使 WATCH 失效时重新读取并提交，避免发布时间倒退、误删刚更新的录像或并发清理后少于保留数量。用法见 [django-redis 原生连接](https://github.com/jazzband/django-redis#raw-client-access) 和 [redis-py 事务说明](https://redis.io/docs/latest/develop/clients/redis-py/transpipe/)。

首页首次通过 `GET /api/video/updates/latest` 取得全局最近修改的 1000 条，同样返回 `{next_since, items}`，`items` 按修改时间降序；空缓存返回 `next_since=0`。后续刷新请求 `/updates?since=<next_since>`，先移除本次变化 ID 的旧条目，再重建并前移仍可获取的录像，避免边界重放或多次修改产生重复行。前端保留最近 1000 个 ID，不可重建的 ID 仍占位、不向后补齐，所以可能显示不足 1000 条。变化项绕过并失效旧解析缓存，详情正常缺失时跳过；网络失败仍保留原游标重试。未变化条目沿用已加载的详情，重建完成后一起更新列表和游标。不按上传时间或审核状态再次筛选。独立的 `newest_queue`、每日裁剪任务及管理员手动摘除入口均已移除。

`videos_bulk_changed` 的发送方须传递本次固定的 `video_ids`。标识绑定、解绑和比赛批量公开复用该信号；后续新增批量更新公开字段的入口，也必须提供对应录像 ID，不能依赖不触发保存信号的 `QuerySet.update()` / `bulk_update()`。

只发布当前公开录像；API 层再批量过滤仍存在的隐藏比赛录像，对本人和管理员同样过滤。公开录像的删除也在提交后刷新 zset 时间，只保留 ID 并清空旧动态快照；API 对数据库中已不存在的 ID 同样只返回 ID，避免旧快照复活本地数据。隐藏录像的修改及删除不发布，删除前只读取可见性，不捕获动态快照，支持实例、QuerySet、扩展记录级联及玩家级联删除。删除回滚不发布变化。

`runapscheduler` 每小时整点直接执行 `common.apscheduler.cleanup_video_updates`，同步清理索引和动态快照，不经过 Django Tasks：全局最近 1000 条始终保留（含删除），只删除其余超过 24 小时的记录。读写不裁剪，查询按实际保留记录响应；低活跃时最近 1000 条可以超过 24 小时。部署后重启后端及调度器即可，无需模型迁移。旧任务由调度器启动时注销，旧 Redis key 可用 `compact_video_cache` 清理。

索引首次上线、Redis 清空或丢失后从空开始，现有数据库无法准确重建历史变更时间。发布失败只记录日志，不回滚录像保存，也不自动重试；查询 Redis 失败返回 503。该接口提供尽力记录的短期变更索引，不保证 Redis 故障期间的完整性。新接入的爬虫先通过现有批量接口取得全量数据，再持续读取这份索引；中断超过 24 小时需要重新核对全量。

## 玩家外键索引部署

录像查询使用 `video_state_player_level_idx(state, player_id, level)`。将 `state` 放在首列后，组合索引仍能支持按状态和玩家筛选，InnoDB 会用独立的 `player_id` 索引维护外键。这样绑定和解绑更新录像状态时，不会因这个外键索引而等待勋章评估持有的玩家行锁。

部署沿用项目现有流程，在 `back_end/saolei/` 生成并应用迁移：

```bash
python3 manage.py makemigrations
python3 manage.py migrate
```

对已有旧组合索引的数据库，Django 会生成移除旧索引、创建新索引的迁移。MySQL 后端在删除旧组合索引前按需补建独立的 `player_id` 索引，外键约束继续有效。可用 `SHOW INDEX FROM videomanager_videomodel` 确认两个索引的列顺序。

`VideoModel` 已移除 `video_lmp_pluck_idx(level, mode, player_id, pluck)`，部署时由上述命令生成并执行删除索引的迁移。Pluck 回源查询继续利用保留的级别、玩家及状态组合索引缩小候选范围；个人纪录仅存 Redis，不再维护 `CustomPluckRecord` 表及其索引。

## 创建录像

主要入口：

- `common.services.new_video_by_file`（普通上传的哈希查重、解析、标识校验和创建）
- `common.services.import_video_by_file`（历史导入及纪念账号补录）
- `VideoModel.create_from_parser`
- `accountlink.services.msgames_video_import_one`
- `accountlink.services.saolei_video_import_one`
- `tournament.gsc.services.upload_gsc_history_video`（独立编排历史代传，直接调用 `create_from_parser` 并显式关联历史比赛，不依赖普通上传业务）
- 管理命令或测试中直接 `VideoModel.objects.create`

创建前通常需要完成：

- `videomanager.utils.calculate_original_hash` 分块计算原始文件 SHA-256 的前 96 位，复位文件流，再由 `find_identical_video` 查询 `original_hash` 索引。仅以哈希相等判断重复，不读取已有文件或比较大小、解析字段。普通上传命中时拒绝；导入命中时复用，不运行 parser。历史及纪念账号补录、GSC 补传仍拒绝其他用户的录像。
- `utils.parser.MSVideoParser` 解析录像文件，得到基础字段、扩展字段、状态、标识、比赛 token、`pluck`。
- `identifier` 检查标识安全性和归属。如果录像本身合法但标识不属于用户，状态应降为 `IDENTIFIER`。

未命中时只解析一次，向 `create_from_parser(..., original_hash=...)` 传入已算好的摘要，随新录像一起保存。`original_hash` 使用 `unique=True`，由数据库阻止重复哈希写入；字段自带唯一索引，已移除原来的 `video_original_hash_idx` 普通索引。保留 `null=True, blank=True`，允许多条未填充的 NULL 记录，但空字符串也是唯一值。部署时需生成并执行结构迁移；不额外扫描历史重复哈希，也不自动删除重复录像。存量由 `backfill_video_hashes` 补齐，覆盖上次回填后旧代码创建的空哈希记录。

导入传给 `create_from_parser(..., upload_time=...)` 的时间在创建信号中参与 check-in 判断，避免历史文件按当前时间误入正在进行的比赛。由于 `auto_now_add`，创建后仍通过 `videomanager.services.set_import_upload_time` 显式保存来源时间；复用文件只在指定时间更早时保存，继续触发排行信号。上传时间修正会作为一次修改发布到共享变更缓存。

创建时需要触发：

- `tournament`：`pre_save(VideoModel)` 根据 `ExpandVideoModel.identifier` / `ExpandVideoModel.tournament_identifier` 执行比赛 check-in，并可能设置 `ongoing_tournament=True`，同时暂存命中的比赛；`post_save(VideoModel)` 在录像获得主键后消费该临时结果，写入比赛的 `videos` 多对多关系。
- `videomanager`：由保存信号在提交后发布最近变更及动态快照。
- `msuser`：创建时按普通录像计数，并按符合条件的高级成绩提升上传额度。旧竞速纪录信号已移除。
- `effranking`：提交后读取数据库生成的 Thrp，尝试刷新对应级别的个人最佳及 sum；录像须为 STD、OFFICIAL、非隐藏比赛录像。
- `customranking`：自定义 pluck 排行需要录像满足 `OFFICIAL`、非隐藏比赛录像、合法自定义配置、`pluck is not None`。`VideoModel` 保存后的信号在事务提交后直接维护 Redis 纪录。
- `utils.parser.MSVideoParser`：标准三等级和当前支持的自定义 `pluck` 场景都会在解析时前台计算，保存 `VideoModel` 后触发 `customranking`。
- `videomanager.tasks`：`task_video_pluck` 入口保留，供未来重新需要后台计算时复用。

## 管理员录像审核

管理员页面“录像审核”使用 VideoList，分为“待审核”和“已冻结”，默认显示待审核。表格沿用多玩家录像列表的列配置，点击行可播放录像；冻结原因和操作均由页面扩展列提供，操作按钮直接显示。冻结原因保留多行文本，空原因显示破折号。分页接口一次联表返回每条录像的 `freeze_reason`，表格与编辑弹窗共用该数据，打开弹窗不再逐条请求明细。仅提供单条审核，不提供批量操作或删除入口。

`GET /api/video/admin/review` 仅管理员可用，接受 `state=a|b`、从 1 开始的 `start` 和 `count`（默认 25，最大 100），返回 `{items, total}`。两组均排除未公开的比赛录像；待审核按上传时间、ID 升序，已冻结按上传时间、ID 降序。后端分页可翻阅全部录像，不受公开查询 1000 条上限影响；查询使用 `video_review_queue_idx` 联合索引。部署时生成并执行索引迁移。

待审核录像可通过或冻结；已冻结录像可通过或修改冻结原因。两组统一使用 `POST /api/video/admin/approve`，接受 JSON `{"id": 123}`，复用 `staff_required` 的会话权限及 CSRF 校验，处理 `PLAIN` 和 `FROZEN`；其他状态返回 409。后端按标识归属判断：归属匹配为 `OFFICIAL`，否则为 `IDENTIFIER`。只在事务内更新审核状态，冻结原因原样保留，沿用状态变更信号刷新排行；保留文件、上传时间和比赛关联。

管理员邮件的待审核和已冻结入口分别指向 `/staff/video-review` 与 `/staff/video-review?state=b`。

## 冻结录像

管理员页面“录像信息”中查询录像后，可以输入多行冻结原因并冻结录像；已冻结录像可以通过同一按钮更新原因。原因不能为空白，不设固定长度上限。

`POST /api/video/admin/freeze` 接受 JSON `{"id": 123, "freeze_reason": "原因"}`，使用 Django 会话认证、CSRF 和 `staff_required`；权限只在 API 层检查。同路径 GET 验证管理员权限并返回 CSRF token，响应禁止缓存。详情接口返回 `video__freeze_reason`。

`freeze_video_by_id` 在共享排行准入和数据库事务内锁定主记录与扩展记录，一起保存 `FROZEN` 状态和原因。状态变更通过既有信号更新队列、竞速、效率及自定义 pluck 排行；只修改已冻结录像的原因不会重复触发排行更新。冻结保留录像文件、上传时间和比赛关联，比赛已保存的成绩不在此操作中重算。

排行更新是提交后的同步回调，不是后台任务。冻结/审核通过的 Nginx 精确路径使用 12 秒超时，高于普通请求的 uWSGI 10 秒上限，避免默认 2 秒网关先返回 504；部署须同步更新并重载 Nginx。收到 504 不表示数据库回滚，也不表示排行一定未更新，应重新查询确认；回调报错或进程被终止时仍可能只提交了状态，需要管理员修复相关纪录，重复修改冻结原因不会补刷。

冻结录像不再自动删除。更新代码、执行数据库迁移并重启 `runapscheduler` 后，调度器会清除旧的 `delete_freezed_video` 持久化任务。

## 审核通过

管理员页面“录像信息”中查询到待审核或已冻结录像后，可以点击“审核通过”，无需选择目标状态。标识已绑定到上传者时为 `OFFICIAL`（`c`），否则为 `IDENTIFIER`（`d`）；空标识或没有关联 MS 用户的录像按未绑定处理。两种原状态使用同一 approve 逻辑，历史冻结原因不会清空。

前端复用统一管理员 CSRF 拦截器，第三方客户端先通过 `GET /api/userprofile/admin/csrf` 获取 token。`approve_video_by_id` 在共享排行准入和数据库事务内锁定主记录与扩展记录，再更新状态。状态变更通过既有信号更新队列、竞速、效率及自定义 pluck 排行；比赛已保存的成绩不在此操作中重算。排行刷新期间 HTTP 准入会在修改前返回既有 503 响应。原 `/api/video/admin/unfreeze` 的 GET、POST 接口已移除，客户端统一改用 approve。

## 删除录像

实例 `delete()`、QuerySet 删除、Admin 和用户级联删除均经过删除信号，不依赖上传或管理接口显式补偿。

站长单个删除入口为 `POST /api/video/admin/delete`，复用 Ninja 的 `django_auth_superuser` 会话认证及 CSRF 校验，仅 `is_staff` 的账号不能调用。JSON 请求体为 `{"id": 123}`，每次只接受一个严格正整数 ID，不再接受 ID 数组。业务服务 `delete_video_by_id` 在共享排行准入和数据库事务内锁定、删除这一条录像，返回 `id`、`deleted` 和 `affected_tournament_ids`；录像不存在时返回 `deleted=false`，便于核对上次结果未知的请求。涉及比赛时记录警告日志，暂不发送私信。排行重建期间，HTTP 准入会在删除前返回既有 503 响应。

固定中文的站长页面位于 `/#/superuser/delete-videos`，没有菜单或管理员标签页入口。页面通过同路径的 `GET /api/video/admin/delete` 向后端验证 superuser 权限，并获取 CSRF cookie 和请求 token；该响应禁止缓存，不修改录像。页面支持粘贴 ID 列表或 JSON 数组，先校验全部输入并去重，再在警告确认后逐条发送独立删除请求。每次等待完整响应后才发下一条；失败、超时或权限失效时停止，保留已确认结果和剩余 ID，不自动重试。手动停止或离开页面不取消正在执行的请求，只阻止后续请求；刷新页面不会保存本次进度。

每个请求都有独立事务，后续请求失败不会恢复此前成功删除的录像。文件清理和排行提交回调仍在该单次请求内同步执行；拆成单个请求降低每次工作量，不保证生产环境每次都能在 Nginx 超时前完成。

- `videomanager.signals.delete_video_expansion` 在录像删除事务内清理对应 `ExpandVideoModel`；事务回滚会一起恢复。若删除源本来就是扩展记录实例或 QuerySet，则交给原有级联处理，避免重复删除。
- `customranking.signals.refresh_custom_pluck_rank_on_video_delete` 在事务提交后检查该录像是否保持缓存纪录，仅对受影响分类从剩余合格录像补位 Redis。批量待删录像不会被重新选入；没有候选时同时移除 zset/hash 项，删除回滚不发布变化。用户级联删除同样清理缓存，不重建已删除用户的纪录。
- 文件继续由 `django-cleanup` 在事务提交后删除；计数、竞速与效率榜、外站导入引用沿用各自已有逻辑。
- **删除事件保留在共享变更缓存**：只发布 ID、清空旧动态快照，占用最近 1000 条的名额；首页先移除旧条目，详情缺失时不重建，不补齐名额。
- **比赛普通删除不立即重算。** 删除录像会清除比赛的多对多关联，暂时保留已结算成绩、名次、积分和历史最好成绩。显式重算按赛种及成绩来源处理：打卡赛和 GSC 录像来源不再计入已删除录像，GSC 手工来源保留录入成绩但仍参与全场排名及积分更新。新赛种须提供自己的删除及重算规则。站长 API 已提供比赛 ID 和日志警告，隐藏页面已增加删除警告和确认；未来通知主办方的私信尚未实现，详见 [比赛录像删除与成绩一致性](../tournament/VIDEO_DELETION_PLAN.md)。

删除流程本身不修改模型字段，也不自动扫描清理历史孤立扩展行。Pluck 缺失纪录通过管理员范围刷新或 `rebuild_custom_pluck_cache` 直接从 `VideoModel` 重建，不再需要补建数据库纪录表。

删除源判定和提交后回调沿用 Django 的 [删除信号 `origin`](https://docs.djangoproject.com/en/6.0/ref/signals/#post-delete) 与 [`transaction.on_commit`](https://docs.djangoproject.com/en/6.0/topics/db/transactions/#performing-actions-after-commit)。

## 修改录像字段

### `state`

影响：

- `videomanager`：共享变更缓存应发布新的审核状态及修改时间。
- `msuser`：符合条件的高级标准录像转为官方状态时，可提升上传额度。
- `customranking`：如果自定义 pluck 录像变为 `OFFICIAL`，可尝试加入排行；如果变为不可排行状态，需要移除该录像影响。
- `identifier`：标识绑定/解绑会间接修改录像 `state`。
- `effranking`：官方资格改变时尝试加入，或为由该录像保持的 Thrp 纪录补位。

推荐写法：

```python
video.state = MS_TextChoices.State.OFFICIAL
video.save(update_fields=['state'])
```

不推荐在业务代码中直接维护多个 app 的副作用。

### `ongoing_tournament`

影响：

- `videomanager`：隐藏比赛录像不发布变更，公开后发布一次修改。
- `msuser`：比赛录像创建时不计入普通录像数量；公开时不追加计数。
- `customranking`：比赛录像不进入纪录。
- `effranking`：隐藏比赛录像不进入 Thrp 榜，公开后可尝试加入。
- `tournament`：该字段由比赛 check-in 逻辑设置，表示录像属于进行中的比赛。比赛结束后，应将 `ongoing_tournament` 设置为 `False`。

推荐写法：

```python
video.ongoing_tournament = True
video.save(update_fields=['ongoing_tournament'])
```

### `pluck`

影响：

- `customranking`：保存 `pluck` 后，如果录像满足 density 排行条件，在提交后尝试刷新对应玩家的 Redis 纪录；当前纪录变差或失效时查库补位。
- `utils.parser.MSVideoParser`：普通三等级和当前支持的自定义录像都会在解析时直接计算 `pluck`。

推荐写法：

```python
video.pluck = pluck
video.save(update_fields=['pluck'])
```

### 排行字段

旧经典排行的字段比较、分类迁移和补位逻辑已移除，恢复要求见 `../msuser/refactor.md`。录像本身的 `timems`、`bvs`、`iqg`、`ioe`、`path` 和只读 `stnb` 仍保留。

`customranking` 的个人最佳纪录仍按 `pluck`、`timems`、`upload_time` 比较；纪录只存 Redis，zset 使用简化 score 保存全榜排序。

`effranking` 使用数据库生成的 `thrp = bv / (left_ce + right_ce + double_ce)`。`CAPTURE_FIELDS` 已包含 `bv` 和三个有效点击数字段；其中 `right_ce` 在效率榜中参与分母计算，不用于区分 NF。保存后先判断影响范围，提交后再读取持久化的 Thrp，避免使用实例上的旧派生值。原纪录变差或失效时只查询受影响玩家、级别的补位。

### 文件和解析字段

录像文件已接入 MSRC 存储及前端按需解压，生产部署及历史录像全量转换已完成，本计划已结项。新上传和导入立即压缩，后续格式升级使用 `compress_video_files` 手动转换，不注册定时压缩任务。字段、协议和维护说明见 [录像文件压缩方案](./VIDEO_FILE_COMPRESSION_PLAN.md)。

`refresh_video(video)` 会重新解析文件并刷新所有文件包含的数据。

`python manage.py refresh_videos` 按主键顺序遍历全部录像并逐条调用此函数，不筛选状态或模式，不使用批量更新。有变化时由实例保存触发信号；无变化时不会强制保存。解析阶段的已知异常包装为 `VideoParseError`，命令报告录像 ID 并跳过；数据库、文件读写及保存链路等其他错误仍停止执行。已完成的刷新保留，正常结束时汇总成功与跳过数量。

重新解析时需要同步刷新 `ExpandVideoModel.identifier` 和 `ExpandVideoModel.tournament_identifier`。其中 `tournament_identifier` 使用 `JSONField` 保存 parser 提供的比赛标识列表。

如果重新解析后 `IDENTIFIER` 录像的标识已经属于玩家，可将状态改为 `OFFICIAL`，并通过状态保存触发后续事件。

## 互动 app

### `identifier`

职责：

- 维护标识文本是否安全、是否绑定到某个 `UserMS`。
- 当标识绑定、解绑、转移、删除或变为不安全时，修改相关录像的 `state`。

互动方式：

- `identifier.services` 批量更新匹配录像状态，并显式更新已有队列项、上传额度和 pluck 纪录。批量更新不触发录像保存信号。
- 竞速纪录由 `speedranking` 的批量服务在事务提交后更新或补位，仅处理这些录像保持的单项。
- 效率纪录同样显式调用 `effranking.services` 的批量加入/移除服务，不能依赖被批量更新绕过的保存信号。

### `tournament`

职责：

- 创建录像前识别比赛 token 或 Arbiter 标识。
- 对进行中比赛设置 `video.ongoing_tournament=True`。
- 创建后把录像加入比赛的 `videos` 多对多关系。
- 比赛结束后为比赛录像设置 `video.ongoing_tournament=False`。

互动方式：

- `VideoModel.create_from_parser` 将 parser 的 `tournament_identifier` 列表写入 `ExpandVideoModel`。比赛 check-in 直接读取 `video.video.tournament_identifier`，不再在 `VideoModel` 实例上暂存比赛 token 临时状态；`tournament` 仍会在 `pre_save` 到 `post_save` 之间短暂保存已命中的比赛对象，用于创建后写入 M2M。
- `tournament.signals` 在 `pre_save` / `post_save` 中完成 check-in。
- `reveal_videos_for_tournament` 在批量公开后调用竞速、效率和 pluck 的批量服务，不逐条保存录像。

### `msuser`

- 保留用户标识列表、录像计数和上传额度。
- NF 独立于 mode，以 `flag == 0` 判断；NF 子计数会与模式子计数重叠，空值不视为 NF。
- `post_save(VideoModel)` 在创建普通录像时增加计数，并在满足条件时提升上传额度。
- `pre_delete(VideoModel)` 在删除普通录像时减少计数，删除录像不回退额度。
- 已移除经典纪录字段、纪录刷新信号、UserMS 新闻信号及旧 Redis 排行读写。
- 新竞速榜的保存/删除信号和跨 app 批处理由 `speedranking` 负责，见 `../speedranking/README.md`。

### `effranking`

- `post_save(VideoModel)` 和 `post_delete(VideoModel)` 在事务提交后更新 Thrp 纪录及四个排序索引；事务回滚不写缓存。
- 绑定/解绑标识及比赛公开分别由业务入口显式调用批量服务。
- 纪录和索引均在 Redis，读接口不回源；全量重建使用 `rebuild_eff_ranks`。规则、错误日志与并发限制见 `../effranking/README.md`。

### `customranking`

职责：

- 维护pluck自定义排行榜。
- 每个玩家、每个支持的自定义配置在 Redis 中只保留一条最佳录像。
- Redis 缓存保存所有用户的纪录。

互动方式：

- `customranking.signals` 监听 `VideoModel` 的 `player_id`、`level`、`mode`、`state`、`ongoing_tournament`、`pluck`、`timems`、`upload_time`；不监听 `flag`，pluck 排行不需要 NF 信息。
- 提交后通过 service 直接比较、更新或补位 Redis；批量状态更新显式调用对应的批量 service。

### `common`

职责：

- 提供上传入口，做文件、用户、标识和重复录像检查。
- 调用 `VideoModel.create_from_parser` 创建录像。
- 创建后触发必要的保存事件及变更发布。

当前上传链路中仍有显式调用 `video.update_redis()`，它仅保留旧上传日志；共享变更及动态快照由 `videomanager.signals` 在提交后发布。

### `accountlink`

职责：

- 从外部站点导入录像。
- 复用 parser 和 `VideoModel.create_from_parser`。
- 导入后可能修改 `upload_time`，并触发同样的录像事件链。

## TODO

- `VideoModel.update_redis()` 已经不再维护 Redis 队列，且 `pluck` 调度和录像数量统计职责也已移出；名称和剩余职责都已经过时。
  - 当前实际职责只剩按录像状态写上传日志。
  - 上传日志应迁移到 `videomanager.signals`，和变更发布同属录像状态/创建事件的本 app 副作用。
  - 完成日志迁移后，应删除 `update_redis()`，上传、导入等入口不再需要显式调用它。
- 录像数量统计已迁移到 `msuser.signals`。
  - 创建录像会增加总数统计；删除录像会减少总数统计。
  - 经典级别和模式会同步维护对应子计数；所有模式/级别的 `flag == 0` 录像同时计入 NF。
  - `video_num_limit` 只会在符合条件的高级标准官方录像保存后提升，删除录像不会回退上限。
  - 后续若要处理状态回退、模式/级别变化，应先明确统计口径，再扩展 `msuser.signals`。
- `videomanager.signals` 是 `_old_values` 的统一来源，新增依赖旧值的 app 时应先扩展 `CAPTURE_FIELDS`。
  - 当前用于队列、custom pluck、竞速和效率排行；效率榜额外依赖 `left_ce`、`double_ce`。
  - 如果未来新增依赖 `file_size`、`end_time`、`cell*`、`flag/op/isl` 等字段的副作用，需要同步补充。
- 批量修改仍不能依赖普通 `save()` 信号。
  - `identifier` 已批量更新状态并显式补偿队列、上传额度、pluck、竞速和效率排行；比赛公开也已接入对应批量服务。
  - 其他数据迁移批量修改 `state/level/mode/player/timems` 或有效点击数时，需要显式批处理逻辑，否则排行和队列不会自动保持一致。
- `update_fields` 仍是信号正确判断影响范围的关键。
  - 不带 `update_fields` 的保存会让接收器按更宽的字段集合工作。
  - 后续可以用 lint 或测试约束重要路径的 `save(update_fields=[...])` 写法。
- `pluck` 计算分工需要保持清晰。
  - 普通三等级录像在 parser 中即时计算。
  - 当前支持的自定义录像也在 parser 中前台即时计算，并通过保存 `pluck` 触发 `customranking`。
  - `task_video_pluck` 仍保留为后台入口；未来如果重新出现耗时过长的场景，可切回任务队列。
  - 如果未来增加新的自定义配置或更昂贵的指标，应先评估是否需要进入后台任务。
- 旧 `refresh_stnb` 的录像重解析入口由 `refresh_videos` 替代；经典纪录全量重建已移除。竞速和效率榜已有各自的重建命令和批量服务，刷新录像不能替代完整建榜。
- `iqg` 使用数据库 `GeneratedField` 和 `Power` 表达式。
  - 本地测试库已经覆盖基本创建和查询路径。
  - 生产部署前仍需要在同版本数据库环境做迁移预演，确认生成列表达式兼容。

## 修改限制
`customranking`是新增app，可任意修改，无需担心迁移。其他app的迁移需要让django makemigrations能自动完成。


# stnb 支持说明

## 背景

`stnb` 与 `iqg` 成正比，比例系数只由标准三等级决定：

- Beginner: `stnb = 36 * iqg`
- Intermediate: `stnb = 162 * iqg`
- Expert: `stnb = 435 * iqg`

自定义级别没有 `stnb` 定义，`VideoModel.stnb` 返回 `None`。

`iqg = bv / (timems / 1000) ^ 1.7` 已作为 `VideoModel` 的 `GeneratedField` 保存，`ExpandVideoModel.stnb` 已删除。`stnb` 属性由 `VideoModel.iqg` 派生；旧个人纪录功能已移除。 `stnb` 与 `bvs`、`ioe` 一样属于 `VideoModel` 基础字段变化后的派生指标，不再监听 `ExpandVideoModel` 的保存事件。

### 压缩存储

`videomanager.files` 统一压缩并恢复原始录像字节，供录像创建、重解析、后台 pluck 和哈希回填使用。上传和各平台导入共用 `VideoModel.create_from_parser`：解析后在内存中压缩、校验完整往返字节，再创建录像并直接保存 UUID `.msrc` 文件。压缩或校验失败时改为保存源文件，`compression_format=0`、`stored_file_size=file_size`，设置 `compression_failed=True` 并记录日志，允许后续 `--retry-failed` 手动重试；新录像没有文件切换过程。

历史文件由转换服务验证原始大小、已存哈希、MSRC 目标格式及完整往返字节，再保存独立归档并短事务切换路径；提交后检查引用并立即删除旧文件。转换不调用录像 parser，也不触发录像保存信号。

`GET /api/video/preview?id=123` 只接受数字 ID，返回当前存储字节（MSRC 容器或尚未压缩的源文件），每 IP `20/m`；生产环境通过 `X-Accel-Redirect` 发送。`GET /api/video/download/123` 返回原始录像文件，压缩录像在后端复用 `original_file` 解压后由内存字节响应发送，每 IP `5/m`，不写临时文件或保存解压结果。download 使用原文件名，`X-Replay-Container-Version` 固定为 `0`；preview 按实际响应格式设置文件名和容器版本。两者都不需要软件参数。

生产的公开 API CORS 由 `default.conf` 按原始请求 URI 统一管理，保持既有白名单，仅开放跨域 GET 且不允许跨域凭据；OPTIONS 仅处理 GET 的预检，其他方法不返回允许跨域的响应头。Nginx 同时恢复内部重定向会丢失的录像版本头。DEBUG 开发及 Cypress 直连 Django 时保留原有 CORS 中间件策略。部署时先同步 Nginx 配置并校验、重载，再更新后端；内部媒体 location 依赖 server 层响应头继承，不单独定义 `add_header`。

`original_hash`、`file_size` 仍描述原始文件；物理大小记录在 `stored_file_size`。`UserMS` 空间统计使用物理大小，空值回退到 `file_size`；手动转换在同一事务通过 `video_storage_changed` 更新空间差额，不触发普通保存信号及排行重算。部署此统计口径变更后运行一次 `refresh_video_counts` 修正已有统计。失败保留来源文件与实际格式，设置 `compression_failed`；磁盘空间、只读存储及依赖配置错误停止整批。手动重试使用 `compress_video_files --retry-failed`。没有 APScheduler 压缩任务。
