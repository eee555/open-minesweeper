# Analyzer 更新记录 / Analyzer changelog

## 0.4.1 — 2026-12-31

- 升级录像解析依赖 ms-toollib 至 1.6.11，修正 AVF 完成后的公平性与官方标志。
- Upgrade the replay parsing dependency ms-toollib to 1.6.11, correcting AVF fairness and official flags after completion.

## 0.4.0 — 2026-12-27

- 升级录像解析依赖 ms-toollib 至 1.6.10，支持 Vibiter 0.3.0、0.3.1、0.5.0 和 0.5.1 的 EVF 录像。
- Upgrade the replay parsing dependency ms-toollib to 1.6.10, supporting EVF replays from Vibiter 0.3.0, 0.3.1, 0.5.0 and 0.5.1.

## 0.3.0 — 2026-12-19

- 升级录像解析依赖 ms-toollib 至 1.6.6，支持 Vibiter 0.1.1、0.2.0、0.2.1 和 0.2.2 的 EVF 录像。
- Upgrade the replay parsing dependency ms-toollib to 1.6.6, supporting EVF replays from Vibiter 0.1.1, 0.2.0, 0.2.1 and 0.2.2.

## 0.2.7 — 2026-12-15

- 升级录像解析依赖 ms-toollib 至 1.6.4，修正部分旧版元扫雷录像的 NF 与局面外按下判定。
- Upgrade the replay parsing dependency ms-toollib to 1.6.4, fixing NF and outside-board press handling for affected legacy MetaSweeper replays.

## 0.2.6 — 2026-11-23

- 计数器每项的行操作菜单新增删除选项，可删除最后一项；已有 plot 轨道保留并按失效 key 处理。
- Add Delete to each counter's row menu, including the last counter. Existing plot tracks retain their configuration and use the missing-key state.

- 计数器和自定义事件新增鼠标原始像素坐标 `x`、`y`；除以 `pix_size` 可换算格子坐标。非鼠标事件沿用最近位置，棋盘外坐标保留原值。
- Counters and custom events expose original mouse pixel coordinates `x` and `y`; divide by `pix_size` for cell coordinates. Non-mouse events retain the latest position and out-of-board coordinates preserve their original values.

- 计数器和自定义事件支持按采样数组索引累加：`s(expr)` 从数组开头累加到当前项，`s(expr, n)` 累加包含当前项的最近 n 项；忽略 `NaN` 项，全为 `NaN` 时返回 0。支持嵌套、条件分支和跳转。
- Counters and custom events support sums by sample-array index: `s(expr)` sums from the start through the current item, while `s(expr, n)` sums the most recent n items including the current one. NaN items are skipped; an all-NaN range returns 0. Nesting, conditional branches and seeking are supported.

## 0.2.5 — 2026-11-22

- 加载录像时显示进度弹窗，依次反馈鼠标轨迹、计数器事件、计数器采样和自定义事件的生成进度。
- Show a progress dialog while loading a replay, reporting generation of mouse traces, counter events, counter samples and custom events in sequence.

## 0.2.4 — 2026-11-22

- 升级录像解析依赖 ms-toollib 至 1.6.3。
- Upgrade the replay parsing dependency ms-toollib to 1.6.3.
- 计数器及自定义事件表达式支持有效点击路径、左击/双击解决的 3BV、Luck 和期望解决量/用时指标。
- Support effective-click paths, left-click/chord solved 3BV, Luck, and expected progress/time metrics in counter and custom-event expressions.
- 支持西班牙语界面及随包表达式参考。
- Added a Spanish interface and bundled Spanish expression reference.

## 0.2.2 — 2026-11-06

- 随包表达式参考补充原生播放器的 `toFixed` 固定小数位函数；分析器计数器仍使用独立 format。
- Document the native player's `toFixed` function in the bundled expression reference; Analyzer counters still use their separate format field.
- 变速控件使用紧凑数字框直接输入倍率，加速/减速按钮每次调整 0.05 倍。
- Enter playback speed in a compact numeric input and adjust it by 0.05 with the faster/slower buttons.
- 播放进度滑块改用纵向沙漏外形，与网站滑块共用尺寸及主题配色。
- Use a vertical hourglass thumb for playback seeking, sharing its dimensions and theme colors with site sliders.

## 0.2.1 — 2026-11-01

- 棋盘显示鼠标按下反馈：左键按下时压下光标所在格，双键按下时压下周围 3×3 格，旗格保持不变；视频导出保留相同效果。
- Show pressed-cell feedback under the cursor for left presses and in the surrounding 3x3 area for chord presses, leaving flagged cells unchanged. Video exports retain the same feedback.

## 0.2.0 — 2026-10-19

- 升级 ms-toollib 至 1.5.20，包含 RMV race_identifier 解析修复，并核对离线包许可证。
- 计数器和自定义事件支持逐事件 `pluck`；每次加载录像时分析一次，采样复用结果，视频导出跳过特征分析。新增默认脉冲事件 `pluck`，表达式为 `d(pluck)`。
- 棋盘自定义事件图层默认开启并选中 `pluck`；鼠标轨迹的按键 marker 默认关闭，可分别开启。新默认值不覆盖已有保存配置。
- 时间轴与棋盘分别共用一个 Tippy：脉冲显示时间及数字/字符串原值，布尔值省略；持续事件显示完整起止时间和持续时间。复用已有采样，离开或数据失效时隐藏，移除事件轴的原生 title。
- 自定义事件的标记大小仅影响棋盘；时间轴标记固定为 8px，形状、颜色及不透明度仍跟随事件设置。

- Upgrade ms-toollib to 1.5.20, including the RMV race_identifier parsing fix, and verify the offline license notice.
- Support per-event `pluck` in counters and custom events. Analyse once per loaded replay and reuse sampled values; export parsers skip the feature pass. Add the default `pluck` pulse with expression `d(pluck)`.
- Enable the board custom-event layer with `pluck` selected and disable mouse-trace button markers by default. Individual toggles remain available; saved configurations are preserved.
- Share one Tippy per event surface: pulses show time and numeric/string values, omitting booleans; spans show full start, end and duration. Reuse prepared samples, hide stale details and remove native event-axis titles.
- Apply custom-event marker size only to the board; timeline markers stay at 8px and retain shape, color and opacity settings.

## 0.1.3 — 2026-10-18

- 修复图层开关及显示设置触发全部计数器和自定义事件重新采样造成的卡顿；保留无关配置更新时的采样缓存。
- Fix stalls when toggling layers or changing display settings by retaining counter and custom-event samples across unrelated configuration changes.

## 0.1.2 — 2026-10-13

- 离线页面的信息区和浏览器标签页采用定制 Analyzer 图标，SVG 内联到 HTML，断网打开时无需外部图标文件。网站录像页的离线包下载按钮使用同一图标。
- Use the custom Analyzer icon in the offline info area and browser tab, inlined into the HTML for offline use. The website replay page uses the same icon for the offline package download button.

## 0.1.1 — 2026-10-13

- 离线包统一命名为 `OpenMinesweeperVideoAnalyzer-版本号.zip`，网站下载链接和保存文件名同步使用独立版本。
- Name offline archives `OpenMinesweeperVideoAnalyzer-version.zip`; the website download URL and filename use the same independent version.

## 0.1.0 — 2026-10-13

- 建立 Analyzer 独立版本基线；离线信息区显示版本，ZIP 附带同源版本文件。
- 包含现有本地录像解析、棋盘/计数器/plot、视频导出、中英文切换及包内帮助与许可声明。

- Establish an independent Analyzer version; display it in the offline info area and include the same version file in the ZIP.
- Includes local replay analysis, board/counters/plots, video export, language switching, and bundled help and license notices.
