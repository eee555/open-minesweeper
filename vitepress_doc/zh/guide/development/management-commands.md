# 后端自定义管理命令

本文档记录自定义 Django 管理命令及本地数据初始化入口。除单独注明外，均在 `back_end/saolei` 目录下执行，管理命令的完整参数可通过 `--help` 查看：

```bash
python manage.py <command> --help
```

## 邮件翻译目录

邮件使用 Django 原生 i18n。先安装完整 GNU gettext 工具（Debian/Ubuntu：`sudo apt-get install gettext`；Windows 按 [Django 官方说明](https://docs.djangoproject.com/en/6.1/topics/i18n/translation/#gettext-on-windows)安装并将 bin 目录加入当前终端 PATH），需包含 `xgettext`、`msgmerge`、`msguniq`、`msgattrib` 和 `msgfmt`。

从 `back_end/saolei/common` 执行内置命令，可避免扫描虚拟环境和无关资源：

```bash
python ../manage.py makemessages -l zh_Hans -l es
# 编辑 locale 中的 .po 译文后：
python ../manage.py compilemessages
```

英文为源文案，简体中文和西班牙语目录分别是 `common/locale/zh_Hans` 和 `common/locale/es`。只提交 UTF-8 无 BOM 的 `.po`，不提交生成的 `.mo`；修改译文后须编译并重启 worker。CI 与生产 `start.sh` 已在测试或启动前编译，编译失败不继续启动。通知运行约定见仓库 `back_end/saolei/common/email_notifications/README.md`。

## 录像分享预览

### `prepare_share_preview`

位置：`videomanager/management/commands/prepare_share_preview.py`。使用随代码发布的棋盘图块生成固定的 `MEDIA_ROOT/thumbnail/placeholder-v2.png`，不读取录像、不扫描历史目录。

```bash
python manage.py prepare_share_preview
```

首次部署先安装 `requirements.txt` 中的 Pillow，再运行本命令；每次 `SHARE_PREVIEW_VERSION` 变更后也须重新运行，为新版本准备占位图。完成后重启 Web 和现有单个 `db_worker_robust`。Nginx 复用现有 `/internal-media/` alias；需确保 worker 能遍历父目录、读取图片。DEBUG 也只返回 `X-Accel-Redirect`，图片验收通过 Nginx 入口进行。首版不暴露分享 UI，由维护者用 `/video/<id>` 手动验证 QQ 卡片后，再开放 UI。

### `cleanup_share_previews`

位置：`videomanager/management/commands/cleanup_share_previews.py`。只入队 `videomanager.tasks.task_cleanup_share_previews` 并输出任务 ID；目录扫描、删除及 Redis 回写都由现有单 worker 完成。

```bash
python manage.py cleanup_share_previews
python manage.py cleanup_share_previews --count-only
```

默认按实际目录数量检查 2 万张阈值，达到后按 mtime 删除最旧文件，目标约 1.6 万张；不足阈值时只回写计数。`--count-only` 只重新计数，不删除文件。Redis 的 `video:share-preview:count` 只供触发参考，任务最后扫描剩余文件并覆盖；并发新增、删除造成的误差允许存在。命令不会额外启动 worker，不加文件锁，也不提供同步扫描路径。

## 数据库迁移

### `migrate`

位置：`common/management/commands/migrate.py`。复用 Django 原生迁移命令，仅将本次迁移所选 MySQL 数据库连接的 `read_timeout` 和 `write_timeout` 设置为 300 秒（5 分钟），连接建立超时沿用原配置。普通网站请求和其他管理命令仍使用原有读写超时。

```bash
python manage.py migrate
python manage.py migrate videomanager
python manage.py migrate --database default
```

原生参数照常使用，部署脚本无需改动。迁移前关闭已有连接，以新超时重新连接；命令成功或异常退出时都恢复原配置并关闭迁移连接。非 MySQL 数据库沿用原行为。此处设置的是客户端读写等待时间，不是整个迁移任务的总时限，也不调整数据库服务器的锁等待超时。

## 邮件额度首次初始化

部署和 CI 自动生成迁移。首次部署邮件额度表后，在恢复请求和 worker 前核实供应商今日已用量；默认重置时区已配置为 UTC+8。然后通过现有 `python manage.py shell` 初始化单条记录：

```python
from zoneinfo import ZoneInfo
from django.conf import settings
from django.utils import timezone
from userprofile.models import EmailSentQuota

used_today = 123  # 示例：替换为供应商当日已使用量
EmailSentQuota.objects.update_or_create(
    pk=1,
    defaults={
        'quota_date': timezone.localdate(timezone.now(), ZoneInfo(settings.EMAIL_QUOTA_TIME_ZONE)),
        'count': used_today,
    },
)
```

也可以等待新的供应商额度日期开始后再恢复发信。初始化仅用于首次切换，不能在正常重启时重置已有计数；执行期间保持请求与 worker 停止，避免覆盖并发占额。通知随全站邮件开关 `EMAIL_SKIP` 启用（`EMAIL_SKIP=False` 时生效），仍需管理员在本人设置中主动订阅。

## 纪念账号建档

### `create_memorial_account`

位置：`common/management/commands/create_memorial_account.py`。

站长先通过服务器、既有命令和 shell 核实注销及清理旧身份，再显式指定 UserProfile ID、UserMS ID 和用户名。两个编号必须分别未占用且小于各自表当前最大主键；不自动追加、不接管孤立 UserMS，空表拒绝建档。

```bash
python manage.py create_memorial_account 42 70 legend --realname "传奇玩家" --country CN
```

ID 和资料仅为示例，须替换为已核实的空缺；另支持 `--firstname`、`--lastname`、`--signature`。命令在事务内锁定两表最大主键行、复核空缺并只执行插入，模型验证或占用冲突回滚。新账号不可登录、无管理员权限、使用不可用密码及独立占位邮箱。

旧数据清理和资料维护由站长使用已有工具完成；录像补传使用 `/superuser/memorial`。业务规则见仓库 `back_end/saolei/userprofile/README.md`。

## 扫雷网首次迁移与增量同步

### `sync_saolei_api`

位置：`accountlink/management/commands/sync_saolei_api.py`。使用服务器 `secrets.json` 的 `saolei_api_key`，只处理已验证且关联一致的扫雷网账号。首批由此命令完成；迁移后已开放新 Ninja API 与前端手动同步，并增加每日自动同步任务。管理命令默认跳过 `auto_sync=False` 的账号，资料、目录和文件导入阶段都适用；只有显式指定 `--ignore-auto-sync` 才忽略开关，且不修改开关本身。涉及文件导入的阶段无视 `import_rejected` 标记，会重试所有尚未关联本站录像的白名单来源，是导入失败后的强制重试通道。

部署时先使用已有 `backfill_video_hashes` 补齐存量原文件哈希，再运行 `makemigrations accountlink --noinput` 并核对生成结果，最后运行 `migrate`。迁移文件按仓库惯例不跟踪，编号取决于服务器已有历史；应生成删除旧 `VideoSaolei`、创建独立 `SaoleiApiVideo` 及账号字段变更的结构迁移，保留账号绑定、本站录像、扩展记录及文件。首次运行可先指定一个扫雷网账号 ID 核对结果，再处理全部绑定：

```bash
python manage.py sync_saolei_api --account-id 101 --full
python manage.py sync_saolei_api --all-linked --full
python manage.py sync_saolei_api --all-linked
python manage.py sync_saolei_api --all-linked --phase metadata
python manage.py sync_saolei_api --all-linked --phase videos --limit 100
python manage.py sync_saolei_api --account-id 101 --phase videos --ignore-auto-sync
```

`--account-id` 可重复指定；`--all-linked` 表示全部已验证绑定，两者必须选择其一。`--full` 从 0 重新扫描目录，不清空数据、不回退账号成功游标；去掉此选项用于增量和中断续跑。`--page-size` 默认为 200，取值 1 至 1000。

`--account-id`、`--all-linked` 和 `--full` 都不会隐式绕过自动同步开关；必须额外指定 `--ignore-auto-sync`。未指定该参数时，在每个账号元数据阶段和每条文件下载前复查开关；已经开始的操作仍可能完成。因开关关闭而跳过的账号不算绑定错误，也不计为导入失败。

`--phase` 默认为 `all`：先完成选中账号的资料、目录和批量详情同步（`video_info` 每批最多 50 个 ID，刷新元数据），再按录像 ID 逐个下载导入。`--phase metadata` 只更新元数据，不下载文件；`--phase videos` 不请求 `stats`、`video_list` 或 `video_info`，直接按录像 ID 下载待导入来源。`--limit` 是整轮导入的尝试次数上限（失败也计入），默认不限；`--full` 不能与 `--phase videos` 一起使用。涉及文件导入的阶段要求所有存量录像的原文件哈希完整，metadata 阶段不要求。

整个命令串行共用一个客户端，数据请求间隔 2.1 秒，文件请求间隔 0.4 秒；Redis 节流与网页、每日目录调度和每小时导入 worker 共用，仍不要并行启动多个同步命令。目录页和 `AccountSaolei.video_sync_cursor` 同事务提交，失败不推进；详情及文件独立补取，避免游标已推进但后续未完成时漏导。软件精确白名单为 `Clone`、`Vienna`、`Arbiter`、`元扫雷`，其他名称只保存目录并跳过；上游 `status` 不限制导入。

目录按 ID 严格大于已存游标续跑，`next_cursor` 可等于本页最后一条 ID，不自行加 1；跨过本轮 `stats().max_video_id` 时仅提交上界内的记录，游标最多保存到上界，下一轮仍能取得紧随上界的录像。

本站文件校验直接拒收（`file/type`、`file/incomplete`、`file/level`、`file/review`）时，来源保存 `import_rejected=True`。首次拒收计入失败；后续增量及 `--full` 均跳过详情请求和文件下载，计入跳过数量，目录刷新保留标记。需要人工重试时，在 Django shell 中将指定来源的 `import_rejected` 清为 `False` 后重跑。网络、上游、配置、绑定及写入故障仍可重试；冻结或待审核等正常保存的录像不设置拒收标记。部署此字段变更也须先执行 `makemigrations accountlink --noinput` 和 `migrate`。

同主文件哈希命中时复用既有本站录像，异主冲突不改归属或上传时间。单项失败保留成功进度并汇总，退出码非零；鉴权失败和限流立即停止，不自动重试。进度见命令输出和 `accountlink` 日志；客户端错误保留异常类型和具体原因，不输出认证头或响应体。账号资料仅采用 ID、姓名和外站封禁状态，不同步成绩或标识列表。部署每日同步功能时自动生成并执行 `auto_sync` 默认开启字段的迁移，再重启 Web、worker 与统一 APScheduler；不重新清空来源表或全量导入。

文件解析通过独立子进程执行，每条最多 60 秒，原生崩溃或超时计为 `rust/panic`，继续处理下一条，不设置永久拒收标记。`accountlink` 日志在解析前记录来源录像 ID、账号 ID 和文件相对 URL，`utils.parser` 日志记录异常退出码及诊断尾部；下一轮同步会重试这类失败。隔离使用 Python 标准库 [`subprocess.run`](https://docs.python.org/3.12/library/subprocess.html#subprocess.run)，不复制 worker 的数据库连接。

## 作品排行

### `refresh_media_rankings`

位置：`media/management/commands/refresh_media_rankings.py`。低频人工维护数据库热度基准和作者聚合榜，不加入部署流程或调度器。作品列表已经直接使用 MySQL，此命令不再维护单件作品排行。

```bash
python manage.py refresh_media_rankings --check
python manage.py refresh_media_rankings --check --max-examples 20
python manage.py refresh_media_rankings --rebuild-only
python manage.py refresh_media_rankings --reference 2026-12-01T00:00:00+00:00
python manage.py refresh_media_rankings --batch-size 500
```

`--check` 按 `decay(T_db, T_r)` 汇总数据库的已审核作品，比较 `media:rank:user:hot`、`media:rank:user:likes` 与 Redis 基准，容差 `1e-6`。缺失或漂移时非零退出，并给出修复提示。`--max-examples` 默认 10，必须为正。

`--rebuild-only` 保持当前基准，只重建作者两榜。其他写入模式先把全表 `hot_value` 乘 `decay(T_db_old, T_new)` 并推进 `hot_value_updated_at`，再发布作者榜和新 `T_r`。`--reference` 默认当前时刻，不得早于 `T_db`；相同 reference 重跑不重复缩放。`--batch-size` 默认 1000，必须为正。

重建写入 `media:rebuild:<uuid>:*`，最后用一次 `MULTI/EXEC` 替换作者两榜和 anchor；空库时删除作者两榜。并发增量可能被覆盖，接受短暂漂移，失败时报 `CommandError`，数据库始终是事实来源，可重跑纠偏。推进基准是罕见事件，不为此兼容列表查询竞态；用户刷新即可开始新查询。

### 失败检测

作者榜同步失败会写入 `logs/media.log`，可使用 `--check` 检测，`--rebuild-only` 修复。单件作品的排序、筛选和滚动加载直接查 MySQL，不再使用 Redis 排行；排查应检查查询、索引、筛选条件和当前游标。

全部旧进程退出后，只删除废弃的 `media:rank:hot`、`media:rank:likes`，不能清空作者两榜及 `media:hot:anchor`。

## 勋章补发

### 静态规则升级

勋章规则和阈值由 `medal/definitions.py` 与 `medal/utils.py` 定义，通过代码评审发布。玩家进度、授予、佩戴、人工覆盖和审计日志继续保存在数据库中。未定义或停用的勋章保留历史数据，公开目录只展示已启用的定义。规则目录已改为直接读取代码定义。

已有数据库按以下步骤升级。

1. 暂停后端服务和勋章任务，备份数据库并导出 `medal_medaldefinition`。对照代码规则核对原配置。走马观花固定要求 00、05、06、10 四种模式，旧配置中的自定义模式集合不再沿用。
2. 基于服务器现有的迁移历史运行 `python manage.py makemigrations medal --name static_definitions`。检查生成的操作，确认先移除 `PlayerProgress.definition` 外键，再删除 `MedalDefinition` 模型。迁移编号取决于服务器现有历史。
3. 用 `python manage.py migrate medal --plan` 检查迁移计划，再运行 `python manage.py migrate medal`。旧外键有级联删除行为，直接通过 ORM 删除勋章定义会删除关联进度。
4. 核对迁移前后的玩家进度、授予、佩戴、人工覆盖和审计日志，确认记录数量、主键及内容一致。现有授予沿用原来的 `definition_code`，进度沿用原来的 `code`。
5. 启动新版本服务和后台工人，按下文的 `--all` 流程预览、分批入队并验收。一次性迁移和重算在部署时手动执行。

新安装按当前模型生成初始迁移，勋章定义表已从模型中移除。若升级后需要回退，应使用升级前的数据库备份和配置导出恢复，并复核外键、玩家状态和缓存。

### `enqueue_medal_backfill`

位置：`medal/management/commands/enqueue_medal_backfill.py`

默认给没有 `MedalScan` 的玩家入队 `task_backfill_player_medals`；`--all` 包含已扫描玩家，用于规则调整后的历史重算。同一玩家已有 `READY` 的补发任务时复用现有任务，不重复插入。任务优先级为 0，低于日常上传刷新。

命令本身只查询玩家并创建任务，不扫描录像、不重建 Redis。工人执行完整的 `evaluate_player`，更新玩家的全部自动勋章及摘要，保留人工覆盖决定。入队结束不代表重算完成；应检查后台任务的完成、失败状态和实际玩家结果。

| 参数 | 用途 |
| --- | --- |
| `--all` | 包含已有扫描标记的玩家；上线规则变更时需要此选项。 |
| `--dry-run` | 只显示候选数量及 ID 上界，不创建任务。 |
| `--batch-size 200` | 每次读取的玩家 ID 数量，按主键分页，不使用 OFFSET；不代表任务执行限速。 |
| `--limit 500` | 本次最多处理的玩家数（含已存在待执行任务的玩家），用于分次入队。 |
| `--after-id ID` | 仅处理大于此 ID 的玩家，用于续跑。 |
| `--through-id ID` | 玩家 ID 上界；未指定时固定为命令启动时的最大 ID。 |

```bash
# 默认仅补发从未扫描的玩家
python manage.py enqueue_medal_backfill

# 规则更新：先预览全部玩家，再小批入队
python manage.py enqueue_medal_backfill --all --dry-run
python manage.py enqueue_medal_backfill --all --limit 500 --batch-size 100

# 待本批任务完成并验收后，按日志给出的 last_user_id 和 through_id 续跑
python manage.py enqueue_medal_backfill --all --after-id LAST_USER_ID --through-id THROUGH_ID --limit 500 --batch-size 100
```

失败时命令报告最后成功处理的玩家 ID，可携带相同筛选选项续跑；已有 READY 任务会去重。重复全量评估不会产生同一勋章的重复授予，但已完成玩家再次入队仍会产生查询负载。分批观察工人积压和数据库负载，不要一次无上限地塞入全部生产玩家；只重复失败任务时也应按实际状态选择范围。

线上“走马观花”从旧十模式切到四模式时，必须覆盖已扫描玩家。部署静态规则和数据库结构迁移后，使用上述 `--all` 流程补发；仅刷新页面、清 Redis 或运行默认命令都不能保证旧玩家被重新评估。按各模式最早过审录像确定首次集齐时间，人工禁止发放仍优先，不自动加入佩戴。

## 小游戏排行榜

`minigame/management/commands/rebuild_minigame_ranks.py` 从数据库最佳成绩重建 ZSET、明细 Hash 和初始化标记；空榜也初始化。不修改数据库，允许与提交并发时产生偶发偏差。

```bash
python manage.py rebuild_minigame_ranks
python manage.py rebuild_minigame_ranks --ranking-key left-click-b-50-v1
```

首次部署先运行 `python manage.py migrate`。缓存也可在首次查询时按需初始化；Redis 故障期间查询降级至数据库。

## 录像缓存升级

### `compact_video_cache`

精简四种自定义 pluck 榜详情 Hash 的重复展示字段，并删除已停止维护的 `newest_queue`、`freeze_queue`、`review_queue`。不扫描 Redis keyspace，不修改共享录像变更索引及动态快照；并发修改或删除的 pluck 成员不会被旧值覆盖或重新加入。

```bash
python manage.py compact_video_cache --dry-run
python manage.py compact_video_cache
```

先部署新的前后端并确保旧写进程已退出，再运行压缩。命令可重复运行，输出改写数量及内存估算；接口与存储字段对照见仓库中的 `front_end/src/services/videoService.md`。

## 本地公开数据快照

### `dangerzone.init_local_test`（独立脚本）

下载和初始化入口分别位于 `dangerzone/download_public_data.py`、`dangerzone/init_local_test.py`，使用 `python -m` 启动。

**初始化会清空本地数据库和 `saolei_website` 对应的 Redis 数据库。** 使用独立的本地测试数据库和 Redis，执行前停止 worker、定时任务及其他写入。要求不存在 `.production` 标记、`DEBUG=True`、`E2E_TEST=True`，数据库及 Redis 均为回环地址；导入前会校验快照完整性和引用关系。

```bash
# 下载公开元数据，支持断点续传。
python -m dangerzone.download_public_data
# detailbulk 不可用时，使用已有详情及公开录像列表完成快照：
python -m dangerzone.download_public_data --skip-details
python manage.py migrate
# 读取快照，清库、导入，并创建当天经典周赛。
python -m dangerzone.init_local_test
# 只导入，不创建周赛：
python -m dangerzone.init_local_test --no-weekly
```

默认快照目录为 `tmp/public-data`。下载使用 `--output-dir`，导入使用 `--snapshot-dir` 指定其他目录。下载仅请求公开 API，每次响应完成后至少等待 1.25 秒；`--interval` 可增加间隔。已完成的快照不会刷新已有数据，获取新数据需换目录；旧版快照可通过重新运行下载入口补齐用户标识。

导入保留用户/录像 ID、公开属性及用户标识归属，并自动重建录像计数、上传额度、竞速榜（含强无猜普通/NF）、效率榜（标准/弱可猜 Thrp、NF IOE、TPE、Path）、pluck 纪录缓存和录像状态队列。`--no-weekly` 仅跳过创建周赛，不影响重建。

- 管理员：ID `2`，密码 `admin123456`；普通账号：ID `48`，密码 `user123456`。用户名保留生产数据；可通过 `--admin-password` / `--user-password` 指定其他密码。
- 其他用户禁用密码登录；仅 ID `2` 获得本地管理员权限，邮箱统一为 `user-{id}@example.invalid`。
- 快照不包含原密码、邮箱、录像文件、头像文件和比赛关联。录像可用于列表和排行测试，不能在本地播放或重新解析；录像计数无法排除缺失关联的已公开比赛录像。
- `--skip-details` 优先使用已有详情，其余录像使用列表数据。缺失指标保持 NULL，录像内标识可能为空；保留列表提供的 `flag` 用于 NF 判断，不凭旧模式推测。
- `--metadata-index` 跳过录像列表的重复解析，仅供不依赖 Pluck 的测试使用，不可与 `--skip-details` 同用。

下载选项、快照格式与兼容限制统一见仓库中的 `back_end/saolei/dangerzone/readme.md`。

## 缓存重建

### `rebuild_eff_ranks`

位置：`effranking/management/commands/rebuild_eff_ranks.py`

从录像数据库重建效率榜。`--ranking-name` 支持 `thrp`（默认，包含高级 NF 满分列表）、`thrp_rkc`（弱可猜普通四项）、`nf_ioe`、`tpe` 和 `path`；`--batch-size` 默认 1000，必须为正数。新增大榜后需显式执行，将历史录像纳入缓存，不需要个人纪录数据迁移。

```bash
python manage.py rebuild_eff_ranks
python manage.py rebuild_eff_ranks --ranking-name thrp_rkc
python manage.py rebuild_eff_ranks --ranking-name nf_ioe
python manage.py rebuild_eff_ranks --ranking-name tpe
python manage.py rebuild_eff_ranks --ranking-name path
```

`thrp_rkc` 只从 `mode=10` 的合格录像重建三个单项及 sum，原子替换一个 hash 和四个 zset，不修改标准 Thrp 或其高级 NF 列表。无需数据库迁移；本地快照初始化也会重建该榜。

`tpe` 会同时重建 TPE、TPE2、TPE3 的六项个人纪录和九个排序 zset。新增公式上线后需执行一次，补齐历史纪录；无需数据库迁移。

`path` 重建九项独立个人纪录及十二个排序 zset，仅替换 Path 的十三个 key。首版沿用现有索引，规则与测量依据见 `back_end/saolei/effranking/path/README.md`。

首次建榜或缓存丢失后执行，API 不回源数据库。执行前暂停录像上传、审核、修改、删除、标识绑定/解绑和比赛公开等写入。命令先构建临时榜，成功后原子替换，失败保留旧榜。规则见 `back_end/saolei/effranking/README.md`。

### `rebuild_speed_ranks`

位置：`speedranking/management/commands/rebuild_speed_ranks.py`

从 `VideoModel` 按玩家分段重建竞速排行榜。`--ranking-name` 可选 `saolei` 或 `saolei_nf`，省略则重建两者；`--batch-size` 默认 1000，必须为正数。

```bash
python manage.py rebuild_speed_ranks
python manage.py rebuild_speed_ranks --ranking-name saolei_nf --batch-size 1000
```

首次建榜或缓存丢失后执行，API 不自动回源。执行前暂停录像上传、修改、删除、标识绑定/解绑及比赛公开等写入。命令先构建临时榜，成功后依次原子替换各大榜，失败保留尚未发布的大榜原缓存。编码和升级要求见 `back_end/saolei/speedranking/README.md`。

### `rebuild_strict_ng_ranks`

位置：`speedranking/management/commands/rebuild_strict_ng_ranks.py`

从 `VideoModel` 重建强无猜竞速榜，只接收强无猜模式、3BV 非空且初级 3BV ≥ 2 的录像；中级、高级没有下限。`--ranking-name` 可选 `strict_ng` 或 `strict_ng_nf`，省略则重建两者；`--batch-size` 默认 1000，必须为正数。

```bash
python manage.py rebuild_strict_ng_ranks
python manage.py rebuild_strict_ng_ranks --ranking-name strict_ng_nf --batch-size 1000
```

与 `rebuild_speed_ranks` 相互独立，互不清空对方的缓存；同样先构建临时榜，单个大榜成功后原子替换，最后清理临时 key。执行前暂停录像上传、修改、删除、标识绑定/解绑及比赛公开等写入。规则见 `back_end/saolei/speedranking/README.md`。本地快照初始化 `init_local_test` 在导入数据后调用此命令，无需手动重建强无猜榜。

### `rebuild_pb_ranks`

位置：`speedranking/management/commands/rebuild_pb_ranks.py`

从录像数据库重建 PB 普通/NF 榜、用户排名和小榜人数。`--batch-size` 默认 100，必须为正数。

```bash
python manage.py rebuild_pb_ranks
```

首次建榜或缓存丢失后执行，API 不回源。执行前暂停 PB 相关读写，包括上传、审核、绑定/解绑、删除及比赛公开。命令直接清空 PB 命名空间后重建，失败可能留下部分缓存，排除错误后重新运行。PB 原榜与小榜 rank 全部刷新后，命令末尾统一调用一次 PB 衍生榜整榜重建，因此不需要再单独执行 `rebuild_pb_derived_ranks`。

### `rebuild_pb_derived_ranks`

位置：`speedranking/management/commands/rebuild_pb_derived_ranks.py`

从现有 `speedranking:pb:player:*` 用户 hash 全量重算收集、战力、典型时三个大榜，不重新扫描录像表。`--batch-size` 默认 100，必须为正数。

```bash
python manage.py rebuild_pb_derived_ranks
```

用于 BV 频率表、分段边界或概率变更后整榜刷新，也可修复衍生缓存丢失或不一致。分段边界变更还需同步前端 `services/pbDerivedService.ts` 的静态副本 `derivedSegments`；前后端配置都硬编码到代码中，不设置 version，也没有配置摘要能提示后端变更或前端漂移。命令先清空 `speedranking:pb_derived:*`，再按批写入；第一版不引入双写切换，执行前须暂停录像上传、审核、绑定/解绑、删除、比赛公开等 PB 写入及相关读取。失败会记录异常并中断，可能留下部分缓存，排除错误后必须重跑。执行顺序必须是「先 PB、后衍生」：`rebuild_pb_derived_ranks` 不会补建缺失的 PB 原榜。日常更新直接在成绩值上差量累加；成绩 hash 缺失或类别不一致时该次变更回退全量重算，但没有 PB 变更的用户不会自愈。分段或频率表变更后成绩按旧口径计算，缓存丢失与配置变更都须整榜重建或单项修复。单独修复某个用户可在管理员页面使用“排行纪录重建”的 `PB 衍生榜` 选项，对应 `POST /api/speedranking/pb_derived/admin/rebuild_player`。

### `rebuild_top_ranks`

位置：`speedranking/management/commands/rebuild_top_ranks.py`

从录像数据库重建 top 前五明细、十八个均值索引、二十四个 top1 索引、锚点及软实力/LSF 派生榜。`--batch-size` 默认 100，必须为正数。

```bash
python manage.py rebuild_top_ranks
```

首次建榜或缓存丢失后执行，查询不自动回源。命令构建临时榜后原子发布，失败保留旧榜；强制终止可能遗留临时数据。重建期间等待在途写入完成，相关新 HTTP 写请求返回 503，后台写入等待，旧榜仍可读取。

所有进程必须共享可写的 `TOP_RANKING_LOCK_PATH`（默认 `BASE_DIR/runtime/top-lock.sqlite3`）；不要删除活动锁文件，自定义写入脚本也须遵守准入。缓存及锁的约定见 `back_end/saolei/speedranking/README.md`。

### `rebuild_top1_ranks`

位置：`speedranking/management/commands/rebuild_top1_ranks.py`

仅扫描现有 top 明细 hash，用各项首条成绩重建二十四个 top1 索引，不读取录像数据库，也不改动共享明细、top5 均值索引、锚点或 LSF。首次部署 top1 且已有完整 top 缓存时执行此命令即可；共享明细丢失或损坏时应改用 `rebuild_top_ranks`。

```bash
python manage.py rebuild_top1_ranks --batch-size 100
```

`--batch-size` 必须为正数。命令使用与 top 全量重建相同的独占准入，分批生成临时索引后统一发布；失败保留旧索引并记录日志。共享 hash 为空时会清空旧 top1 索引。

### `rebuild_top_soft_ranks`

位置：`speedranking/management/commands/rebuild_top_soft_ranks.py`

从现有 top 原始榜和实时锚点重建软实力/LSF 索引，不修复原始榜。使用与 `rebuild_top_ranks` 相同的独占准入和临时榜发布逻辑，失败保留旧版。首次建榜或原始榜损坏时使用 `rebuild_top_ranks`。

```bash
python manage.py rebuild_top_soft_ranks
```

### `rebuild_tournament_cache`

位置：`tournament/management/commands/rebuild_tournament_cache.py`

清空并重建 `tournament:normal` 和 `tournament:normal:participants`，包含 `NORMAL` 状态的全部比赛子类及其参赛关系（包括 General 自定义比赛）。小金羊杯的成绩公开选择只存 Redis，不在此命令重建范围。执行时暂停上传、报名及比赛状态写入，避免全量重建覆盖增量更新。

```bash
python manage.py rebuild_tournament_cache
```

### `rebuild_tournament_user_cache`

位置：`tournament/management/commands/rebuild_tournament_user_cache.py`

重建 `TournamentUser` 的全部 Redis 排行缓存。当前积分统一折算到当年 1 月 1 日 00:00 UTC，其余字段按数据库值写入，不修改数据库。执行期间暂停积分结算及其他排行缓存写入；只需修复当前积分排序时，使用 `rebuild_tournament_current_score_cache`。

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--batch-size` | `1000` | 每批处理的缓存行数 |

```bash
python manage.py rebuild_tournament_user_cache
```

### `rebuild_tournament_current_score_cache`

位置：`tournament/management/commands/rebuild_tournament_current_score_cache.py`

从 `TournamentUser.score_current` / `last_updated` 重算当前积分排行，统一使用当年 1 月 1 日 00:00 UTC 锚点。不修改数据库或其他排行，也不重复发放积分。

重建期间暂停积分结算和历史积分修正任务。命令在同一 Redis 事务内原子替换排行与锚点，重复执行不会累计衰减。

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--batch-size` | `1000` | 每批读取的用户数，必须为正整数 |

```bash
python manage.py rebuild_tournament_current_score_cache
```

### `rebuild_custom_pluck_cache`

位置：`customranking/management/commands/rebuild_custom_pluck_cache.py`

直接从 `VideoModel` 按玩家、配置选取最佳录像，重建自定义 pLuck 排行的 Redis 缓存，不维护额外的数据库纪录表。命令先清空指定配置的缓存再分批写入，执行时暂停相关写入；失败后排查并重跑。正常部署保留现有 Redis 数据，无需执行本命令。

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--level` | 无 | 只重建指定自定义级别；省略则重建全部配置 |
| `--batch-size` | `1000` | 每批写入 Redis 的纪录数量 |

`--level` 的合法值以 `config/customranking.py` 中的 `CUSTOM_PLUCK_CONFIGS` 为准，`--help` 也会列出。

```bash
python manage.py rebuild_custom_pluck_cache
python manage.py rebuild_custom_pluck_cache --level c16_30_150
```

## 数据刷新

### `compress_video_files`

位置：`videomanager/management/commands/compress_video_files.py`

手动将历史录像或旧格式文件转换为 `videomanager.config.TARGET_COMPRESSION_FORMAT` 指定的 MSRC 格式，当前为 `(1, 1, 2)`。新上传和导入优先保存压缩文件，校验失败时保存源文件并标记失败，可用 `--retry-failed` 重试。符合目标格式的录像会跳过，不启用定期压缩任务。只在前后端均已支持 MSRC 后执行本命令。

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--start` | `0` | 包含的起始录像 ID |
| `--end` | 不限制 | 不包含的结束录像 ID |
| `--batch-size` | `100` | 每批读取的候选记录数，必须为正整数 |
| `--dry-run` | 关闭 | 仅列出候选 ID 与相对路径，不读写文件 |
| `--retry-failed` | 关闭 | 仅重试失败记录，每条在本次执行中最多尝试一次 |

```bash
python manage.py compress_video_files --dry-run
python manage.py compress_video_files --start 1000 --end 1100
python manage.py compress_video_files --retry-failed
```

默认跳过已经采用目标格式及已标记失败的录像。每条先读取原始字节，验证大小、已有哈希、压缩输出格式及完整解压还原；完整保存归档后，以原路径和格式未变化为条件更新数据库，并在同一事务同步 `UserMS` 存储空间差额。提交后检查旧路径引用并立即清理，允许切换瞬间的播放或下载失败后重新请求。命令显示总量及逐条进度，不重新解析录像、不触发普通保存信号，不改原始大小、哈希或排行。

单个损坏或缺失文件保留原记录及格式、标记失败并继续；依赖配置、磁盘空间、只读存储、权限及数据库错误停止本轮，之前完成的转换保留。失败文件通过 `--retry-failed` 手动再试；目标变化不会自动清除失败标记。数据库提交结果不明时保留文件供核对，清理失败仅记录日志。

### `backfill_video_hashes`

位置：`videomanager/management/commands/backfill_video_hashes.py`

部署后先完成数据库迁移，再手动执行本命令，为所有尚无 `original_hash`（NULL 或空字符串）的录像回填原始文件 SHA-256 的前 96 位，保存为 24 个小写十六进制字符。包含所有状态及比赛录像；已有哈希保持不变。逐个读取文件计算，不解析录像，仅通过条件更新写入哈希，不触发保存信号、排行或缓存更新，不修改上传及查重逻辑。

启动时统计待回填数量并固定最大录像 ID；按 ID 分批读取记录，文件分块计算哈希，避免一次加载全部录像或文件内容。输出已处理/总数、百分比、成功、失败、跳过数量及当前 ID，初始和结束时也输出进度。执行期间删除或被其他进程回填的记录，可能使实际处理数量小于初始总数。上传及导入入口已在解析前计算哈希并随新录像保存；部署查重切换后应再执行一次本命令，补齐此前旧代码运行期间新增的空哈希记录。

文件缺失时报告录像 ID，保留空哈希并继续；其他文件读写或数据库错误停止命令，之前完成的回填保留，可重新执行。写入时确认文件路径未变化且哈希仍为空，避免覆盖其他进程的结果。MSRC 文件先通过统一文件层还原，再计算原始内容哈希；原文件继续分块计算。

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--start` | `0` | 起始录像 ID，包含，必须非负 |
| `--end` | 不限制 | 结束录像 ID，不包含，不能小于 `start` |
| `--batch-size` | `1000` | 每批读取的记录数量，必须为正整数 |
| `--step` | `100` | 每处理多少条输出一次进度，必须为正整数 |

```bash
python manage.py backfill_video_hashes
python manage.py backfill_video_hashes --start 10000 --end 20000 --step 10
```

### `refresh_videos`

位置：`videomanager/management/commands/refresh_videos.py`

按 ID 顺序逐条重新解析录像并通过实例保存触发信号，默认处理全部录像，不限制状态、模式、级别或比赛标记。每条录像独立加锁和提交，解析期间会阻塞同一录像的其他写入。

`VideoModel.cpath`、`epath` 分别保存 ms-toollib 的 `c_path`、`e_path`，均为可空浮点数，沿用每格 16 像素的归一化单位。新增录像直接写入，存量录像迁移后为 `NULL`，运行本命令可重新解析并回填；单纯添加字段不会自动回算。部署时先运行 `python manage.py makemigrations videomanager` 和 `python manage.py migrate`，再按需刷新指定 ID 区间。

`VideoModel.ebspw`、`etpw` 分别保存 ms-toollib 的 `expected_bbbv_solved_per_win`、`expected_time_per_win`，后者单位为秒。它们复用 pLuck 分析，未计算或结果为非有限数、负数时保存为 `NULL`，有效的零值保留。新增录像直接写入；存量录像迁移后手动运行 `python manage.py refresh_videos` 全量回填。详情接口及浏览器缓存已包含这两个字段，字段实际变化时也发布增量通知。指定 `--skip-pluck` 时保留原有 `pluck`、`ebspw`、`etpw`，不会回填这三个字段。

已知解析异常会报告 ID 并跳过；其他错误会停止命令，回滚当前条的数据库写入，此前完成的刷新和已写入 Redis 的内容不回滚。此命令不替代排行榜全量重建；需要重算录像计数时另行使用 `refresh_video_counts`。

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--start` | `0` | 起始录像 ID，包含，必须非负 |
| `--end` | 不限制 | 结束录像 ID，不包含，不能小于 `start` |
| `--step` | `100` | 每处理多少条录像输出一次进度，必须为正整数 |
| `--skip-pluck` | 关闭 | 跳过 pLuck 及期望值计算，保留原有 `pluck`、`ebspw`、`etpw` |

区间为 `[start, end)`，可仅指定一个边界；`step` 按实际处理条数计数。

```bash
python manage.py refresh_videos
python manage.py refresh_videos --start 10000 --end 20000 --step 50
```

### `refresh_video_counts`

位置：`msuser/management/commands/refresh_video_counts.py`

刷新全部 `UserMS` 的比赛、非比赛录像数量及文件空间：`video_num_total`、`video_num_tournament`、`video_size_total`、`video_size_tournament`。空间按实际存储的 `VideoModel.stored_file_size` 求和，空值回退到原始 `file_size`，单位为字节；合计字段 `video_num_all`、`video_size_all` 由数据库 `GeneratedField` 自动计算。不修改上传额度、个人纪录或 Redis。部署空间统计由原始大小改为存储大小的变更后，运行一次此命令修正已有统计。

进行中的比赛录像及关联到任何比赛的录像（包括已结束比赛）计入比赛口径，其余计入非比赛口径；不按审核状态筛选。通过 `EXISTS` 检查比赛关联，避免同一录像关联多个比赛时重复累计；无录像的用户四个基础统计均归零，包括未关联个人资料的 `UserMS`。

补录关联不立即调整统计，之后的删除、大小或归属修改按录像当前比赛归属增减，允许产生临时偏差，运行此命令统一修正。命令直接聚合当前录像，不维护历史分类标记，也不更新录像行；每批用户统计在同一事务内写入，失败回滚当前批，已完成批不回滚。迁移后先运行此命令回填新增统计。执行期间暂停录像、比赛关联及玩家归属等相关写入，避免统计覆盖。

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--batch-size` | `1000` | 每批处理的用户数量，必须为正整数 |

```bash
python manage.py refresh_video_counts
```

### `refresh_tournament_scores`

位置：`tournament/management/commands/refresh_tournament_scores.py`

同步重算指定比赛的成绩、排名、积分和参赛用户的历史最佳成绩，无需后台 worker。只接受已颁奖且有结束时间的 GSC、小金羊杯、竞速打卡赛或效率打卡赛。竞速支持经典、NF、强无猜、强无猜NF 四种赛制，分别筛选录像并更新所属赛制的积分和 best。

General 自定义比赛不接入此命令：成绩由主办方提交，不从录像重算，也不重新按名次发分；AWARDED 后的预算调整走管理员改权重任务。

命令按有效录像重算成绩，按新旧积分差额修正累计积分，并同步 Redis；不会重复累计积分或回退最后计分时间。执行期间避免修改该届录像、参赛者，并暂停相关用户的积分结算。数据库写入在一个事务内，失败会回滚；Redis 不随数据库回滚，排除故障后需重跑以恢复一致性。

重算规则按比赛类型及成绩来源区分。竞速打卡赛及 GSC 的录像来源成绩只统计现存且符合计分条件的录像，已删除录像的成绩贡献作废，由剩余录像或赛制默认值补位。竞速保留 2 高 5 中及 60/240 秒上限，NF 按 `flag=0` 筛选，强无猜按 `mode='06'` 筛选；普通经典/强无猜均包含各自 NF。GSC 的 `manual_scores=true` 按参赛者设置，保留其 9 项手工成绩，不从部分/空录像重算，但仍参与全场排名及积分更新；录像来源只统计符合模式、级别与 3BV 条件的 OFFICIAL 录像。小金羊杯规则相同，但只取 10B+5I+3E 共 18 条录像，写入三个 JSON 字段（完整录像 ID 与成绩）及独立的 `t18` / `minigsc_total` / `minigsc_best`，不修改 GSC 的 37 局成绩与纪录。手工补录的成绩来自站外录像，接口提交 10/5/3 条成绩、不接受录像 ID，服务端统一把录像 ID 写入 `0` 并计算首末与求和。匿名选手共同排名但不获得积分。

普通删除录像不立即重算或撤分；显式执行本命令时才按上述规则更新成绩、名次和积分。删除参赛记录的信号则会撤回本人积分，本命令用于修正剩余名次和积分。历史补录后的操作顺序见 [GSC 历史录像补录](./gsc-history-import.md#重试与人工重算)。新增赛种或赛制时须提供自己的删除及重算实现，再接入命令，不能默认复用另一赛种的成绩来源规则。

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `tournament_id` | 必填 | 比赛 ID，不是 GSC 届数或周数 |
| `--batch-size` | `1000` | 批量写入大小，必须为正整数 |

```bash
python manage.py refresh_tournament_scores 123
```

### `refresh_tournament_user_stats`

位置：`tournament/management/commands/refresh_tournament_user_stats.py`

补齐已颁奖比赛参赛者缺失的 `TournamentUser`，刷新历史总分、GSC/小金羊杯/竞速/效率分项积分与历史 best，并同步 Redis。竞速的经典/NF/强无猜/强无猜NF 总积分和 best 分别重建，`weekly_total` 汇总四个赛制；不会把经典赛里的 NF 成绩另记为 NF 赛制纪录。效率 best 的年/周分字段重建，不做浮点编码。不修改实时 `score_current`。运行时避免与结算或取消资格任务重叠。

General 的 `general_total` 也参与重建：按各 AWARDED 比赛当前 weight、整场冻结原始分及逐人向上取整公式计算实际积分，包含站外选手分母，但只汇总站内用户。不能直接 SUM General 的原始 rank_score；不改变已保存的行成绩或比赛 weight。

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--batch-size` | `1000` | 批量创建、批量更新和缓存写入的批大小 |

```bash
python manage.py refresh_tournament_user_stats
```

#### 竞速赛制首次上线 {#weekly-formats-deployment}

暂停比赛相关写入及 worker，在 `back_end/saolei` 执行：

```bash
python manage.py makemigrations tournament
python manage.py migrate
python manage.py refresh_tournament_user_stats
python manage.py rebuild_tournament_cache
python manage.py rebuild_tournament_user_cache
```

迁移仍由 Django 自动生成。核对旧经典积分和 best 不变、新赛制默认值不入榜后再恢复 worker。历史经典赛中的 NF 录像不另记为 NF 赛制积分或 best，无需重跑全部历史比赛结算。赛制规则见[打卡赛指南](../weekly-tournament.md)，缓存字段及默认值见[缓存结构](./cache.md)。

## 数据清理

### `cleanup_orphan_userms` {#cleanup-orphan-userms}

位置：`msuser/management/commands/cleanup_orphan_userms.py`

删除没有关联 `UserProfile` 的孤立 `UserMS`，并按既有外键级联删除这些资料的标识。通过真实关联判断是否孤立，不比较两张表的主键数值；已经关联用户的资料全部保留，包括停用账号。

```bash
python manage.py cleanup_orphan_userms --dry-run
python manage.py cleanup_orphan_userms --batch-size 1000
```

`--dry-run` 只统计；`--batch-size` 默认 1000，必须为正数；`--database` 默认 `default`，可指定已配置的数据库别名。输出只统计 `UserMS` 数量，不把级联删除的标识计入其中，重复执行没有待清理数据时输出 0。

实际删除按主键分批，每批独立事务：先锁定候选 `UserMS` 行，再重新检查用户关联，保留候选查询之后已关联的资料。失败时回滚当前批，此前完成的批次保留。命令不扫描或改写 Redis，也不重建用户排行。新的账号删除已由 `UserProfile.post_delete` 自动清理其关联 `UserMS`；本命令处理历史遗留或其他来源的孤立资料。

执行期间暂停先创建 `UserMS`、再关联账号的写入流程；尚未完成关联的新资料也符合孤立条件，命令无法将其与历史残留区分。

## 缓存清理

### `delete_legacy_speedranking_cache`

位置：`common/management/commands/delete_legacy_speedranking_cache.py`

清理 `saolei_website` Redis 中的旧竞速榜和 `news_queue`，不修改数据库或其他缓存。旧纪录 key 为 `player_{stat}_{mode}_{用户ID或ids}`，指标限于 `timems/bvs/stnb/ioe/path`，模式限于 `std/nf/ng/dg`。执行前确保旧写入逻辑已停用。

```bash
python manage.py delete_legacy_speedranking_cache --dry-run
python manage.py delete_legacy_speedranking_cache
```

`--dry-run` 仅列出匹配的 key 并统计数量。

### 录像变更缓存清理

独立最新队列及 `delete_newest_queue` 命令已移除。`runapscheduler` 每小时整点直接执行 `common.apscheduler.cleanup_video_updates`，原子删除超过 24 小时且不属于全局最近 1000 条的索引和动态快照，不经过 Django Tasks。删除记录也占位；低活跃时最近 1000 条保留超过 24 小时，不足 1000 条时全部保留。

部署后重启后端和调度器。调度器启动时注销旧的每日清理任务；`compact_video_cache` 可清理遗留队列 key。

## 后台任务与定时任务

### `db_worker_robust`

位置：`common/management/commands/db_worker_robust.py`

启动 `django-tasks-db` worker，通过 pidfile 和进程检测避免重复启动。本进程以及启动它的父进程不算另一个 worker。仅在未检测到现有 worker 时，将遗留的 `RUNNING` 任务标记为 `FAILED`，然后启动 worker；不会在运行期间自动恢复任务或重启进程。

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--queue-name` | 默认任务队列 | 要处理的队列；多个队列用逗号分隔，`*` 表示全部 |
| `--interval` | `2` | worker 轮询间隔，单位秒 |
| `--backend` | 默认任务后端 | 使用的 task backend |
| `--batch` | `False` | 传递给 `db_worker` 的批处理模式 |
| `--no-startup-delay` | 不启用 | 关闭 `db_worker` 的启动延迟 |
| `--max-tasks` | 无 | 最多处理的任务数 |
| `--worker-id` | 自动生成 | 覆盖自动生成的 worker id |
| `--pidfile` | `logs/db_worker_robust.pid` | 用于防止重复启动的 pidfile 路径 |

```bash
python manage.py db_worker_robust
python manage.py db_worker_robust --queue-name default --interval 2
```

扫雷网手动目录刷新使用 `accountlink.saolei.tasks.task_sync_saolei_catalogue`，需要 worker 正常运行；API 只入队及查询，前端每两秒轮询。关闭页面不取消任务；成功任务由既有清理流程保留七天，失败任务保留排查。定时目录同步仍由 APScheduler 直接执行，文件导入另走每小时任务。详见[录像与账号数据](./cache.md#录像与账号数据)。

知乎资料更新使用 `accountlink.zhihu.tasks.task_refresh_zhihu_profile`，审核后或手动刷新时入队，需 worker 正常运行，没有周期更新任务。去重与清理规则见[知乎关联资料](./cache.md#知乎关联资料)，SDK 配置及部署见 [accountlink README](https://github.com/eee555/open-minesweeper/blob/dev/back_end/saolei/accountlink/README.md#知乎)。

### `refresh_monitor_snapshot` {#refresh-monitor-snapshot}

位置：`monitor/management/commands/refresh_monitor_snapshot.py`

立即采样录像、任务、磁盘和内存统计，原子发布监控 JSON，供 `GET /api/monitor/summary` 读取。开发环境默认写入 `BASE_DIR/runtime/monitor.json`；生产环境默认写入与 `STATIC_ROOT` 同级的 `runtime/monitor.json`，可通过 `MONITOR_SNAPSHOT_PATH` 覆盖。首次部署或本地调试时可手动运行；日常更新由下方 APScheduler 任务执行。单项失败保留原样本及时间，其他项继续更新；具体结构见[服务器监控快照](./cache.md#服务器监控快照)。

```bash
python manage.py refresh_monitor_snapshot
```

生产环境需部署 `default.conf` 中的精确路径配置，并执行 `nginx -t` 和 reload。Nginx `alias` 应与采样实际输出路径一致；更改输出目录时同步调整配置。Nginx worker 需要读取文件及遍历父目录的权限。采样或写入失败时检查 `logs/apscheduler.log`；旧文件不会自动过期，应检查各项采样时间。

### `runapscheduler`

位置：`common/management/commands/runapscheduler.py`

在单一常驻进程中运行 `common/apscheduler.py` 注册的任务：

| 任务 | 频率 | 说明 |
| --- | --- | --- |
| `refresh_monitor_snapshot` | 启动时及每 5 分钟 | 生成统一监控 JSON；单实例执行，错过多次调度时合并执行 |
| `sync_saolei_metadata_daily` | 每天 03:30（调度器时区，当前 UTC） | APScheduler 直接同步启用账号的资料和增量目录，每批最多 50 个 ID 补取详情及 URL；不下载文件、不创建 Django Task |
| `import_saolei_hourly` | 每小时整点 | 入队一条低优先级 Django Task，按 `remote_id` 升序逐个下载启用账号的待导入录像，整轮最多尝试 1000 条（含失败）；失败来源交由 `sync_saolei_api` 重试；鉴权失败或限流立即停止，上一轮未完成时不重复入队 |
| `delete_old_job_executions` | 每天 00:03 | 清理超过 7 天的 APScheduler 执行记录 |
| `cleanup_video_updates_hourly` | 每小时整点 | 直接执行 `common.apscheduler.cleanup_video_updates`，清理超过 24 小时且不属于最近 1000 条的录像变更索引和动态快照 |
| `delete_overdue_emailverifyrecord` | 每周一 01:03 | 清理 1 小时以前的邮箱验证码 |
| `delete_overdue_captcha` | 每周一 01:05 | 清理过期图形验证码 |
| `delete_overdue_tasks` | 每周一 01:10（`settings.TIME_ZONE`，当前为 UTC） | 按 `config/common.py` 的保留期限分批清理成功的后台任务，删除总量不限 |
| `refresh_tournament_score_reference` | 每年 1 月 1 日 00:00 UTC | 将当前积分 zset 整体折算到新年年初，并原子更新锚点；数据库不变 |

年度锚点任务在调度器启动时也会执行一次幂等检查，补上跨年停机或错过的更新；同一年不会重复衰减。

冻结录像不再按时间自动删除。调度器启动时会移除数据库中遗留的 `delete_freezed_video` 任务；更新代码后需重启调度器，使旧进程停止执行该任务。

后台任务清理与管理员接口 `POST /api/common/tasks/cleanup` 共用服务；接口每类任务每次最多删除 200 条，定时任务则以每批 200 条循环删除所有符合条件的记录。失败、待执行、执行中和未配置的任务均保留。

保留期限以 `config/common.py` 为准。其中 LSF 刷新任务 `speedranking.top.tasks.task_refresh_soft_ranks` 的成功记录（含合并后正常跳过的记录）保留 7 天，由下一次周清理删除。

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--pidfile` | `logs/apscheduler.pid` | 用于防止重复启动 APScheduler 进程的 pidfile 路径 |

```bash
python manage.py runapscheduler
```

只运行一个 APScheduler 进程。修改任务注册或清理配置后，重启 `runapscheduler` 生效。

### 生产启动与日志

`start.sh` 在数据库迁移后通过 `nohup bash run_background.sh` 启动两个服务，退出后不会自动重启。环境变量如下：

| 服务 | 开关（设为 `0` 跳过） | 启动延迟（秒） | nice 值 | 轮询间隔（秒） | 日志 |
| --- | --- | --- | --- | --- | --- |
| APScheduler | `START_APSCHEDULER`，默认 `1` | `APSCHEDULER_START_DELAY`，默认 `10` | `APSCHEDULER_NICE`，默认 `10` | — | `logs/apscheduler.log` |
| worker | `START_DB_WORKER`，默认 `1` | `DB_WORKER_START_DELAY`，默认 `20` | `DB_WORKER_NICE`，默认 `10` | `DB_WORKER_INTERVAL`，默认 `2` | `logs/db_worker.log` |

重新部署前必须运行 `stop.sh`：它先向 launcher（`run_background.sh`）与已启动的 `db_worker_robust` / `runapscheduler` 发 `SIGTERM`，宽限 `${STOP_GRACE_SECONDS:-5}` 秒后再 `SIGKILL`，最后用 `pgrep` 校验并列出残留进程（有残留时退出码非零）。launcher 有 10 / 20 秒启动延迟，只杀 Python 子进程会让尚在 `sleep` 的旧 launcher 在部署后拉起旧版本代码；`db_worker_robust` 检测到已有 db_worker 进程会直接退出，于是新任务继续被旧 worker 消费；旧 worker 不认识新任务时可能因函数签名不匹配而变成 FAILED。`STOP_DRY_RUN=1 bash stop.sh` 可只打印将要执行的命令。

### 后台进程退出排查

`run_background.sh` 记录启动时间、launcher/Python PID、退出状态和信号。`137/KILL` 不能单独证明 OOM，worker 收到 `SIGTERM` 也可能以 `0` 退出，需结合此前日志判断。若 launcher 也被杀死，退出记录可能缺失。

应用日志还可能写入 `logs/root.log` 和各 APP 日志；服务日志为空时也应检查这些文件及系统日志：

```bash
tail -n 100 logs/apscheduler.log
tail -n 100 logs/db_worker.log
sudo journalctl -k --since today --no-pager | grep -Ei 'oom|out of memory|killed process|segfault'
sudo journalctl -u systemd-logind --since today --no-pager
```
