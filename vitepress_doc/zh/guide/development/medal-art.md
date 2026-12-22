# 勋章图片与前端着色

## 当前图标

`MedalArt.vue` 使用 `@jasonweng03/minesweeper-medals/dist/medal-marks/` 中的 19 枚标志。18 枚以白色蒙版保存轮廓，盲扫系列把主体镂空在圆章内。「旧迹新篇」使用一张全彩图，保留两个站点的标识。

三阶精工用蓝色，新手系列用青绿色，年度赛用暖金色。原始股东按资历档位显示铜、银或金色。2026 年度总分第一图案是朝左的马首与双耳奖杯，最好单次成绩图案是朝右的马首与融入鬃毛的方格终点旗。两枚图标都单独显示年份。

单难度能力勋章显示一至三颗难度星，星标与主图使用同一成绩色档。先查单个门槛的覆盖色，再查该难度内的成绩档次。默认色档随浅色、深色主题调整对比度，自定义颜色直接应用到图标和星标。门槛数字使用正文色。三阶精工表示跨难度达标。

`medalAppearance.ts` 定义 24 个单难度能力定义的成绩分组，共 241 个门槛。门槛值使用后端实际整数单位。完整称号、门槛和色档提供可访问名称。

公开图鉴与玩家摘要都包含两项年度奖。个人勋章页在「全部勋章」中以淡色显示未获授的年度奖，「已获得勋章」与佩戴区使用实际授予记录。

## 金属版资源存档

[独立素材仓库](https://github.com/Threeeee/minesweeper-medals) 保留新版标志、旧版模板、生肖分层素材、生成脚本和图片测试。`scripts/build_medal_art.py` 从 `sources/medal-templates/` 生成金属版 WebP，输出到包内的 `dist/medals/`。各难度和颜色共用同一系列的底图。

### 模板与生成

金属版使用已确认的 17 枚 v3 去外框透明 PNG。生成器保留源图的 alpha，按模板画布或透明边界缩放。八个单难度能力系列保留完整原方形画布，确保副章区域和星级定位一致。全部底图导出为 128×128 WebP，`quality=50`、`alpha_quality=45`、`method=6`。

三张独立难度源资源在 `sources/medal-overlays/difficulty/`，保留共同画布，导出为 `difficulty/b.webp`、`i.webp`、`e.webp`，均为 64×64。初级一星、中级二星、高级三星，三星上方一颗、下方两颗。不可按每组有色边界分别裁切，不能把三阶完成误标成高级。

竞速打卡赛年度勋章分层源图保存在 `sources/medal-templates/weekly-annual/`，含 24 张生肖姿态和 4 张共享素材。构建脚本按 `ANNUAL_RELEASES` 合成 2026 年的两张金属版马年 WebP。

生成时先在临时目录完成所有编码和预算检查，通过后再整体更新发布文件，避免源图或预算错误留下部分发布结果。历史美术草稿与审阅记录仅保留在本地，不随仓库分发，也不作为构建依赖。

柔和金属版的着色规格和曲线参数保存在 `sources/medal-templates/` 的 `coloring.json` 和 `approved-material.json`。旧版在主体层应用金属曲线，独立显示固定色副章与星级。

## 自主配色

`medalPalette.ts` 负责版本化配置与校验，`medalPaletteStore.ts` 负责当前观看者的响应式偏好及本地保存。优先匹配 `code + stage` 的个人覆盖，再使用明确成绩色档的颜色。不会改授予条件、玩家数据或其他人的设置。

`MedalPaletteSettings.vue` 复用于勋章页和设置页，提供五档取色器、HEX 即时预览、各系列难度预览、单门槛覆盖、恢复默认、JSON 导入导出。失败导入不覆盖当前配置；无法持久保存时明确提示。各展示入口共享 `MedalArt.vue`，不为名字提示增加逐玩家的完整摘要请求。

## 资源预算与缓存

- 图形底图每张不超过 8 KiB，星级每张不超过 2 KiB。
- 新旧勋章图片合计不超过 160 KiB，每套中的六枚底图保守上限均为 44 KiB。
- `front_end/scripts/medal-assets.ts` 按包内的 `dist/manifest.json` 校验每张图的 SHA-256。开发和生产环境沿用 `/assets/medal-marks/` 与 `/assets/medals/`。浏览器从网站自身加载文件，缓存参数 `v` 使用各图摘要的前 12 位，只在该图内容改变时更新。

## 更新与验证

在素材仓库修改图片并运行 `npm test`，验证透明度、尺寸、清单和体积预算。按该仓库的说明发布新版本后，在网站更新依赖。以下命令以 1.0.0 为例，升级时替换为目标版本。

```powershell
cd front_end
npm install --save-exact @jasonweng03/minesweeper-medals@1.0.0
npm run vitest -- run src/services/medalAppearance.test.ts src/services/medalPalette.test.ts src/services/medalService.test.ts
npm run build:openms
```

同时提交 `package.json` 和 `package-lock.json`，不要把源图或生成的 WebP 复制到网站仓库。回退时恢复这两个文件并执行 `npm ci`。
