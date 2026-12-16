# ADR-713: RinUI ui 段 / runner 配置形状收口——毒化配置不再崩启动与抹整份配置

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `RinUI/core/config.py`（本地修改 10）+
> `src/backend/config/runtime_config.py` +
> `src/backend/utils/safe_json.py` +
> `src/backend/integration/ott_script_runner.py`。
> 承接 ADR-698–712 读回/远端形状收口链，收尾 ADR-712
> 列出的 RinUI ui 与 runner stdin 两候选。开轮查 CI：
> typetype PR #55 远端仍 75e2d28，Linux/macOS 红为已知
> （修复在未推积压）；voyager SSH 连接关闭，待推不变。

## 背景

探针实测（config.json 可被手改、同步工具或旧版本写坏；
runner stdin 是跨进程协议面）：

- `ui` 为 list/str 时 RinUI `AppUIConfigManager._deep_merge`
  对其 `.items()` 裸崩 AttributeError，模块级单例构造即
  打崩启动；`theme.current_theme` / `theme_color` /
  `backdrop_effect` 容器值与 `win10_feat` 非 int/巨数原样
  直达 ThemeManager（`_actual_theme` 回容器、
  `Slot(result=str)` 转换崩、ctypes `GradientColor` 赋值崩）。
- ui 未知键十万字字符串、五千键、三百层嵌套在 RinUI 与
  RuntimeConfig 两侧均原样驻留、随每次保存写回（ADR-712
  已知局限）；RinUI `save_config` 遇磁盘文件损坏/非 dict
  时当 `{}` 覆盖，整份 config 其余段（订阅等）被 ui 一段
  抹掉；整份配置被 `_full_app_config` 长期驻留。
- runner `_parse_runner_config`：`fd=True`（bool 是 int
  子类，等于 fd 1 stdout）/负数/10**30、十万字凭据名、
  五千条凭据与网络白名单、十万字白名单条目全部原样入列；
  同一 fd 登记两名时首读关闭后次读裸崩；`get_secret`
  无界读，父进程 64 KiB 上限在 runner 侧无对应防线；
  非 str 凭据名让 `dict.pop` 抛 TypeError。

## 决策

1. **有界 JSON 值清洗单点**：`clean_bounded_json_value`
   （safe_json）只认 JSON 形状，深度 ≤8、节点 ≤1024、
   容器 ≤256 项、字符串 ≤4096 字、键 ≤128 字、数值
   有限且绝对值 ≤10^15；任一处超界整值拒绝回 None，
   不截断。RinUI vendored 侧同口径内联一份（不 import
   backend），改界两处同步。
2. **ui 段双写同口径**：RuntimeConfig `clean_ui_section`
   未知键有界保留（前向兼容）、毒化键丢弃、键数封顶
   256，`reader_font_path` 仍走路径身份（ADR-712）；
   读回、写入（`update_ui_config`）、保存合并三路共用。
   RinUI `clean_ui_config` 已知键按值域校验回默认
   （current_theme 三枚举、backdrop_effect 四枚举、
   theme_color 非空 ≤64 字、win10_feat 非 bool int 且
   ≤0xFFFFFFFF），未知键有界保留（reader_font_path
   不丢）；load 只保留清洗后 ui 段、读文件封顶 64 MiB；
   save 前同口径清洗（直接嵌套赋值也收口），既有文件
   非空且损坏/非 dict/超限时放弃保存保文件，不拿 ui
   段覆盖整份配置。
3. **runner 配置封顶**：凭据名非空 ≤256 字、fd 非 bool
   int 且 ≤10^6、凭据 ≤64 条且 fd 去重；白名单条目
   ≤2048 字、≤256 条、去重，归一域名 ≤253 字；
   `_SandboxSecrets` 构造同口径过滤，`get_secret`
   非 str 名回 RuntimeError、读取封顶 64 KiB（与父进程
   `PIPE_SECRET_MAX_BYTES` 同值）。

合法数据逐字不变：正常主题/颜色/背景、reader_font_path
与未知前向兼容键、合法凭据与白名单行为与改前一致。

## 验证

- 收口测试 34 则
  （`tests/test_adr713_ui_runner_shape_closure.py`）：
  ui 非 dict 回默认、已知字段毒化回默认、合法与未知
  有界键逐字保留、巨型未知键丢弃且不写回、损坏/非
  dict 既有文件 save 保文件、嵌套赋值清洗、bounded
  值与 ui 段清洗、runner fd/名/条数/白名单封顶去重、
  凭据一次性与超限拒绝、网络门控封顶。
- ruff / 分层 / 动态执行 / ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- RinUI save 遇损坏既有文件放弃保存：主题改动在
  RuntimeConfig 隔离修复该文件前不落盘（保订阅优先）。
- 未知键值为 None 时与拒绝同形被丢弃（缺省即未设置，
  无语义损失）；嵌套 None 保留。
- bridge 其余 Slot 入参形状抽查仍为下一候选。
