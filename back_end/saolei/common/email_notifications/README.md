# 管理员邮件通知

通知类型和订阅位定义在 [userprofile/utils.py](../../userprofile/utils.py)，触发器在 `signals.py`，后台发送在 `tasks.py`。

## 偏好与收件人

`UserProfile.email_notification_mask` 是默认 0 的 32 位订阅字段；已分配位不复用，用完后增加字段。接口传非负整数，按类型合并修改，保留未指定的高位。`language` 支持 `zh-cn`、`en`、`es`，默认英文，独立于网站界面语言。

偏好随本人登录及资料响应返回，个人主页设置直接读取登录态。`PATCH /api/userprofile/email-notifications` 接受 `changes`、`language` 或两者一起保存，省略的偏好保持原值；不接受目标用户 ID，也不向公开资料返回偏好。

保存偏好不限制管理员身份；前端向管理员显示通知类型。worker 发信时检查当前用户是否活跃、具有管理员身份、非纪念账号、已订阅且有可用邮箱，排除空邮箱和 `@accounts.invalid`。

## 事件与正文

| 事件 | 触发条件 | 邮件详情 |
| --- | --- | --- |
| 作品待审核 | 新作品为 `PENDING` | 投稿人、标题、类型、来源编号、语言、发布及投稿时间 |
| 录像冻结 | 创建即为 `FROZEN` 或实际转入该状态 | 用户、难度、模式、用时、3BV、软件、标识、上传时间、录像链接及冻结原因 |
| 录像需要审核 | 创建即为 `PLAIN` 或实际转入该状态 | 同上，不含冻结原因 |
| 账号关联申请 | 新建未验证申请 | 申请人、平台名称、目标账号 |
| 新标识未通过审核 | 新建 `safe=False` 标识 | 标识原文及已有关联用户；未关联时不推断提交者 |

用户信息包含编号、用户名、公开姓名及主页链接，遵守姓名隐藏设置。时间标注 UTC。每封最多展示前 20 项详情，保留完整待办数量并提示到后台查看其余内容。暂无标题、语言或 3BV 时显示占位。

邮件使用 `EmailMultiAlternatives`，同一语言的纯文本与 HTML 共用详情数据，HTML 自动转义用户内容。模板保留后台待办与本人通知设置链接。用户内容保持原文，不自动翻译。

## 后台执行与额度

业务提交后，`transaction.on_commit(..., robust=True)` 只向现有 Django Tasks 数据库队列入队；回滚不入队。独立 worker 复查对象状态、收件资格与当前语言，批量联表读取详情，再占额并发送。请求不构造邮件或等待 SMTP；详情渲染不逐对象或逐收件人查库，也不读取录像文件或请求外站。

通知只尝试一次，入队或发送失败记录日志后放弃，一个收件人失败不阻断其他人。`EMAIL_SKIP` 或 `E2E_TEST` 为真时不入队、不发送。

`EMAIL_DAILY_LIMIT=2000` 由通知和验证码共用。`EmailSentQuota` 只保存当前日期与占额数，按 `EMAIL_QUOTA_TIME_ZONE`（默认 `Asia/Shanghai`）跨日原地重置，失败不退额。首次启用时需同步供应商当日已用量，后续重启不清零；初始化见[开发文档](../../../../vitepress_doc/zh/guide/development/management-commands.md#数据库迁移)。`EMAIL_WEBSITE_URL` 默认 `https://openms.top`，用于生成网站链接。

## Django 原生本地化

英文是源文案，中、西文维护在 `common/locale/zh_Hans` 和 `common/locale/es` 的 `.po` 文件中。`messages.py` 维护枚举对应的 `gettext_lazy` 源字符串；字段使用 `gettext`，模板使用 `translate`，数量提示使用 `ngettext`。

邮件在 `translation.override` 内完成主题与正文渲染，现有 `zh-cn` 偏好映射为 `zh-hans`。离开上下文前将内容转为普通字符串，结束或异常后恢复调用方语言。

开发和部署需安装完整 GNU gettext；提取、编译和提交规则统一见[翻译目录维护](../../../../vitepress_doc/zh/guide/development/management-commands.md#邮件翻译目录)。CI 在测试前编译，生产 `start.sh` 在启动 Web 和 worker 前编译，编译失败停止启动；更新译文后需重启 worker。
