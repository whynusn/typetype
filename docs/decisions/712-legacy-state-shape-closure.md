# ADR-712: 遗留本地状态形状收口——font_config / 设备路径 / 正则 worker 不再裸崩

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `src/backend/config/runtime_config.py` +
> `src/backend/integration/global_key_listener.py` +
> `src/backend/integration/regex_worker.py` +
> `src/backend/presentation/bridge.py`（reader_font_path 两端）。
> 承接 ADR-698–711 读回/远端形状收口链，收尾 ADR-711
> 列出的三处遗留候选。开轮查 CI：typetype PR #55 远端仍
> 75e2d28，Linux/macOS 红为已知（修复在未推积压），
> Copilot 评审无新增；voyager SSH 连接关闭，待推不变。

## 背景

探针实测（遗留文件/QSettings 可被手改、同步工具或旧版本
写坏，worker stdin 只受父进程约束）：

- `font_config.json` 顶层为 list/str/数字/bool 时
  `_merge_font_config` 只捕 OSError/JSONDecodeError，
  `.get` 裸崩 AttributeError 穿透 v1→v2 迁移打崩启动；
  `reader_font_path` 十万字原样折叠进 ui 并写回驻留，
  ui 里已有的容器值又会挡住合法折叠。config 读回侧
  `ui.reader_font_path` 容器/超长原样保留，经 bridge
  `_load_reader_font_path` 直达 QML `Property(str)`。
- QSettings 手动设备路径非 str（int/list/dict/bytes）
  让 `_resolve_stable_path` 裸崩（`in` 判定 TypeError、
  unhashable、bytes 与 str 比较）；十万字路径与海量
  条目原样驻留、逐个尝试打开，解析缓存无界增长。
- regex_worker stdin 顶层非 dict（list/str/数字/null）
  时 `payload.get` 裸崩 AttributeError，rc=1 且无 JSON
  输出，父进程只能按子进程故障处理而非协议错误。

## 决策

1. **本地路径身份单点**：`clean_local_path`
   （runtime_config）只认非空 ≤4096 字 str，超界拒绝
   不截断（截断出的路径指向另一个文件，静默错位比回空
   更坏；与 ADR-704/708 身份类同口径）。font_config
   顶层非 dict 直接 no-op；折叠只认清洗后路径，ui 已有
   合法值不覆盖、毒化值被合法折叠自愈。`_from_dict`
   丢弃毒化 `ui.reader_font_path` 键（其余 ui 键原样
   保留前向兼容），`update_ui_config` 写入侧同口径
   清空毒化值；bridge 读/写两端同界（超长写入拒绝、
   不落盘不发信号，空串为合法清除）。
2. **设备路径清洗单点**：`clean_device_paths`
   （global_key_listener）只认非空 ≤4096 字 str，
   去重保序、封顶 64 条。QSettings 读回扫描封顶
   1024 条，毒化/重复条目读回自愈写回；写入侧、
   `_open_selected_devices`、`get_active_device_paths`
   同口径。`_resolve_stable_path` 非 str/空/超长回空串，
   解析缓存封顶 256 条、满则整表清（可重算不丢状态）。
3. **worker 协议错误归一**：regex_worker 顶层非 dict
   payload 回 `{"ok": false, "error": "bad_input"}`
   且 rc=0，与既有字段级 bad_input 同口径。

合法数据逐字不变：正常字体路径、by-id 设备路径、
search/replace 载荷行为与改前一致。

## 验证

- 收口测试 47 则
  （`tests/test_adr712_legacy_state_shape_closure.py`）：
  路径清洗单点、font_config 非 dict/毒化路径/不覆盖/
  自愈、config 读回丢弃与写入清空、设备路径过滤去重
  封顶与 QSettings 自愈写回、解析缓存封顶、worker
  非 dict 载荷 bad_input 与合法载荷不变。
- ruff / 分层 / 动态执行 / ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- `ui` 段其余未知键仍原样保留（前向兼容有意为之），
  只有已知路径身份键被清洗；RinUI 侧 ui 字段的形状
  不在本轮口径。
- QSettings 数组 count 超过扫描上限时，1024 条之后
  的条目不读且自愈写回会将其丢弃——该量级只可能
  来自毒化，合法手动选择远在此界内。
- font_config.json 本身不删不改（既有决策），毒化
  内容每次迁移都重新判定为 no-op。
