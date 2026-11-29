# 小金羊杯主办方接口

小金羊杯（MiniGSC）不提供管理界面。主办方通过本站账号（用户 ID 56）登录取得会话 Cookie 后，直接调用下列接口；管理员账号也可调用，但需要同时提交 CSRF token。

记 `BASE` 为本站地址。除特别说明外，响应为 JSON，错误响应体形如 `{"obj":"...","category":"..."}`，HTTP 状态码表示失败原因。

## ID 约定

接口里有多个同名或相近的编号，务必区分：

| 名称 | 含义 | 出现位置 |
| --- | --- | --- |
| 届数 `order` | 小金羊杯自己的比赛编号，独立递增 | `/new` 的参数 `id`（历史命名）、`/admin-info`、`/task`、`/history/*` 的参数 `order` |
| 比赛 ID `tournament_id` | 本站比赛记录主键 | `/api/tournament/set` 的参数 `id`、`/results`、`/publicize`、`/videos` 的参数 `tournament_id`；`/admin-info` 返回的 `id` |
| 参赛者 ID | 历史补录中的参赛记录主键 | `/history/participants/{participant_id}/...` 路径参数；`/history/prepare` 返回的 `id` |
| 用户 ID `user_id` | 本站用户主键 | `/history/prepare`、`/history/scores/users` 行内的 `user_id` |

比赛标识 `k` 加四位数字是随机生成的，与届数无关。`/admin-info` 同时返回 `id` 和 `order`，可用于两种 ID 的换算。

## 比赛规则

- 所有成绩（包括接口中的成绩数组）单位均为**毫秒**。默认补全值分别是初级 10000 毫秒、中级 60000 毫秒、高级 240000 毫秒。
- 成绩取比赛期间上传录像中最好的 10 局初级、5 局中级、3 局高级，不足部分按上述默认值补全。
- 3BV 门槛：初级 10、中级 30、高级 100；只统计标准模式的 OFFICIAL 录像。
- 比赛积分 300，比赛标识为小写字母 `k` 加四位数字。
- 排名积分和历史最好成绩都写入小金羊杯独立字段，不影响金羊杯。

## 创建与配置比赛

创建比赛（表单编码）：

```bash
curl -X POST "$BASE/api/tournament/minigsc/new" \
  -b cookies.txt \
  -d "id=1&start_time=2026-12-01T10:00:00Z&end_time=2026-12-15T10:00:00Z"
```

这里的 `id` 是**届数**（不是比赛 ID），对应其他接口的参数 `order`。开始与结束时间可省略。

修改比赛名称、赛程、标识或状态使用通用接口 `POST /api/tournament/set`，其中的 `id` 是**比赛 ID**（不是届数）。查看比赛信息时按届数查询：

```bash
curl "$BASE/api/tournament/minigsc/admin-info?order=1" -b cookies.txt
```

结算任务查询与启动：

```bash
curl "$BASE/api/tournament/minigsc/task?order=1" -b cookies.txt
curl -X POST "$BASE/api/tournament/minigsc/task/finish" -b cookies.txt -d "order=1"
```

## 比赛期间取录像

主办方按时间游标拉取指定比赛在游标之后上传的全部录像：

```bash
curl "$BASE/api/tournament/minigsc/videos?tournament_id=12&since=2026-12-05T00:00:00Z" -b cookies.txt
```

- `tournament_id`：**比赛 ID**（不是届数），从 `admin-info` 返回的 `id` 字段取得。
- `since`：ISO 8601 时间；不带时区的字符串按本站当前时区解释。
- 返回数组包含 `id`、`player`、`level`、`mode`、`state`、`timems`、`bv`、`upload_time`、`original_hash` 等字段。
- 该接口仅限主办方或管理员，限流 60 次/分钟。

## 成绩与公开选择

已颁奖比赛的成绩（公开接口，无需登录）：

```bash
curl "$BASE/api/tournament/minigsc/results?tournament_id=12"
```

返回每位选手的 18 条 `[录像ID, 毫秒成绩]`：`id`（参赛记录主键）、`user_id`、`arbiter_identifier`（匿名参赛者的 Arbiter 标识，注册用户为 `null`）、`manual_scores`（是否手工成绩）、`bt_videos`（10 条）、`it_videos`（5 条）、`et_videos`（3 条）。不包含求和字段。

读取全体参赛者的公开成绩选择（公开接口）：

```bash
curl "$BASE/api/tournament/minigsc/publicize?tournament_id=12"
```

返回 `[{"user_id": 123, "publicize_result": true}, ...]`；未选择的参赛者返回 `false`。该值只在比赛期间由选手本人写入，主办方网站据此决定是否展示成绩，本站展示不受影响。

## 历史补录

补录流程与金羊杯一致，仅成绩字段不同。以下接口均要求已颁奖比赛，且调用者是主办方或管理员。请求体中的 `order` 是**届数**，路径中的参赛者编号是**参赛者 ID**。

1. 取得或创建录像来源参赛者（JSON）：

```bash
curl -X POST "$BASE/api/tournament/minigsc/history/prepare" -b cookies.txt \
  -H 'Content-Type: application/json' \
  -d '{"order":1,"user_id":123}'
```

返回值中的 `id` 是参赛者 ID，下一步用它作为路径参数。

2. 绑定 Arbiter 标识（JSON，路径中的 `45` 是参赛者 ID）：

```bash
curl -X POST "$BASE/api/tournament/minigsc/history/participants/45/identifier" -b cookies.txt \
  -H 'Content-Type: application/json' \
  -d '{"identifier":"abc..."}'
```

3. 代传录像（multipart/form-data，`upload_time` 必须带时区）：

```bash
curl -X POST "$BASE/api/tournament/minigsc/history/participants/45/videos" -b cookies.txt \
  -F "upload_time=2026-12-10T08:00:00Z" \
  -F "file=@replay.avf"
```

4. 导入手工成绩（JSON）。成绩来自站外录像，请求提交 10/5/3 条成绩，**单位为毫秒**且不含录像 ID；服务端把录像 ID 记为 `0`，并据此计算各级别的首末与求和：

```bash
curl -X POST "$BASE/api/tournament/minigsc/history/scores/users" -b cookies.txt \
  -H 'Content-Type: application/json' \
  -d '{"order":1,"rows":[{"user_id":123,"bt_videos":[10000,11000,12000,13000,14000,15000,16000,17000,18000,19000],"it_videos":[60000,62000,64000,66000,70000],"et_videos":[240000,250000,260000]}]}'
```

匿名选手使用 `/api/tournament/minigsc/history/scores/anonymous`，把每行的 `user_id` 换成 `arbiter_identifier`。

每次提交最多 10 行，且同一批内参赛者不可重复。
