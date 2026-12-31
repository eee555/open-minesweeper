# General 自定义比赛

General 保存主办方提交的成绩并发放积分，不从录像自动计分。操作规则和 JSON 示例见[自定义比赛指南](../../../../vitepress_doc/zh/guide/general-tournament.md)，接口契约由 Ninja 自动生成。

## 配置与数据

- 权限统一在 API 层；管理员负责审核、积分预算和取消，不因管理员身份获得主办方的成绩录入或删除报名权限。
- 名称、描述、赛程、报名形式、个人时长、live_update、allow_arbiter 仅 PENDING 可改；row_type 在 PENDING/NORMAL 可改。列标题、顺序及类型变化保留既有单元格，不转换类型；成绩保存和颁奖前按当前列定义校验。
- 主办方管理分为元数据、结果展示、手动参赛者三个 tab。申请和元数据保存不接受 row_type，新比赛的列定义默认为空。结果展示将列和成绩合并为一个草稿，通过弹窗编辑；参赛者身份与计算积分只读。导入 JSON 必须包含 `{tournament_id, row_type: [{key, label, type}], results: [...]}`。修改 key 会迁移当前草稿中对应的单元格；类型变化保留值并按新类型校验。
- 整体保存先在列定义有变化时调用独立 columns 接口，再串行逐行保存成绩；列未变不 POST columns。各请求独立提交，失败暂停，不回滚此前成功的步骤。columns 不携带或改写元数据，也不读写参赛者 row_data，不清空当前草稿。删除列仅由前端清理当前草稿中的对应单元格，改 key 也仅迁移当前草稿数据；后端不执行删列清理或全局改键迁移。只有后续经普通 results 接口实际提交的行，才完整替换其 rank、rank_score、row_data；未提交的参赛者记录保持不变，包括导入文件未包含的参赛者。
- 比赛名称、描述的全部语言文本合并为一份 JSON，成绩列 label 去重后在列保存时单独整体送审，通过 `utils.verify_general_text` 后才落库；该公共函数调用 `utils.verify_text` 完成审查。更新时跳过已存在的相同文本，每次元数据或列保存至多送审一份 JSON。新建站外选手的 display_name 单独审查，重复补建不复审。只有超过[百度单次 20000 字节限制](https://cloud.baidu.com/doc/ANTIPORN/s/Rk3h6xb3i)的内容才分段，按 UTF-8 边界切分并保留 64 字符重叠。拒绝返回 `censorship/illegal`（400），服务异常返回 `censorship/unknown`（503），均不保存。row_data 中的字符串及复合单元格 text 不审查，结果保存、取数及颁奖也不补审。
- row_type 保存有序 `{key, label, type}` 数组，row_data 按 key 存字典。成绩请求完整替换一行的 rank、rank_score、row_data，不创建报名、不发积分。未提交者为 rank=null、rank_score=0。
- 元数据/申请的实际 HTTP body 上限为 256 KiB，列定义和成绩为 16 KiB，计入空白和转义；不能用重新序列化后的大小替代。字符限制按 Unicode 码点，校验见 `utils.py` 和前端 `utils/generalTournament.ts`。
- allow_arbiter 默认 False，关闭时禁止本场 Arbiter 注册及 AVF checkin/回填，不禁止普通 AVF 上传。General 共用 _token 不进入公开比赛 data；所有参赛标识在个人 start_time 前隐藏。

报名与补建复用通用创建信号：站内创建 TournamentUser、事务内回填既有录像、提交后同步 checkin 缓存；站外不进用户缓存、不回填无主录像。回填不改成绩或 ongoing_tournament。FINISHED 只是由 end_time 推导的 NORMAL 阶段，不自动颁奖或公开。

站内以 user_id 定位，display_name 在数据库为 NULL、API 为空字符串；站外以本场唯一 display_name 定位，API 的 user_id 为 0。父表普通 `(tournament, display_name)` 唯一约束使用大小写敏感排序规则，保留 `(tournament, user)` 约束。账号删除时保留 General 记录和成绩，按本场全部报名查重生成注销名，提交后清理旧用户缓存。结构迁移沿用服务器通过 Django 自动生成的方式。

## 积分与任务恢复

rank_score 是原始分，不是实际积分。全场原始分总和 S>0 时，实际目标积分为 `(weight * rank_score + S - 1) // S`；S=0、预算或原始分为零时为 0。分母包含最终保留的站外选手，站外占份额但不入账。逐人向上取整，接受实际发放总和超过 weight，不补尾差；空比赛和全零分仍允许颁奖。

主办方确认后，首次颁奖任务最早在一小时后执行，在同一数据库事务中完整发分并切换 AWARDED，只使用数据库已保存成绩。READY/RUNNING 期间冻结主办方写操作，读取不受影响。task 仅指当前颁奖任务：核心事务失败仍为 NORMAL，必须由主办方重新确认，通用任务重启不能绕过确认；核心提交后失败，允许幂等重跑缓存及公开收尾，不重复发分或通知。

AWARDED 后改预算时，API 只入队目标 weight。单 worker 锁比赛行重新读取旧 weight，仅在内存保留旧值，按新旧目标实际积分之差更新 TournamentUser 并保存新 weight，同事务提交；不增加 applied_weight 或逐人实际积分字段。失败一起回滚，提交后再同步 zset。

改预算任务按实际执行顺序生效；重启旧目标就是再次提交该旧目标，可覆盖后来生效的目标。每次重读当前 weight 计算差额，同权重重跑差额为零，不增加版本或过时目标拒绝机制。单纯缓存恢复应按当前数据库重建，不重启旧目标冒充缓存修复。

general_total 仅累计实际积分，加入总榜及独立 zset，不设 General best 或独立排行页。refresh_tournament_user_stats 按 AWARDED 的有效 weight 和整场原始分重建 total，不直接 SUM 原始 rank_score、不修改 score_current。refresh_tournament_scores 不支持 General。维护级联删除需用删除前完整分母计算实际撤分；正常 NORMAL 删除不撤回未发放的原始分。

## 并发与运维

配置、报名、成绩、审核、颁奖和预算修改在比赛行锁内复核状态。上传、报名和回填不再获取比赛准入锁，也不使用 Redis 暂停键。General 删除与其他赛种重置均要求个人 end_time 已过满五分钟且没有任意本场录像；删除事务内重新检查条件。General 仍仅主办方可删、仅 NORMAL 且没有等待或运行中的颁奖任务可删。

checkin 继续按 upload_time 匹配缓存窗口；当前时间已超过该个人窗口的历史导入可关联比赛，但不会因此隐藏录像，同时命中其他未结束个人窗口时仍隐藏。比赛取消立即写 CANCELLED，提交后移除比赛及报名缓存，公开任务延迟一小时查询关联，覆盖此前已匹配、稍后才提交的录像。五分钟重置缓冲及一小时颁奖/取消缓冲不是严格排空保证；异常超长事务及与重置同时发生的历史时间导入仍需人工处理。

缓存结构、数据流及缓冲边界统一见[缓存开发文档](../../../../vitepress_doc/zh/guide/development/cache.md)，回填及账号删除链路见[信号开发文档](../../../../vitepress_doc/zh/guide/development/signals.md)。[比赛 TODO](../README.md)只跟踪待部署及验收事项，不记录开发期测试或迁移排查历史。
