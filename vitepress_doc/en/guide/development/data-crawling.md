---
title: Data Crawling Guide - Open Minesweeper
description: Full public replay exports, cursor-based incremental updates, replay downloads, MSRC decompression and API rate limits.
---

# Data Crawling Guide

## Crawling Replay Data

This guide covers structured data for public replays and downloading replay files. The endpoints below accept anonymous GET requests. Refer to the Ninja-generated API documentation for field definitions.

Use the following workflows to build and maintain a local dataset:

- **Full export**: fetch summaries with `infobulk`, then use `detailbulk` if you need detailed statistics.
- **Incremental updates (recommended)**: fetch changes with `updates` and refresh parsed fields for those replays with `staticdetailbatch`.

### Endpoints and Request Conventions

All data endpoints return JSON and have no trailing slash. `updates` returns an object containing `{next_since, items}`; `updates/latest` also includes the `since_index` boundary; the single-replay board endpoint returns `{level, board}`. The other data endpoints in the table return arrays.

Browsers can read these public endpoints from any origin using anonymous GET requests without cross-origin credentials. Production CORS permits GET and its OPTIONS preflight for the public API allowlist; it does not open other APIs.

| Endpoint | Parameters | Request limit | Response | Approximate full-batch size (JSON / gzip) | Rate limit per IP |
| --- | --- | --- | --- | --- | --- |
| `GET /api/video/infobulk` | `first`, `count` | 2000 consecutive IDs | Replay summaries, including player, state, upload time and main performance fields | 453 KiB / 62 KiB | 1 request per second |
| `GET /api/video/detailbulk` | `first`, `count` | 500 consecutive IDs | Detailed replay data, including clicks, board statistics, the mine bitmap and file size | See examples by difficulty below | 1 request per second |
| `GET /api/video/abstractbulk` | `first`, `count` | 10000 consecutive IDs | `id`, `player`, `upload_time`, `state` | 825 KiB / 86 KiB | 1 request per 2 seconds |
| `GET /api/video/staticdetailbatch` | `ids`, comma-separated positive integer IDs | 100 IDs | File-derived fields, including software and version, difficulty, time, clicks, board statistics, the mine bitmap and replay identifiers | See examples by difficulty below | 5 requests per second |
| `GET /api/video/{id}/board` | Replay ID in the path | 1 replay | `{level, board}`; `board` is a Base64 mine bitmap, or `null` before backfilling | See examples by difficulty below | 5 requests per second |
| `GET /api/video/updates` (recommended for incremental updates) | `since`, a Unix timestamp in milliseconds | All retained changes, without pagination or truncation | `{next_since, items}`; each item contains `id` and available `player`, `upload_time`, `state` and `ongoing_tournament` metadata; deleted replays or missing metadata produce ID-only items | Depends on the number of changes | 1 request per 2 seconds |
| `GET /api/video/updates/latest` | `since` (optional, default 0) | The latest 1000 modified IDs, including deletions | `{next_since, items, since_index}`, newest first; the first `since_index` items have `updated_at >= since`, the rest are older | Depends on the number of items | 5 requests per second |

Summary endpoint sizes use local public-data samples. For endpoints that return boards, see the difficulty-specific examples below. Each cell shows **JSON / gzip** size, excluding HTTP headers. Batches assume full responses of a single difficulty with complete boards; `1 KiB = 1024` bytes.

| Endpoint and returned replays | Beginner, 8×8 / 10 mines | Intermediate, 16×16 / 40 mines | Expert, 16×30 / 99 mines |
| --- | --- | --- | --- |
| `detailbulk`, 500 replays | 311.1 KiB / 46.6 KiB | 329.8 KiB / 62.0 KiB | 349.9 KiB / 79.4 KiB |
| `staticdetailbatch`, 100 replays | 61.9 KiB / 10.3 KiB | 65.8 KiB / 13.6 KiB | 70.0 KiB / 17.2 KiB |
| `{id}/board`, 1 replay | 39 B / uncompressed | 71 B / uncompressed | 107 B / uncompressed |

Batch examples use the first 500 public local-database records per difficulty, ordered by ID and serialized through the current API schemas. Their `board` fields are filled with fixed-seed random boards of the matching dimensions; `ebspw` and `etpw` are `null` in these samples. Gzip uses level 6 without random gzip-header padding. These are size references, not upper bounds or production measurements: identifier lengths, non-null statistics and data distribution affect the result. Send `Accept-Encoding: gzip`; the three single-board responses above are below 200 bytes, so Django does not gzip them.

The range and parsed-field endpoints keep their request limits, originally chosen for sequential crawling at roughly **0.5 Mb/s** of gzip traffic per IP. Actual bandwidth depends on the data; these are not fixed bandwidth caps. The size of an `updates` response depends on the retained changes.

Both `detailbulk` and `staticdetailbatch` include `board, version, cpath, epath, ebspw, etpw`. `board` uses the same Base64 mine bitmap as the single-replay endpoint below, or `null` when unavailable. `ebspw` and `etpw` are the expected 3BV solved per win and expected time per win (seconds); changes to either field also publish incremental updates.

The first three endpoints scan the ID range `[first, first + count)`:

- `first` is at least 1. `count` is clamped between 1 and the endpoint's maximum.
- Missing or unpublished replays are omitted without filling their places from later IDs. Signing in as the owner or staff does not expose unpublished replays through these three endpoints. `abstractbulk` does not include `ongoing_tournament`.
- Advance with `first += count`, using the actual requested span after applying the limit. Do not advance by the number of returned rows or their maximum ID.

Choose the start and end IDs before scanning, and reduce the final `count` to stay within that range. These range endpoints do not return the total count, maximum ID or an update cursor. An empty array only means that the requested range currently contains no public replays; it is not an end-of-scan marker.

Use sequential requests. Wait at least 2 seconds after each `updates` or `abstractbulk` response, and at least 1 second for `infobulk` or `detailbulk`. Requests to `staticdetailbatch` can be spaced 0.25 seconds apart. On a 429, 503 or request failure, retry a limited number of times while keeping the current range or cursor. Do not treat failures as empty results. `timems` is measured in milliseconds; preserve nullable statistics as unknown values rather than converting `null` to zero.

### Full Export: infobulk and detailbulk

For an initial dataset or a complete rebuild:

1. Before scanning, request `/api/video/updates/latest` and save its `next_since` as the starting point for subsequent incremental updates. Its 1000 items do not replace a full export.
2. Scan ranges of up to 2000 IDs with `infobulk` and store replay summaries by `id`.
3. If you need detailed statistics, fill them with `detailbulk` in ranges of up to 500 IDs.
4. Save progress after each batch has been stored successfully. Once the full export finishes, apply incremental updates from the cursor saved in step 1.

Example requests:

```http
GET /api/video/updates/latest

GET /api/video/infobulk?first=1&count=2000
GET /api/video/infobulk?first=2001&count=2000

GET /api/video/detailbulk?first=1&count=500
GET /api/video/detailbulk?first=501&count=500
```

If your dataset always needs detailed statistics, build it directly with `detailbulk` in 500-ID ranges instead of fetching the same summaries first. Field sets and replay identifier names differ between endpoints; normalize them according to their schemas.

For public snapshots used by local test environments, the existing `dangerzone.download_public_data` tool supports resumable downloads. See [Local public-data snapshots (Chinese)](/zh/guide/development/management-commands#本地公开数据快照).

### Incremental Updates: updates and staticdetailbatch

After building a local dataset, use `/api/video/updates?since=...` to fetch changes without rescanning all historical IDs on every pass. Set `since` to the last successfully processed server cursor, in Unix milliseconds. Do not derive it from the client's clock.

1. Read `next_since` and `items` from the response. Items are ordered by modification time, oldest first. Each ID appears once per response, at its latest change; individual items omit `updated_at`.
2. First remove local records and parsed caches for every changed ID, then rebuild replays whose metadata and details are still available. ID-only items must also invalidate old local records.
3. Fetch fresh parsed fields through `staticdetailbatch` in batches of up to 100 unique changed IDs, and combine them with available `player`, `upload_time`, `state` and other metadata. Deleted replays are omitted from the detail response, so skip rebuilding them. Reparsing and identifier changes also publish updates: fetching only new IDs or missing fields, or reusing stale parsed caches, is insufficient.
4. Save `next_since` for the next request only after the entire batch has been processed and stored successfully. On failure, keep the previous cursor and overwrite by ID when retrying.

Example requests:

```http
GET /api/video/updates?since=1735689600000

GET /api/video/staticdetailbatch?ids=42,105
```

Example incremental response:

```json
{
  "next_since": 1735689601000,
  "items": [
    { "id": 42, "player": 7, "upload_time": "2025-01-01T00:00:00Z", "state": "c", "ongoing_tournament": false },
    { "id": 105 }
  ]
}
```

The next request uses `since=1735689601000`. **The `since` boundary is inclusive: an ID can appear in several requests. Remove old records first and rebuild by ID instead of appending duplicates.** Even when `items` is `[]`, continue with the returned `next_since`. An ID absent from an incremental response has not necessarily been deleted.

Match `staticdetailbatch` responses by `id`, not by position. Missing or inaccessible IDs are omitted, and visibility can change between requests; you can mark those IDs as currently unavailable. A failed request does not prove that an ID is missing and must not be recorded as successfully processed.

#### Retention and Full Reconciliation

`updates` retains changes from the last 24 hours and at least the latest 1000 modified IDs, including deletions. Older entries may survive during low activity, but do not rely on this to extend the synchronization interval. During a long full export, keep fetching and storing incremental batches, then replay them after the export finishes.

This is a temporary, best-effort index. It cannot guarantee recovery of changes from before its initial deployment, a cache reset or a cache outage. After more than 24 hours without syncing, with an unknown cursor, or when checking the current public dataset, perform a full reconciliation. The 1000 entries from `updates/latest` cannot recover the complete change history either.

For reconciliation, scan `abstractbulk` in ranges of up to 10000 IDs and refresh parsed fields as needed. Only mark previously stored IDs as no longer public after successfully scanning their range and finding them absent. Unpublished replay changes are excluded from the update index, so incremental responses alone cannot verify the entire public set. Scanning only beyond the local maximum ID also misses historical changes in review state, ownership and visibility.

If parsed-field definitions or calculations change, rebuild the affected local data. Do not assume that every historical replay will receive a new change notification.

### Getting a Single Replay's Board

Request `GET /api/video/123/board` to receive only `level` and `board`, without downloading or parsing the replay file. Anonymous cross-origin GET is supported. Missing replays return 404; permission failures return 403. Historical replays without a stored board return `board: null`.

`board` uses standard padded Base64. After decoding, it is a row-major bitmap with the least-significant bit first in each byte: 1 means a mine. Cell `(r, c)` has bit index `r * columns + c`; unused bits in the last byte are zero. Dimensions come from `level`: `b` is 8×8, `i` is 16×16, `e` is 16×30, and custom levels use `c{rows}_{columns}_{mines}`.

For example, this 2×3 board has mines in the top-left and bottom-right cells:

```json
{"level": "c2_3_2", "board": "IQ=="}
```

### Downloading Replay Files

Both file endpoints need only the replay ID, without a software type or extension:

| Endpoint | Response | Rate limit per IP |
| --- | --- | --- |
| `GET /api/video/preview?id=123` (recommended) | The stored file: an MSRC container for compressed replays, or the original bytes for uncompressed replays | 20 requests per minute |
| `GET /api/video/download/123` | The original replay, decompressed by the server and ready to save | 5 requests per minute |

**Prefer preview downloads and decompress with [MSRC](https://github.com/putianyi889/MSRC) on the client** to reduce transfer size and server decompression work:

1. Request `/api/video/preview?id=123` and read the response bytes and `X-Replay-Container-Version` header.
2. For version `0`, the bytes are already the original replay. For a positive version, use MSRC's Python or JavaScript decompression API to recover the original bytes. MSRC identifies the format and algorithm from the file header; do not select them from the replay's software type.
3. Read the filename from `Content-Disposition`. MSRC filenames append `.msrc` to the original filename; remove that suffix after decompression. Both headers are exposed to cross-origin clients.

Download sequentially, waiting at least 3 seconds after each preview response. Use download when you specifically need the server to return the original file: it decompresses during the request, always returns container version `0` and the original filename, and requires at least 12 seconds between sequential requests.

Storage compression does not change replay summary fields, detailed statistics, the original `file_size` or the original content hash. The website's analyzer and player save the original bytes already loaded and decompressed through preview without making another download request. Direct preview clients must handle both compressed and uncompressed responses. Whole-tournament and individual tournament replay bundle endpoints have been removed.
