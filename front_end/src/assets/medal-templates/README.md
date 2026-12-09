# 金属版勋章源模板

本目录存放 2026-10-30 确认的 17 枚 v3 去外框模板及后续年度赛素材。v3 保留原勋章主体、组合关系和金属质感，所有 PNG 都有透明通道。网站当前使用 `front_end/public/assets/medal-marks/` 中的标志。

- 本目录 PNG 为已确认的 v3 源图；历史检阅草稿留在本地，不作为构建依赖。
- 替换前的 17 枚旧源图已按用户要求删除，仅保留 SHA256 清单用于追溯。
- 生成入口：`front_end/scripts/build_medal_art.py`。直接保留 alpha，按透明边界裁切居中，统一导出 128×128 WebP；不要对主体按颜色抠背景。
- 配色由前端实现。源 PNG、审阅草稿和测试文件不上传至静态资源目录。

## 金属版竞速打卡赛年度勋章

`weekly-annual/animals/<生肖>/` 各有 `total.png` 和 `best.png`，共 24 张生肖姿态。双环叠页、双环单页、秒表及红旗各自保存在 `weekly-annual/shared/`。年份由前端叠加。

2026 年普通奖杯与终点旗的原版图标归档在 [plain-2026](./weekly-annual/plain-2026/)。当前网站使用带马首的两枚新版图标。

`build_medal_art.py` 按 `ANNUAL_RELEASES` 合成 2026 年的两张金属版 WebP，保存到 `public/assets/medals/`。个人勋章页使用 `public/assets/medal-marks/` 中的两个马首标志。「全部勋章」展示两个年度奖，获授后也会在「已获得勋章」中显示。新增发行年度时同步登记后端勋章及前端 code、图片与年份映射。

资源预算及检查命令见[勋章图片开发规范](../../../../vitepress_doc/zh/guide/development/medal-art.md)。

2026-11-01 确认的 v5「柔和金属」着色规格保存在 [coloring.json](./coloring.json)，曲线数值见[已确认材质参数](./approved-material.json)。旧版按材质曲线调整主体明暗，单独显示固定色副章和星级。当前标志使用纯色蒙版，个人配色继续提供五档颜色、单门槛覆盖、本地保存及 JSON 导入导出。

旧金属版共有 17 张图形 WebP 和 3 张共享星级。八个单难度能力系列按原模板完整画布缩放，其余系列按透明边界适配。当前 `medalAppearance.ts` 覆盖 24 个单难度定义和 241 个门槛，`MedalArt.vue` 让难度星与主图共用成绩色档，门槛数字以 HTML 文字显示。
