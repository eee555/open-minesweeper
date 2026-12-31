# video_upload 排行联动测试录像

这个目录保存后端上传排行联动测试的真实录像文件，供 `common.tests.VideoUploadRankingIntegrationTest` 和 `effranking.thrp_rkc.tests` 等测试复用。
测试通过 `/api/common/uploadvideo` 上传这些文件，验证解析、比赛与排行榜的联动。

当前需要的文件如下：

1. `standard_gsc.evf`
   - 普通三等级录像，建议使用高级标准录像。
   - 录像需要可以通过审核。
   - 录像内需要包含一个非空 GSC token，例如 `G12345`。
   - 测试会创建同 token 的进行中 GSC 比赛，并断言上传后录像进入比赛、`ongoing_tournament=True`。

2. `beginner_personal.evf`
   - 普通三等级初级录像，不应包含比赛 token。
   - 录像需要可以通过审核。
   - 当前文件 3BV 为 1，测试通过绑定、解绑标识的请求验证录像状态变化，并确认它因未达到新榜 3BV 门槛而不入榜。

3. `expert_personal.evf`
   - 普通三等级高级标准录像，不应包含比赛 token。
   - 录像需要可以通过审核。
   - 成绩应低于 `100000ms`，用于验证绑定标识后录像从 `IDENTIFIER` 变为 `OFFICIAL` 时会刷新 `video_num_limit`。
   - 3BV 至少为 100；同时通过排行 API 验证绑定后进入 `et`、解绑后移除。

4. `custom_pluck.evf`
   - Density 排行支持的自定义级别录像，目前可用配置为：
     - `8x8/40`
     - `16x16/100`
     - `16x30/150`
     - `24x30/200`
   - 模式必须是 `STD` 或 `RKC`，两种模式均允许盲扫（NF）。
   - 录像需要可以通过审核。
   - 测试会先通过上传接口创建录像，验证 parser 即时计算 `pluck` 且未创建后台任务，并通过排行 API 断言信号刷新后的 Redis 纪录。

5. `expert_rkc.evf`
   - 原始样本：`e_10_271.774_265_0.975_Mao Dun (China).evf`，仅移动和重命名，内容保持不变。
   - 高级弱可猜模式 `RKC（10）`，`bv=265`、有效点击数 `148`，`Thrp=265/148`。
   - 用于弱可猜 Thrp 的真实上传、与标准榜隔离及冻结移除回归。

注意：
- 文件名可以保持如上固定名称，测试按这些文件名读取。
- 测试会自动解析录像标识，并为测试用户创建安全标识绑定。
- `common` 中按需读取的样本缺失时会跳过对应测试；弱可猜 Thrp 样本是必需夹具，缺失会使回归失败。
