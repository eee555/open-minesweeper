# 邮件通知

通知类型和订阅位定义在 [userprofile/utils.py](../../userprofile/utils.py)，触发器在 `signals.py`，后台发送在 `tasks.py`。

## 偏好与收件人

`UserProfile.email_notification_mask` 是默认 0 的 32 位订阅字段；已分配位不复用，用完后增加字段。接口传非负整数，按类型合并修改，保留未指定的高位。`language` 支持 `zh-cn`、`en`、`es`，默认英文，独立于网站界面语言。

偏好随本人登录及资料响应返回，个人主页设置直接读取登录态。`PATCH /api/userprofile/email-notifications` 接受 `changes`、`language` 或两者一起保存，省略的偏好保持原值；不接受目标用户 ID，也不向公开资料返回偏好。

保存偏好不限制管理员身份；前端向所有用户显示个人通知，管理员额外显示管理通知。worker 发信时检查当前用户是否活跃、非纪念账号、已订阅且有可用邮箱，排除空邮箱和 `@accounts.invalid`。管理通知额外要求当前管理员身份；个人通知只发给对应的本人，管理员也可订阅自己的个人通知。

## 事件与正文

### 个人通知

| 类型 / 订阅位 | 触发条件 | 邮件详情 |
| --- | --- | --- |
| `user_media_verified` / 32 | 作品审核从 `PENDING` 通过 | 用户、作品标题、类型、来源编号、语言、发布及投稿时间 |
| `user_media_rejected` / 64 | 作品审核从 `PENDING` 拒绝 | 同上，另含拒绝原因；未填写时明确提示 |
| `user_video_frozen` / 128 | 创建即为 `FROZEN` 或实际转入该状态 | 用户、难度、模式、审核状态、用时、3BV、软件、标识、上传时间、录像链接及冻结原因 |
| `user_video_unfrozen` / 256 | 实际从 `FROZEN` 转出 | 同上，不含已清除的冻结原因；解冻不等于审核通过，显示当前状态 |
| `user_tournament_awarded` / 512 | 参加的比赛实际进入 `AWARDED` | 用户、比赛名称、起止时间、当前名次和比赛链接；不承诺积分已发放 |
| `user_player_verified` / 1024 | 每次新增指向本人的认证关系 | 本人和认证人的基础信息及主页链接 |
| `user_account_linked` / 2048 | 人工或自动关联实际成功 | 本人、平台名称、目标账号 |
| `user_tournament_approved` / 16384 | 主办的比赛审核实际转入 `NORMAL` | 主办方、比赛名称、起止时间和比赛链接 |
| `user_tournament_cancelled` / 32768 | 主办的比赛实际转入 `CANCELLED`，包括申请被拒 | 同上 |

认证关系按新增关系通知：已经认证过的用户获得其他玩家认证仍会收到通知，同一关系重复提交不通知。站长批量新增关系也通知；只修改 `verified` 状态不通知。账号关联成功重复回调不通知。

比赛结果通知覆盖金羊杯、小金羊杯、竞速打卡赛、效率打卡赛和 General 的结算入口，使用父表比赛 ID；只向仍在参赛者列表中的用户发送。过审与取消通知另按当前 `host_id` 发给主办方，不要求主办方报名，也不发给普通参赛者。个人通知任务按归属分组，不混入其他用户的作品、录像、关联或认证详情。

### 管理通知

| 事件 | 触发条件 | 邮件详情 |
| --- | --- | --- |
| 作品待审核 | 新作品为 `PENDING` | 投稿人、标题、类型、来源编号、语言、发布及投稿时间 |
| 录像冻结 | 创建即为 `FROZEN` 或实际转入该状态 | 用户、难度、模式、用时、3BV、软件、标识、上传时间、录像链接及冻结原因 |
| 录像需要审核 | 创建即为 `PLAIN` 或实际转入该状态 | 同上，不含冻结原因 |
| 账号关联申请 | 新建未验证申请 | 申请人、平台名称、目标账号 |
| 新标识未通过审核 | 新建 `safe=False` 标识 | 标识原文及已有关联用户；未关联时不推断提交者 |
| `staff_tournament_review` / 4096 | 金羊杯、小金羊杯或 General 新建 `PENDING` 申请 | 主办方、比赛名称、起止时间和比赛管理链接 |
| `staff_tournament_cancelled` / 8192 | 比赛实际取消，包括申请被拒 | 同上 |

四个比赛开关独立、默认关闭，沿用已有订阅字段，不复用旧位。两种打卡赛由管理员直接创建，内部短暂的 `PENDING` 不作为新申请通知。取消状态落库时入队通知，不等待一小时后的录像公开任务。

用户信息包含编号、用户名、公开姓名及主页链接，认证人也遵守姓名隐藏设置。时间标注 UTC。每封最多展示前 20 项详情，保留完整对象数量并提示到网站查看其余内容。暂无标题、语言或 3BV 时显示占位。

邮件使用 `EmailMultiAlternatives`，同一语言的纯文本与 HTML 共用详情数据，HTML 自动转义用户内容。管理通知链接后台待办，个人通知链接对应作品页、录像页、比赛页或个人页；所有邮件均有本人通知设置链接。用户内容保持原文，不自动翻译。个人与管理员邮件的中英文示例见 [EXAMPLES.md](./EXAMPLES.md)。

## 后台执行与额度

业务提交后，`transaction.on_commit(..., robust=True)` 只向现有 Django Tasks 数据库队列入队；回滚不入队。作品审核、关联成功、认证关系新增和比赛结算由各自 APP 的业务事件通过 `send_robust` 通知 `common`，不为通知新增请求内查询。独立 worker 复查对象状态、收件资格与当前语言，批量联表读取详情，再占额并发送。请求不构造邮件或等待 SMTP；详情渲染不逐对象或逐收件人查库，也不读取录像文件或请求外站。任务执行前对象被删除、结果已撤销或认证关系已删除时跳过；这是当前状态通知，不保留事件历史或补发记录。

新比赛申请复用三个子类的 `post_save(created=True)`；审核和取消入口在成功写入状态后发布 `tournament_state_changed`，不为比较旧状态新增查询。重复审核、被业务约束拒绝的取消和普通配置保存不通知；打卡赛旧 `/weekly/set` 状态入口也发布事件。worker 复查申请仍为 `PENDING`、过审比赛仍为 `NORMAL`、取消比赛仍为 `CANCELLED`；已删对象、主办方不存在或不再订阅时跳过。比赛详情批量 `select_subclasses()` 并预取主办方；渲染三种语言不再查库，General 的 `zh-cn` 名称与预设比赛的 `zh` 名称均兼容。

通知只尝试一次，入队或发送失败记录日志后放弃，一个收件人失败不阻断其他人。`EMAIL_SKIP` 或 `E2E_TEST` 为真时不入队、不发送。

`EMAIL_DAILY_LIMIT=2000` 由通知和验证码共用。`EmailSentQuota` 只保存当前日期与占额数，按 `EMAIL_QUOTA_TIME_ZONE`（默认 `Asia/Shanghai`）跨日原地重置，失败不退额。首次启用时需同步供应商当日已用量，后续重启不清零；初始化见[开发文档](../../../../vitepress_doc/zh/guide/development/management-commands.md#数据库迁移)。`EMAIL_WEBSITE_URL` 默认 `https://openms.top`，用于生成网站链接。

## Django 原生本地化

英文是源文案，中、西文维护在 `common/locale/zh_Hans` 和 `common/locale/es` 的 `.po` 文件中。`messages.py` 维护枚举对应的 `gettext_lazy` 源字符串；字段使用 `gettext`，模板使用 `translate`，数量提示使用 `ngettext`。

邮件在 `translation.override` 内完成主题与正文渲染，现有 `zh-cn` 偏好映射为 `zh-hans`。离开上下文前将内容转为普通字符串，结束或异常后恢复调用方语言。

开发和部署需安装完整 GNU gettext；提取、编译和提交规则统一见[翻译目录维护](../../../../vitepress_doc/zh/guide/development/management-commands.md#邮件翻译目录)。CI 在测试前编译，生产 `start.sh` 在启动 Web 和 worker 前编译，编译失败停止启动；更新译文后需重启 worker。
