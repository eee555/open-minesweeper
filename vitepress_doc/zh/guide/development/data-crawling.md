---
title: 数据爬取指南 - 开源扫雷网
description: 录像公开数据的全量爬取与增量同步策略，以及录像文件下载、MSRC 解压和接口限流约定。
---

# 数据爬取指南

## 录像数据爬取

本文介绍如何获取公开录像的结构化数据，以及下载、解压录像文件。匿名 GET 请求即可使用以下接口。字段定义以 Ninja 自动生成的 API 文档为准。

两种策略分别适用于首次建立本地数据集和后续同步：

- **全量爬取**：使用 `infobulk` 获取摘要，按需通过 `detailbulk` 获取详细指标。
- **增量爬取（推荐）**：使用 `updates` 按游标获取变化项，通过 `staticdetailbatch` 更新这些录像的解析字段。

### 接口与请求约定

以下接口均返回 JSON，路径没有结尾斜杠。`updates` 返回 `{next_since, items}` 对象，`updates/latest` 另含 `since_index` 分段索引，单录像雷盘接口返回 `{level, board}`，其余数据接口返回数组。

浏览器可从任意源通过 GET 匿名跨域读取这些公开接口，不携带跨域凭据。生产 CORS 由 Nginx 维护既有公开 API 白名单，只允许跨域 GET，GET 的预检仍使用 OPTIONS；其他 API 不因此开放。

| 接口 | 参数 | 单次上限 | 返回内容 | 满批响应约值（JSON / gzip） | 当前限流 |
| --- | --- | --- | --- | --- | --- |
| `GET /api/video/infobulk` | `first`、`count` | 2000 个连续 ID | 录像摘要，包含玩家、状态、上传时间和主要成绩字段 | 453 KiB / 62 KiB | 每 IP 每秒 1 次 |
| `GET /api/video/detailbulk` | `first`、`count` | 500 个连续 ID | 更详细的录像数据，包括点击、局面统计、雷盘和文件大小等 | 见下方分难度参考 | 每 IP 每秒 1 次 |
| `GET /api/video/abstractbulk` | `first`、`count` | 10000 个连续 ID | `id`、`player`、`upload_time`、`state` | 825 KiB / 86 KiB | 每 IP 每 2 秒 1 次 |
| `GET /api/video/staticdetailbatch` | `ids`，逗号分隔的正整数 ID | 100 个 ID | 从录像文件解析得到的稳定字段，包括软件及版本、难度、用时、点击、局面统计、雷盘和录像内标识等 | 见下方分难度参考 | 每 IP 每秒 5 次 |
| `GET /api/video/{id}/board` | 路径中的录像 ID | 1 个录像 | `{level, board}`；`board` 为 Base64 雷盘位图，未回填时为 `null` | 见下方分难度参考 | 每 IP 每秒 5 次 |
| `GET /api/video/updates`（增量推荐） | `since`，Unix 毫秒时间戳 | 全部保留的变化项，不分页或截断 | `{next_since, items}`；每项含 `id` 及仍可用的 `player`、`upload_time`、`state`、`ongoing_tournament`，已删除或缺少元信息时仅含 `id` | 随变化项数量变化 | 每 IP 每 2 秒 1 次 |
| `GET /api/video/updates/latest` | `since`（可选，默认 0） | 最近修改的 1000 条，含删除 | `{next_since, items, since_index}`；按修改时间降序，前 `since_index` 条为 `updated_at >= since` 的新变更，其余为旧条目 | 随返回条数变化 | 每 IP 每秒 5 次 |

摘要接口的大小来自本地公开数据样本；雷盘相关接口按难度参考下表。每格为 **JSON / gzip** 大小，批量响应假设全部录像为同一难度且雷盘完整，不包含 HTTP 头；`1 KiB = 1024` 字节。

| 接口与返回条数 | 初级 8×8 / 10 雷 | 中级 16×16 / 40 雷 | 高级 16×30 / 99 雷 |
| --- | --- | --- | --- |
| `detailbulk`，500 条 | 311.1 KiB / 46.6 KiB | 329.8 KiB / 62.0 KiB | 349.9 KiB / 79.4 KiB |
| `staticdetailbatch`，100 条 | 61.9 KiB / 10.3 KiB | 65.8 KiB / 13.6 KiB | 70.0 KiB / 17.2 KiB |
| `{id}/board`，1 条 | 39 B / 不压缩 | 71 B / 不压缩 | 107 B / 不压缩 |

批量参考取本地数据库各难度按 ID 排序的前 500 条公开记录，使用当前 API Schema 序列化，并用固定种子随机生成的同尺寸雷盘补充 `board`；样本的 `ebspw`、`etpw` 均为 `null`。gzip 使用等级 6，不计随机 gzip 头填充。以上是体积参考样本，不是上限或生产实测；标识长度、非空指标及数据分布会影响结果。客户端需发送 `Accept-Encoding: gzip`；上表三种单录像雷盘响应均不足 200 字节，Django 不对其 gzip 压缩。

区间与解析字段接口沿用按串行爬取、每 IP 平均约 **0.5 Mb/s** 的 gzip 带宽评估的请求频率限制。实际带宽随数据变化，并非固定带宽上限。`updates` 的响应大小取决于保留的变化项数量。

`detailbulk` 与 `staticdetailbatch` 均包含 `board, version, cpath, epath, ebspw, etpw`。`board` 使用下文单录像接口相同的 Base64 雷位图格式，缺失时为 `null`；`ebspw`、`etpw` 分别为每次胜利的期望解出 3BV、期望用时（秒），它们变化时也会发布增量通知。

前三个接口的 ID 范围为 `[first, first + count)`：

- `first` 至少为 1；`count` 限制在 1 至对应接口上限之间，超过上限时会截断。
- 不存在或未公开的录像不返回，也不会向后补足条数。登录本人或管理员时，这三个接口也只返回公开录像；`abstractbulk` 不包含 `ongoing_tournament` 字段。
- 下一批使用 `first += count`，其中 `count` 应是本次实际采用的、不超过上限的请求跨度。不要按返回条数或返回的最大 ID 推进，否则可能反复请求或遗漏区间。

爬取任务应预先给定本轮起止 ID，最后一批缩小 `count`，避免超出任务范围。这些接口不返回全站总数、最大 ID 或更新时间游标；空数组只表示该区间当前没有公开录像，不能作为扫描结束的依据。

建议串行请求，`updates`、`abstractbulk` 在每次响应完成后至少等待 2 秒，`infobulk`、`detailbulk` 至少等待 1 秒；`staticdetailbatch` 可按 0.25 秒的间隔安排。收到 429、503 或请求失败时有限重试并保留当前区间或游标，不将请求失败视为空结果。`timems` 的单位是毫秒；可空指标的 `null` 应保留为未知值，不转成 0。

### 全量爬取：infobulk 与 detailbulk

首次建立本地数据集，或需要重新构建全部数据时，按连续 ID 范围读取：

1. 全量扫描开始前，请求 `/api/video/updates/latest`，保存响应的 `next_since`，作为全量结束后接续增量的起点。该接口只返回最近 1000 条，不能代替全量建库。
2. 以最多 2000 个 ID 为一个区间，通过 `infobulk` 获取录像索引和摘要，按 `id` 保存。
3. 如需点击、局面统计等详细数据，以最多 500 个 ID 为一个区间，通过 `detailbulk` 补全本地记录。
4. 每批成功保存后再记录进度，失败后从尚未完成的区间继续；全量完成后，从第一步保存的游标开始增量同步。

请求示例：

```http
GET /api/video/updates/latest

GET /api/video/infobulk?first=1&count=2000
GET /api/video/infobulk?first=2001&count=2000

GET /api/video/detailbulk?first=1&count=500
GET /api/video/detailbulk?first=501&count=500
```

如果目标数据集始终需要详细指标，也可以直接按 500 个 ID 的跨度使用 `detailbulk` 建库，无需先重复获取同批摘要。不同接口的字段集合和录像内标识字段名并不完全相同，应按实际 Schema 规范本地字段。

需要为本地测试环境下载公开数据快照时，可使用已有的 `dangerzone.download_public_data`，入口和断点续传方式见[本地公开数据快照](./management-commands.md#本地公开数据快照)。

### 增量爬取：updates 与 staticdetailbatch

已有本地数据集后，推荐使用 `/api/video/updates?since=...` 获取变化项，无需每轮扫描历史 ID。`since` 使用上次成功处理的服务端游标，单位为 Unix 毫秒，不使用客户端当前时间。

1. 请求 `updates`，读取响应中的 `next_since` 和 `items`。`items` 按修改时间升序排列，同一响应中每个 ID 只保留最新一次变更，不逐条返回 `updated_at`。
2. 先按本批所有 ID 移除本地旧条目和解析缓存，再重建仍能获取元信息及详情的录像。仅含 `id` 的变化项也要移除旧数据，不能沿用删除前的记录。
3. 将本次变化的 ID 去重，每批最多 100 个，通过 `staticdetailbatch` 重新获取解析数据，并与仍可用的 `player`、`upload_time`、`state` 等元信息合并。已删除的录像不会返回详情，直接跳过重建；旧录像重新解析或标识变化也会发布变更，因此不能只补全新 ID 或缺失字段，也不能直接使用旧解析缓存。
4. 本批数据成功处理并保存后，再将游标保存为 `next_since`，供下一次请求使用。失败时保留原游标，重试后继续按 ID 覆盖。

请求示例：

```http
GET /api/video/updates?since=1735689600000

GET /api/video/staticdetailbatch?ids=42,105
```

增量响应示例：

```json
{
  "next_since": 1735689601000,
  "items": [
    { "id": 42, "player": 7, "upload_time": "2025-01-01T00:00:00Z", "state": "c", "ongoing_tournament": false },
    { "id": 105 }
  ]
}
```

下一次请求使用 `since=1735689601000`。**`since` 包含边界，同一 ID 可能在多次拉取中重复出现；必须先移除再按 ID 重建，不能直接追加。** 即使 `items` 为 `[]`，也使用服务端返回的 `next_since` 继续同步。某个 ID 未出现在本轮增量中，不表示它已删除。

批量解析响应不保证与请求顺序一致，必须通过 `id` 对应。缺失或无权访问的 ID 不返回；两次请求之间公开状态可能变化，这类 ID 可标记为当前不可用。请求失败不能视为 ID 缺失，也不能标记为补全成功。

#### 保留窗口与全量核对

`updates` 保留最近 24 小时的变更，并至少保留最近 1000 条（含删除）；低活跃时可能保留更久，但不要依赖这一点延长同步间隔。全量扫描耗时较长时，应同时持续拉取并暂存增量，完成全量后再重放，避免丢失扫描期间的变更。

这是短期、尽力记录的变更索引，缓存首次上线、清空或故障期间的变更不保证完整。中断超过 24 小时、游标来源不明或需要校准当前公开集合时，应重新进行全量核对；`updates/latest` 的 1000 条也不能恢复全部历史变化。

全量核对可按最多 10000 个 ID 的跨度扫描 `abstractbulk`，按需补全解析数据。仅对成功扫描的区间，以返回 ID 为准，将不再出现的本地条目标记为当前不可见；未公开录像的变化不会返回，不能只靠增量响应判断整个公开集合。只扫描本地最大 ID 之后的范围，也无法核对旧录像的审核、归属和公开状态。

解析字段定义或计算方式调整后，应按新的字段定义重新构建受影响的本地数据，不能假设全站旧录像都会产生一条新的变更通知。

### 获取单个录像的雷盘

请求 `GET /api/video/123/board`，只返回 `level` 和 `board`，无需下载或解析录像文件。支持匿名跨域 GET；录像不存在时返回 404，无权访问时返回 403。历史录像尚未回填雷盘时返回 `board: null`。

`board` 使用带补位的标准 Base64。解码后为行主序位图，每个字节从最低位开始，1 表示雷；第 `r` 行第 `c` 列的位索引为 `r * columns + c`，末字节的多余位为 0。尺寸由 `level` 确定：`b` 为 8×8，`i` 为 16×16，`e` 为 16×30，自定义难度为 `c{行数}_{列数}_{雷数}`。

例如，下面的 2×3 棋盘在左上角和右下角各有一颗雷：

```json
{"level": "c2_3_2", "board": "IQ=="}
```

### 下载录像文件

两个文件接口均只需要录像 ID，不传软件类型或后缀：

| 接口 | 响应 | 每 IP 限流 |
| --- | --- | --- |
| `GET /api/video/preview?id=123`（推荐） | 当前存储的文件；已压缩录像返回 MSRC，由客户端解压，未压缩录像返回源文件 | 每分钟 20 次 |
| `GET /api/video/download/123` | 后端解压后的原始录像文件，可直接保存 | 每分钟 5 次 |

**推荐通过 preview 下载，然后在客户端使用 [MSRC](https://github.com/putianyi889/MSRC) 解压**，以减少文件传输量和服务器解压开销。具体流程：

1. 请求 `/api/video/preview?id=123`，读取响应字节和 `X-Replay-Container-Version`。
2. 容器版本为 `0` 时，响应已经是原始录像，无需解压；为正数时，使用 MSRC 的 Python 或 JavaScript 解压接口恢复原始字节。具体算法和版本由 MSRC 根据文件头识别，无需根据软件类型或手动指定算法。
3. 从 `Content-Disposition` 取得文件名。MSRC 文件名为原文件名加 `.msrc`；解压后去掉末尾的 `.msrc`，使用原文件名保存。两个响应头均允许跨源读取。

建议串行下载，preview 每次响应完成后至少等待 3 秒。仅在需要服务端直接提供原始录像时使用 download：它会在请求中执行解压，始终返回容器版本 `0` 和原文件名，限流更严格，每次响应完成后至少等待 12 秒。

录像摘要和详细指标的结构、原始 `file_size` 及原始内容哈希不因存储压缩改变。网站分析器和播放器直接保存 preview 已加载并解压的原始录像，不额外调用 download。直接调用 preview 的客户端需处理两种存储状态，download 的调用方始终收到原始录像。整场及个人比赛录像包下载接口已移除。
