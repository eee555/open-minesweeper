# 效率排行榜

独立的 Django app `effranking` 承载标准 Thrp、弱可猜 Thrp、NF IOE、TPE、Path 五个大榜，提供个人纪录查询、增量刷新、管理员修复和全量重建。

## Thrp 规则

### 录像准入

- 只接收 `level` 为 `b`、`i`、`e` 的录像。
- `mode = STD`，`state = OFFICIAL`，`ongoing_tournament = False`。
- 不设最低 3BV 门槛，不沿用竞速榜的 3BV 限制。
- 原有 `b/i/e/sum` 不区分普通/NF，另设独立的高级 NF 小榜 `e_nf`。

### 个人纪录

使用已有的持久化派生字段：

```text
ce = left_ce + right_ce + double_ce
thrp = bv / ce
```

普通三级别各取个人最高 Thrp；Thrp 相同时，取上传时间更早的录像。用时不参与选优。成绩和上传时间均完全相同的录像无需额外业务区分，数据库查询可以追加 `id`，使结果稳定。

不同用户在四个小榜上同分时，同样优先上传更早的成绩。单项使用所选录像的 `upload_time`；sum 使用三个现有单项纪录中最晚的 `upload_time`，表示该成绩组合的达成时间，缺项不参与时间计算。不能直接使用 Redis 默认 member 顺序作为这一层 tie-breaker。

小榜分别为：

| 标识 | 含义 | 排序方向 |
| --- | --- | --- |
| `b` | 初级个人最佳 Thrp | 越大越好 |
| `i` | 中级个人最佳 Thrp | 越大越好 |
| `e` | 高级个人最佳 Thrp | 越大越好 |
| `sum` | `b + i + e` | 越大越好 |
| `e_nf` | 高级 NF 最佳 Thrp；达到 1 后按达成局数 | 越大越好 |

缺失单项在 sum 中按 0 计算。用户至少有一项合格纪录才进入 sum；单项榜仅包含实际拥有该项纪录的用户，不要求四个小榜的成员完全一致。

### 高级 NF

`e_nf` 只接收上述准入条件下的高级 `flag = 0` 录像，与原有四项仅共用个人纪录 hash。Thrp 的数学上限为 1：未达到 1 时比较个人最佳原始 Thrp；达到 1 后比较所有合格满分录像的局数，相同 BV 的多条录像分别计数。同分直接按 Redis member 顺序，不再编码上传时间。

该项只保存 `value` 和 `video_ids`：达到 1 时缓存全部合格满分录像的 id，按 id 升序排列；未满分时只保存最佳一局的 id。局数直接取列表长度，不重复保存计数、代表录像或上传时间。`e_nf` 不参与 sum。

## 弱可猜 Thrp

`thrp_rkc` 仅接收 `Mode.RKC（10）`，其余准入、个人选优、普通四项编码和 sum 规则与标准 Thrp 相同。普通四项包含 NF 录像，但不设 `e_nf`，也不维护满分局列表。通过标准 `thrp` 模块的模式参数复用选优、补位和批量准备，不复制算法。

- 独立缓存为 `effranking:thrp_rkc:records` 与 `effranking:thrp_rkc:{b/i/e/sum}`，共五个 key。hash 只保存 `b/i/e`，不加入空的 `e_nf`。
- 单录像按旧、新模式选择相关榜，`STD ↔ RKC` 同时处理退出和加入；仅 RKC 录像变动不无条件读取标准 Thrp。只有标准路径重建高级 NF 列表，纯 flag 变化不影响弱可猜榜。
- API 位于 `/api/effranking/thrp_rkc`，包含排行、个人和管理员单项修复；只允许 `b/i/e/sum`，默认 sum，`e_nf` 返回 422。权限和事务约定与标准榜一致。
- 新闻沿用普通 Thrp 的两档门槛及附加 sum 规则，使用 `thrp_rkc:*` field；不存在高级 NF 满分达成新闻。

首版沿用现有索引，尚无代表性 RKC 候选规模的补位或批量查询测量；不能假设增加模式筛选后执行计划与标准榜相同。后续确有瓶颈时再评估联合索引。`thrp_rkc/tests.py` 使用真实弱可猜 EVF 覆盖上传、入榜隔离和冻结移除；单份样本只验证功能，不作为性能依据。

## Thrp 缓存结构

### 事实来源

- `VideoModel` 是唯一事实来源，直接使用 `thrp`，不新增重复的录像字段。
- 不维护个人纪录数据库模型，个人纪录和排行均保存在 Redis，可通过录像库重建。
- 缺失点击统计等情况可能使 `thrp` 为 `NULL`。只吸收可排序、可序列化的有限数值，不把缺失值或除零结果作为有效纪录。
- hash 保存数据库原始取值，不因排序编码而转换个人纪录。单项 Thrp 的数学上界为 3.4，sum 的数学上界为 10.2，统一按 10.2 预留编码容量；这不是人为设置的准入上限，不因此增加数值过滤或截断逻辑。

### 一个 hash、五个 zset

| Key | 类型 | 内容 |
| --- | --- | --- |
| `effranking:thrp:records` | hash | field 为用户 id，value 为该用户的完整纪录 JSON |
| `effranking:thrp:b` | zset | 初级排序索引 |
| `effranking:thrp:i` | zset | 中级排序索引 |
| `effranking:thrp:e` | zset | 高级排序索引 |
| `effranking:thrp:sum` | zset | 总和排序索引 |
| `effranking:thrp:e_nf` | zset | 独立的高级 NF 排序索引 |

hash 的 JSON 结构为：

```json
{
  "b": {"value": 1.25, "video_id": 123, "upload_time": "2026-10-19T12:00:00Z"},
  "i": null,
  "e": null,
  "e_nf": {"value": 1, "video_ids": [456, 457, 458]}
}
```

录像 id 均指 `VideoModel.id`，不是 `VideoModel.video_id`。普通单项上传时间保留原始精度，用于个人选优。sum 的数值和达成时间都由三个单项计算，不在 hash 中重复存储；缺项使用 `null`，不能仅根据数值判断有无纪录。

zset 的 member 仍直接使用用户 id。原有四个小榜共用同一个 score 编码函数，在 score 中编码分值和上传时间，统一升序读取：

```text
value = 单项原始 thrp，或三个单项原始值之和
upload_time = 单项录像上传时间，或 sum 的达成时间
units = floor(value * 1000000 + 0.5)
upload = floor(upload_time 的 Unix UTC 秒数 / 60)
T = 2**29
score = -units * T + upload
```

要求 `0 <= upload < T`，并验证四个小榜编码范围内的整数均能由 Redis double 精确表示。这样高分优先，同分时早上传或早达成优先，不需要查找或移除旧的复合 member。只有量化分值和编码时间都相同时，才使用 Redis 默认 member 顺序。

sum 先用 hash 中三个原始成绩求和、缺项按 0，再调用同一编码函数，不能先量化三个单项再求和。sum 的达成时间取现有单项的完整上传时间最大值后统一转换为分钟数，不额外保存组合时间或引入独立编码规则。

zset 仅提供排名和排名段的用户索引；展示、个人比较和求和均使用 hash 中的原始纪录，不从 score 还原数据。

高级 NF 独立使用 `score = -value`（`value < 1`）或 `score = -len(video_ids)`（`value = 1`），同样升序读取，不使用原有四项的分值/时间编码。

### 精度与容量

- 单项 Thrp 与 sum 的排序值均保留六位小数，上传或达成时间精确到分钟。只为简化排序索引而量化，不保证所有不同原始成绩均能区分；个人最佳录像始终按原始值和完整上传时间比较。
- 使用 `T = 2**29`，时间为 Unix epoch 起的 UTC 分钟数，可覆盖约 1021 年。按 sum 的数学上界 10.2，整数分值最大为 10200000，`10200000 * 2**29 = 5476083302400000 < 2**53`，四个小榜的整数编码均能精确表示。
- `2**29` 是统一精度和容量上界下可用的最大 2 的幂次时间因子；改用 `2**30` 会超出 double 的连续精确整数范围。仍须保证 `0 <= upload < T`。
- 单项 Thrp 不可能超过数学上界 3.4，sum 不可能超过 10.2，无需设计数值超限处理。

### 读写与一致性

- 复用项目的 `django_redis` 连接配置、pipeline 和 `transaction.on_commit`。
- 各大榜自行处理选优和补位，缓存层只负责基础读写，不引入通用的业务 `transform` 管线。
- 一次事件先批量读取所需纪录，再判断变化，最后用一个事务 pipeline 写入 hash 和变化的 zset。
- 原有单项纪录变化时只检查该单项及关联 sum，不重写其他不相关的小榜。比较完整的新旧 score，决定是否写 zset；仅上传时间变化也可能改变 sum 的达成时间，因此仍需检查关联 sum。高级 NF 独立比较其 score。仅录像 id 改变、score 未变时只更新 hash。
- 最后一项纪录失效时删除该用户的 hash 项和对应 zset 成员。
- 不使用 WATCH、重试或新的全局锁。数据库提交和 Redis 更新不是跨库事务，并发读改写仍可能产生覆盖；管理员修复和全量重建作为恢复手段。
- 所有更新入口记录异常堆栈及已有的用户、录像、操作上下文，不静默吞错，也不为日志额外查询数据库。

## 录像更新链路

### 单录像创建、修改与删除

在 `effranking.signals` 监听 `VideoModel` 的保存和删除，复用 `videomanager` 的旧值捕获，不在 `VideoModel` 中加入排行业务。

Thrp 需要关注的字段：

```text
player_id, level, mode, state, ongoing_tournament,
bv, left_ce, right_ce, double_ce, upload_time
```

`right_ce` 是 Thrp 分母的组成项，`flag` 是高级 NF 的筛选条件。`timems`、`left/right/double` 本身不影响 Thrp，不因这些字段单独改变而刷新 Thrp；NF IOE 和 TPE 独立监控实际点击及用时，TPE 不因 NF 资格变化而刷新。

`videomanager.signals.CAPTURE_FIELDS` 捕获相关字段旧值。`thrp` 和 `ioe` 均为 GeneratedField，不把模型实例上可能过期的派生值作为更新依据；数据库提交后读取持久化的当前录像。

处理策略：

1. 新增或改善的合格录像直接与缓存中的对应单项比较，必要时替换并重算 sum。
2. 已持有纪录的录像变差、失去资格或被删除时，只为受影响的用户和级别查询最佳剩余录像。
3. `player/level` 改变时，旧分类按需补位，新分类尝试加入；`mode/state/ongoing_tournament` 改变时重新判断资格。
4. Thrp 补位按 `thrp DESC, upload_time ASC, id ASC`，NF IOE 按自己的分段 score 选优，TPE 按 `timems / ioe / 1000 ASC, id ASC`；不逐条加载用户的全部录像到 Python 中筛选。
5. 所有缓存副作用在 `transaction.on_commit` 后执行，事务回滚时不发布变更。
6. 旧/新分类涉及高级 NF 时，独立重查受影响用户的满分列表或最佳一局。任意满分录像变动都能影响排名，不能仅判断其是否保持普通高级纪录。

### 批量录像

`QuerySet.update`、`bulk_update` 不触发模型保存信号，因此必须提供独立的批量加入和移除 service，不能仅增加 receiver。

- 批量加入：按用户 id 分段，对 `(player_id, level)` 在数据库中分桶选优，与缓存纪录比较，再批量提交变化。
- 批量移除：从受影响用户的缓存中找出被这批录像保持的纪录，仅查询这些 `(player_id, level)` 的补位，不全量重建用户。
- 高级 NF：对同批受影响用户，用一个数据库窗口查询取全部合格满分录像或未满分时的最佳一局，重新构建 id 列表，避免重复加入或漏删。
- 传入固定录像 id 的 queryset；不能在修改 `state/ongoing_tournament` 后继续用依赖旧状态的过滤条件定位这批录像。
- 不对批量录像逐条调用单录像 service，不为效率榜强行合并其他 app 的不同排行查询。

接入现有业务入口：

| 入口 | 效率榜动作 |
| --- | --- |
| `identifier.services.bind_identifier` | OFFICIAL 状态更新后，批量吸收相关录像 |
| `identifier.services.unbind_identifier` | 状态降为 IDENTIFIER 后，批量移除影响并补位 |
| `tournament.services.reveal_videos_for_tournament` | 批量公开后，吸收新获得资格的录像 |
| 单录像公开、审核、刷新、删除 | 通过模型信号处理 |
| 本地快照初始化 | 建库完成后调用效率榜重建命令 |

后续新增绕过信号的批量写入时，也必须明确调用对应 service。

## 查询与维护接口

app 内使用 Ninja router，在项目 API 中挂载 `/api/effranking/`。接口路径不带结尾斜杠。

- 参数、响应 Schema 和装饰器说明由 Ninja API 文档生成。
- 分页使用左闭右开的 `start/end`。
- 所有查询只读取 Redis，不在请求中自动回源或重建。
- 排行的每个用户均返回所选大榜的完整 hash 纪录及 `player_id`，不按当前排序列裁剪；sum 由前端计算。
- 分页排名由前端使用 `start + index + 1` 显示，不为每行重复查询排名。
- 个人接口用 pipeline 一次读取 hash 和各小榜 ZRANK；无纪录时返回完整空项，排名为 `null`。
- 管理员重建单级别时查询数据库，重算关联 sum；重建合计时只根据缓存中的单项计算，不回源数据库。TPE 系列每个公式独立使用中高级两个单项，缺项时移除对应合计，例如修复 `i2` 只连带更新 `sum2`。
- 管理员重建 Thrp 的 `e_nf` 时独立查询最佳及满分局数，只修复该项，不改动普通高级纪录或 sum。
- 手动修复即使数值未变，也要修复目标排序索引。无录像可补位时清除对应单项。

## 维护

```bash
python manage.py rebuild_eff_ranks
python manage.py rebuild_eff_ranks --ranking-name thrp_rkc
python manage.py rebuild_eff_ranks --ranking-name nf_ioe
python manage.py rebuild_eff_ranks --ranking-name tpe
python manage.py rebuild_eff_ranks --ranking-name path
```

首次部署和缓存丢失后显式执行。两种 Thrp 复用 `thrp_idx` 及现有过滤索引；其他榜按用户、状态和级别缩小候选范围，并在数据库分桶选优，不新增数据库模型或索引迁移。执行时暂停相关写入。临时榜构建成功后原子替换对应大榜的正式 key（标准 Thrp 六个、弱可猜 Thrp 五个、NF IOE 五个、TPE 十个、Path 十三个），失败保留旧榜；不扫描 Redis keyspace。本地快照初始化重建五个大榜。

参数及暂停写入范围统一见[管理命令文档](../../../vitepress_doc/zh/guide/development/management-commands.md#rebuild-eff-ranks)。不提供自动回源、在线双写或定时重建。

## 首页新闻

单录像与批量加入路径由 `news.py` 产生候选，门槛与附加 sum 规则统一见[新闻 README](../news/README.md)。`field` 为 `{大榜}:{小榜}`，`old/new` 保留原始 `value`、`video_id`、一基 `rank`、`count`、`timems`，首次取得纪录时 `old=null`。`count` 区分高级 NF Thrp 满分局数，`timems` 区分 NF IOE 满分单项的用时改善。

旧名次在写入前读取，新名次加入同一写入 pipeline，关联 sum 和多条满分局的名次查询按玩家、小榜去重。快照与发布失败只记录日志，不影响排行榜写入；补位变差、批量移除、管理员修复和全量重建不发新闻。

## 代码组织

- 根目录 `signals.py` 和 `services.py` 协调录像事件与批量操作，`cache.py` 提供连接及 hash/zset 基础读写，`utils.py` 记录更新异常，`api.py` 聚合大榜路由，`news.py` 负责效率新闻的候选判定、名次读取与发布。
- `thrp/` 包含共用的计算、选优与补位、修复、重建，以及标准榜 API 和测试；`nf_services.py` 仅负责标准高级 NF 最佳及局数查询。`thrp_rkc/` 提供弱可猜缓存配置、API、维护适配与模式隔离测试；共有输出 Schema 在根 `schema.py`。
- `nf_ioe/`、`tpe/`、`path/` 独立处理各自选优和 score。五榜按各自字段变化决定是否处理，合并 Redis 读取和写入 pipeline，不合并业务判断；IOE 和 TPE 监控 `left/right/double/timems`，两种 Thrp 监控有效点击及上传时间，Path 监控 `path/cpath/epath`。
- 按玩家分段的公共工具为 `utils.querysets.player_batches`，不依赖其他大榜的业务模块。

## 前端接入

`EfficiencyRanking.vue` 提供五榜共用工具栏。两种 Thrp 复用 `ThrpRanking.vue`，与个人纪录共用 `ThrpRecordValue.vue`；`NFIOERanking.vue` 展示四项 NF IOE，`TPERanking.vue` 按中级、高级、总计三组展示九项 TPE 系列成绩，`PathRanking.vue` 按初级、中级、高级、总计四组展示十二项 Path。管理员修复支持五榜全部小榜。

URL 约定见[排行榜 README](../../../front_end/src/views/RankingView/README.md)，Thrp 与 NF IOE 在个人页的效率表中展示，见[个人主页 README](../../../front_end/src/views/UserView/README.md#效率纪录)。

## NF IOE

规则、分段 score 和 `{value, video_id, timems}` 缓存结构统一见 [NF IOE README](./nf_ioe/README.md)。查询位于 `/api/effranking/nf_ioe`，首次部署执行指定大榜的重建命令，纳入历史录像。

## Path

规则、缓存结构、按指标补位及不新增索引的测量依据统一见 [Path README](path/README.md)。查询位于 `/api/effranking/path`，首次部署执行指定大榜的重建命令，纳入历史录像。

## TPE

`TPE = time / ioe`、`TPE2 = time / ioe²`、`TPE3 = time / ioe³`，其中 `time = timems / 1000`，单位为秒，使用实际点击对应的 IOE，越小越好。每个公式独立选择中级与高级的个人最佳录像；STD、OFFICIAL、非隐藏比赛录像可入榜，包含 NF，不设 BV 门槛。IOE 必须为有限正数；零用时为有效的 0。每个合计必须对应公式的两个级别齐备，不补零。个人同分保留已有录像，重建追加 id 稳定选优；用户同分按 member 顺序。

一个 `effranking:tpe:records` hash 保存用户完整 `{i, i2, i3, e, e2, e3}`，每项为 `null` 或 `{value, video_id}`。九个 `effranking:tpe:{stat}` zset 对应 `i/i2/i3/e/e2/e3/sum/sum2/sum3`，直接使用未舍入的对应公式值为 score、用户 id 为 member，升序排列；不拼接上传时间，三个合计不重复保存在 hash。原始 `i/e/sum` 名称保留。

单录像同时比较三个公式，只重建该录像实际持有的失效纪录；批量加入用一次数据库查询中的三个独立窗口函数按 `(player_id, level)` 选优，避免重复读取相同候选。新增公式上线时暂停相关写入并执行 `rebuild_eff_ranks --ranking-name tpe`，重建完整 hash 和九个 zset；无需数据库迁移。

接口为 `/api/effranking/tpe/rank`、`/player/{id}` 和管理员 `POST /admin/rebuild_record`，均支持九个小榜，个人及排行查询始终返回六项完整纪录。个人页在 `PathCard.vue` 的效率表中展示 TPE、TPE2、TPE3，初级列留空，复用个人页缓存失效机制。前端统一显示三位小数，title 保留原始值；单项按对应 Time 色阶上色，三个合计不上色。

### 索引决策

当前不新增数据库字段或索引。2026-11-17 在本地 MySQL 8.4.11 上，用生产公开快照的 403,046 条录像实测，其中 180,385 条符合 TPE 准入，涉及 157 个用户。现有索引下，六组单用户补位样本的中位耗时为 1.7–25.8 毫秒；全部用户按每批 100 人窗口选优约 4.5 秒。正常新增/改善只比较缓存，读榜不查询录像库。

临时表对照显示，单列 TPE 索引可能诱导全局有序扫描，部分补位反而超过 2 秒。联合覆盖索引可将补位降到约 0.4–0.7 毫秒、全部用户选优降到约 0.72 秒，但尚未验证生成字段的迁移和写入成本，暂不采用。后续若批量更新确有延迟瓶颈，再重新评估。

以上是原始 TPE 的热缓存本地查询耗时，不能直接代表加入 TPE2/TPE3 后的批量耗时，也不是生产 API 延迟保证；快照省略 Pluck，亦非生产数据库的物理克隆。完整 SQL、执行计划和结果保留在本地 `.tmp/checks/tpe-index-20261117/`，不提交原始快照。
