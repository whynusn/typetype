# ADR-750: 未来版本数据预检——旧版不降级改写新版配置/历史

<!-- 状态: accepted | 决策日期: 2026-12-14 | 最后验证: 2026-12-14 -->

> 日期：2026-12-14 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–749）。
> PR #55 远端 head `8d1a345` 未变、voyager 不在线，
> ADR-726–749 修复全在本地待推。本轮补前几轮未覆盖
> 的一面：版本轴（降级运行 / 双机同步一台已升级）。

## 背景（实证）

- 先探已收口面确认无缺口：已删 cwd、关闭的
  stdout/stderr、失效 TMPDIR（指向不存在路径/普通
  文件）下完整 bootstrap+shutdown 离屏探针全过；
  符号链接写穿是 ADR-678 既定口径；缓存未来 mtime
  不过期是 ADR-724 明文口径（时钟回拨）。
- 配置探针实证破坏：`schema_version=3` 的配置被
  本版（v2）打开一次即被当 v1 迁移改写——
  `_needs_v1_migration` 只判 `!=`，未来版与旧版
  同路。远程 `text_sources` 条目（无 local_path）
  被删、`registry` 段被 pop 并覆盖 `ott`、
  `schema_version` 降写回 2，文件在 load 时就已
  改变，用户什么都没改。触发面真实：装回旧版、
  双机同步配置一台先升级、OTA 回滚后旧二进制
  首启——新版设置被旧版一打开就销毁，升回去也
  找不回。导入格式（字统计快照/日明细 ADR-721）
  早已精确版本拒绝，配置与打字历史是漏网面。
- 打字历史同病较轻：`version=2` 记录原样保留，
  但 save 降写回 `version=1`，新字段语义本版
  不懂仍照常合并覆盖。

## 决策

- 配置未来版只读降级（`runtime_config`）：
  `_future_schema` 只认真 int 且 > 当前版本
  （bool/float 不冒充，维持既有迁移/清洗口径）；
  `_needs_v1_migration` 对未来版返回 False。
  load 时已知字段尽力加载、内存补内置来源保证
  本会话可用，但不迁移、不清理、不播种写回，
  文件逐字不动，记 log_error。`_ensure_config_
  sections` 对未来版直接跳过。
- 保存拒绝双守卫：实例带 `_future_schema_
  version` 时 `_save_to_file` 拒绝并记
  `_save_pending`（文件被换回本版 schema 时
  flush 可补写，守卫每次重查绝不降级覆盖）；
  运行期磁盘配置被换成未来版（双机同步）时
  锁内读 existing 同样拒绝并转只读。`reload`
  到未来版同样转只读。本会话设置改动不落盘，
  升级回新版后原配置完好——宁可丢本会话改动，
  不销毁新版数据。
- 打字历史同口径（`json_typing_history_store`）：
  `version` 真 int > 当前版时记录可读、save
  拒绝覆盖（含未 load 直接 save 先查磁盘、
  运行期文件被换成未来版），文件逐字不动，
  记 log_error。损坏/不可读维持 ADR-673 隔离
  口径不变。
- 四则门禁进 `tests/test_ci_platform_closure.py`
  （46 → 50）：未来版配置 load 逐字不动 + 保存
  拒绝、补段入口不动 + 迁移判定只认低版本 +
  bool/float 不冒充、运行期换未来版保存拒绝、
  未来版历史可读不可写。

## 影响

- 降级/双机版本不一致时旧版能打开、能打字，
  已知设置照常生效，本会话改动不落盘并有日志；
  新版数据零销毁。正常 v1 迁移与 v2 读写逐字
  不变。界面无可见变化，无截图。
- CI 转绿仍须 voyager 在线推送后远端重跑确证；
  三仓积压待推不变（typetype 本轮提交、texts
  `4d58bff`、hub `e6e7c38`）；hub verify 无签名
  维持治理例外。
