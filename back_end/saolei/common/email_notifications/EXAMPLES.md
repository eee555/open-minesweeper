# 邮件通知示例 / Notification email examples

以下示例由实际 `NotificationEmail` 模板与 Django 翻译目录渲染，全部使用虚构数据和 `example.com` 链接。实际邮件包含同一语言的纯文本与 HTML；此处展示主题及完整纯文本正文。作品标题、拒绝原因、冻结原因和姓名保留原文，示例中刻意使用双语内容。

These examples were rendered using the actual `NotificationEmail` templates and Django catalogs, with fictional data and `example.com` links. Each email includes plain text and HTML in the selected language. Subjects and full plain text bodies are shown below. User content is kept as entered; some fictional content is deliberately bilingual.

通知开关位于个人主页的设置 tab，各项独立订阅，默认关闭；邮件语言默认英文，可选中文、英文或西班牙语。详细触发条件见 [README.md](./README.md)。每条新增认证关系都会通知，重复提交同一关系不通知。解冻邮件显示当前录像状态；比赛进入 `AWARDED` 时通知参赛者，不代表积分已经发放。

Manage subscriptions in your profile’s Settings tab; all are off by default. See [README.md](./README.md) for event conditions. The default email language is English, with Chinese and Spanish also available. Each new player verification relationship triggers a notification; resubmitting an existing relationship does not. Unfreezing reports the current replay status. Result notifications are sent to participants when the tournament enters `AWARDED` and do not confirm that ranking points have been distributed.

比赛管理员通知示例的收件人为 Casey（#7），正文中的 Alex（#42）为比赛主办方。主办方过审与取消通知发给 Alex，不要求其报名参赛。取消通知也覆盖申请被拒。

Staff tournament examples are addressed to Casey (#7); Alex (#42) in the body is the tournament host. Approval and cancellation notices go to Alex without requiring tournament registration. Cancellation notices also cover rejected applications.

## 1. 作品通过 / Work approved

类型 / Type: `user_media_verified`

### 中文

主题: 你的作品已通过审核

```text
你的作品已通过审核
你提交的作品已通过审核，现已在网站展示。


用户: Alex (#42) (https://example.com/#/player/42)
公开姓名: 示例玩家 / Alex Example
作品标题: 高级无猜教程 / Expert no-guess tutorial
作品类型: Bilibili 视频
来源编号: BV1Example
作品语言: 英语
发布时间: 2026-12-01 10:00:00 UTC
投稿时间: 2026-12-02 12:30:00 UTC

查看详情: https://example.com/#/player/42/works
邮件通知设置: https://example.com/#/player/42/settings
```

### English

Subject: Your creation was approved

```text
Your creation was approved
Your submitted creation passed review and is now displayed on the website.


User: Alex (#42) (https://example.com/#/player/42)
Public name: 示例玩家 / Alex Example
Creation title: 高级无猜教程 / Expert no-guess tutorial
Creation type: Bilibili video
Source ID: BV1Example
Content language: English
Published at: 2026-12-01 10:00:00 UTC
Submitted at: 2026-12-02 12:30:00 UTC

View details: https://example.com/#/player/42/works
Email notification settings: https://example.com/#/player/42/settings
```

## 2. 作品被拒 / Work rejected

类型 / Type: `user_media_rejected`

### 中文

主题: 你的作品未通过审核

```text
你的作品未通过审核
你提交的作品未通过审核，原因见下方。


用户: Alex (#42) (https://example.com/#/player/42)
公开姓名: 示例玩家 / Alex Example
作品标题: 高级无猜教程 / Expert no-guess tutorial
作品类型: Bilibili 视频
来源编号: BV2Example
作品语言: 英语
发布时间: 2026-12-01 10:00:00 UTC
投稿时间: 2026-12-02 12:30:00 UTC
拒绝原因: 来源链接无法访问 / The source link is inaccessible.

查看详情: https://example.com/#/player/42/works
邮件通知设置: https://example.com/#/player/42/settings
```

### English

Subject: Your creation was rejected

```text
Your creation was rejected
Your submitted creation did not pass review. See the reason below.


User: Alex (#42) (https://example.com/#/player/42)
Public name: 示例玩家 / Alex Example
Creation title: 高级无猜教程 / Expert no-guess tutorial
Creation type: Bilibili video
Source ID: BV2Example
Content language: English
Published at: 2026-12-01 10:00:00 UTC
Submitted at: 2026-12-02 12:30:00 UTC
Rejection reason: 来源链接无法访问 / The source link is inaccessible.

View details: https://example.com/#/player/42/works
Email notification settings: https://example.com/#/player/42/settings
```

## 3. 录像冻结 / Replay frozen

类型 / Type: `user_video_frozen`

### 中文

主题: 你的录像已冻结

```text
你的录像已冻结
你的录像已被冻结，录像详情和冻结原因见下方。


用户: Alex (#42) (https://example.com/#/player/42)
公开姓名: 示例玩家 / Alex Example
难度: 高级
模式: 标准
录像状态: 已冻结
用时: 54.321 s
3BV: 150
录像软件: Viennasweeper 0.6.1
标识文本: AlexExample
上传时间: 2026-12-02 12:30:00 UTC
冻结原因: 标识与账号不匹配 / Identifier does not match the account.
查看录像: #701 (https://example.com/#/video/701)

查看详情: https://example.com/#/video/701
邮件通知设置: https://example.com/#/player/42/settings
```

### English

Subject: Your replay was frozen

```text
Your replay was frozen
Your replay was frozen. See its details and the freeze reason below.


User: Alex (#42) (https://example.com/#/player/42)
Public name: 示例玩家 / Alex Example
Level: Expert
Mode: Standard
Replay status: Frozen
Time: 54.321 s
3BV: 150
Replay software: Viennasweeper 0.6.1
Identifier text: AlexExample
Uploaded at: 2026-12-02 12:30:00 UTC
Freeze reason: 标识与账号不匹配 / Identifier does not match the account.
View replay: #701 (https://example.com/#/video/701)

View details: https://example.com/#/video/701
Email notification settings: https://example.com/#/player/42/settings
```

## 4. 录像解冻 / Replay unfrozen

类型 / Type: `user_video_unfrozen`

### 中文

主题: 你的录像已解冻

```text
你的录像已解冻
你的录像已解除冻结，当前审核状态见下方。


用户: Alex (#42) (https://example.com/#/player/42)
公开姓名: 示例玩家 / Alex Example
难度: 高级
模式: 标准
录像状态: 标识不匹配
用时: 54.321 s
3BV: 150
录像软件: Viennasweeper 0.6.1
标识文本: AlexExample
上传时间: 2026-12-02 12:30:00 UTC
查看录像: #702 (https://example.com/#/video/702)

查看详情: https://example.com/#/video/702
邮件通知设置: https://example.com/#/player/42/settings
```

### English

Subject: Your replay was unfrozen

```text
Your replay was unfrozen
Your replay is no longer frozen. Its current review status is shown below.


User: Alex (#42) (https://example.com/#/player/42)
Public name: 示例玩家 / Alex Example
Level: Expert
Mode: Standard
Replay status: Identifier mismatch
Time: 54.321 s
3BV: 150
Replay software: Viennasweeper 0.6.1
Identifier text: AlexExample
Uploaded at: 2026-12-02 12:30:00 UTC
View replay: #702 (https://example.com/#/video/702)

View details: https://example.com/#/video/702
Email notification settings: https://example.com/#/player/42/settings
```

## 5. 比赛进入 AWARDED / Tournament results

类型 / Type: `user_tournament_awarded`

### 中文

主题: 你参加的比赛已公布结果

```text
你参加的比赛已公布结果
你参加的比赛已公布结果，请前往比赛页面查看详情。


用户: Alex (#42) (https://example.com/#/player/42)
公开姓名: 示例玩家 / Alex Example
比赛: 第12届金羊杯 (https://example.com/#/tournament/90)
开始时间: 2026-12-01 10:00:00 UTC
结束时间: 2026-12-08 10:00:00 UTC
你的名次: 3

查看详情: https://example.com/#/tournament/90
邮件通知设置: https://example.com/#/player/42/settings
```

### English

Subject: Your tournament results are available

```text
Your tournament results are available
Results for a tournament you participated in are now available. Visit the tournament page for details.


User: Alex (#42) (https://example.com/#/player/42)
Public name: 示例玩家 / Alex Example
Tournament: GSC#12 (https://example.com/#/tournament/90)
Starts at: 2026-12-01 10:00:00 UTC
Ends at: 2026-12-08 10:00:00 UTC
Your rank: 3

View details: https://example.com/#/tournament/90
Email notification settings: https://example.com/#/player/42/settings
```

## 6. 被玩家认证 / Verified by a player

类型 / Type: `user_player_verified`

### 中文

主题: 有玩家认证了你

```text
有玩家认证了你
有玩家确认了你的玩家身份，认证人信息见下方。


用户: Alex (#42) (https://example.com/#/player/42)
公开姓名: 示例玩家 / Alex Example
认证人: Casey (#7) (https://example.com/#/player/7)
认证人公开姓名: 示例认证人 / Casey Example

查看详情: https://example.com/#/player/42/settings
邮件通知设置: https://example.com/#/player/42/settings
```

### English

Subject: A player verified you

```text
A player verified you
A player has confirmed your identity. See their details below.


User: Alex (#42) (https://example.com/#/player/42)
Public name: 示例玩家 / Alex Example
Verified by: Casey (#7) (https://example.com/#/player/7)
Verifier public name: 示例认证人 / Casey Example

View details: https://example.com/#/player/42/settings
Email notification settings: https://example.com/#/player/42/settings
```

## 7. 账号关联成功 / Account linked

类型 / Type: `user_account_linked`

### 中文

主题: 你的账号已关联成功

```text
你的账号已关联成功
以下平台账号已成功关联到你的网站账号。


用户: Alex (#42) (https://example.com/#/player/42)
公开姓名: 示例玩家 / Alex Example
绑定平台: GitHub
目标账号: 12345678

查看详情: https://example.com/#/player/42/accountlink
邮件通知设置: https://example.com/#/player/42/settings
```

### English

Subject: Your account was linked successfully

```text
Your account was linked successfully
The following external account has been linked to your website account.


User: Alex (#42) (https://example.com/#/player/42)
Public name: 示例玩家 / Alex Example
Platform to link: GitHub
Target account: 12345678

View details: https://example.com/#/player/42/accountlink
Email notification settings: https://example.com/#/player/42/settings
```

## 8. 管理员：新比赛申请 / Staff: new tournament application

类型 / Type: `staff_tournament_review`

### 中文

主题: 新比赛申请待审核

```text
新比赛申请待审核
有新的比赛申请等待审核，请前往比赛管理页面处理。
待处理对象: 1


#90
用户: Alex (#42) (https://example.com/#/player/42)
公开姓名: 示例玩家 / Alex Example
比赛: 第12届金羊杯 (https://example.com/#/tournament/90)
开始时间: 2026-12-01 10:00:00 UTC
结束时间: 2026-12-08 10:00:00 UTC

查看后台待办: https://example.com/#/staff/tournament
邮件通知设置: https://example.com/#/player/7/settings
```

### English

Subject: Tournament application awaiting review

```text
Tournament application awaiting review
A new tournament application is awaiting review. Visit tournament management to review it.
Pending objects: 1


#90
User: Alex (#42) (https://example.com/#/player/42)
Public name: 示例玩家 / Alex Example
Tournament: GSC#12 (https://example.com/#/tournament/90)
Starts at: 2026-12-01 10:00:00 UTC
Ends at: 2026-12-08 10:00:00 UTC

Review pending items: https://example.com/#/staff/tournament
Email notification settings: https://example.com/#/player/7/settings
```

## 9. 管理员：比赛取消 / Staff: tournament cancelled

类型 / Type: `staff_tournament_cancelled`

### 中文

主题: 比赛已取消

```text
比赛已取消
以下比赛已取消，请前往比赛管理页面查看详情。
待处理对象: 1


#90
用户: Alex (#42) (https://example.com/#/player/42)
公开姓名: 示例玩家 / Alex Example
比赛: 第12届金羊杯 (https://example.com/#/tournament/90)
开始时间: 2026-12-01 10:00:00 UTC
结束时间: 2026-12-08 10:00:00 UTC

查看后台待办: https://example.com/#/staff/tournament
邮件通知设置: https://example.com/#/player/7/settings
```

### English

Subject: Tournament cancelled

```text
Tournament cancelled
The following tournament was cancelled. Visit tournament management for details.
Pending objects: 1


#90
User: Alex (#42) (https://example.com/#/player/42)
Public name: 示例玩家 / Alex Example
Tournament: GSC#12 (https://example.com/#/tournament/90)
Starts at: 2026-12-01 10:00:00 UTC
Ends at: 2026-12-08 10:00:00 UTC

Review pending items: https://example.com/#/staff/tournament
Email notification settings: https://example.com/#/player/7/settings
```

## 10. 主办方：比赛过审 / Host: tournament approved

类型 / Type: `user_tournament_approved`

### 中文

主题: 你主办的比赛已通过审核

```text
你主办的比赛已通过审核
你的比赛申请已通过审核，请前往比赛页面查看详情。


用户: Alex (#42) (https://example.com/#/player/42)
公开姓名: 示例玩家 / Alex Example
比赛: 第12届金羊杯 (https://example.com/#/tournament/90)
开始时间: 2026-12-01 10:00:00 UTC
结束时间: 2026-12-08 10:00:00 UTC

查看详情: https://example.com/#/tournament/90
邮件通知设置: https://example.com/#/player/42/settings
```

### English

Subject: Your tournament was approved

```text
Your tournament was approved
Your tournament application passed review. Visit the tournament page for details.


User: Alex (#42) (https://example.com/#/player/42)
Public name: 示例玩家 / Alex Example
Tournament: GSC#12 (https://example.com/#/tournament/90)
Starts at: 2026-12-01 10:00:00 UTC
Ends at: 2026-12-08 10:00:00 UTC

View details: https://example.com/#/tournament/90
Email notification settings: https://example.com/#/player/42/settings
```

## 11. 主办方：比赛取消 / Host: tournament cancelled

类型 / Type: `user_tournament_cancelled`

### 中文

主题: 你主办的比赛已取消

```text
你主办的比赛已取消
你主办的比赛已取消，请前往比赛页面查看详情。


用户: Alex (#42) (https://example.com/#/player/42)
公开姓名: 示例玩家 / Alex Example
比赛: 第12届金羊杯 (https://example.com/#/tournament/90)
开始时间: 2026-12-01 10:00:00 UTC
结束时间: 2026-12-08 10:00:00 UTC

查看详情: https://example.com/#/tournament/90
邮件通知设置: https://example.com/#/player/42/settings
```

### English

Subject: Your tournament was cancelled

```text
Your tournament was cancelled
The tournament you host was cancelled. Visit the tournament page for details.


User: Alex (#42) (https://example.com/#/player/42)
Public name: 示例玩家 / Alex Example
Tournament: GSC#12 (https://example.com/#/tournament/90)
Starts at: 2026-12-01 10:00:00 UTC
Ends at: 2026-12-08 10:00:00 UTC

View details: https://example.com/#/tournament/90
Email notification settings: https://example.com/#/player/42/settings
```

