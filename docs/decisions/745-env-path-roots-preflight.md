# ADR-745: 环境路径根预检——XDG/APPDATA 不依赖可解析 home、相对根不落 cwd

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739/740/741/742/743/744）。
> PR #55 远端 head `8d1a345` 未变、voyager 不在线，
> ADR-726–744 修复全在本地待推。本轮补前六轮未覆盖的一面：
> 环境变量派生的路径根（XDG / APPDATA / HOME）。

## 背景（实证）

- ADR-651 让 Linux 路径尊重 `XDG_CONFIG_HOME` /
  `XDG_DATA_HOME`，动机正是沙箱里 HOME 不可写时有逃生
  通道。但 `_xdg_dir` 的默认路径由调用方以
  `Path.home() / ".config" / ...` 实参传入，Python 先求值
  实参再进函数：home 不可解析（HOME 未设且 uid 不在
  passwd，任意 uid 容器 / 某些 sandbox）时，XDG 明明已
  给出仍在求值实参处抛 `RuntimeError: Could not determine
  home directory.`，逃生通道被堵死。探针以
  `Path.home` 抛错 + XDG 双设实证 config/data 两路全崩。
- Windows 分支原样采信 `APPDATA`：相对值（如损坏的用户
  配置文件环境 `relative\Roaming`）返回相对根，config/
  数据落进启动 cwd 的相对子目录，换个目录启动像配置被
  重置。XDG 侧自 ADR-651 起就按规范忽略相对值，APPDATA
  侧口径不一致。
- `Path.home()` 原样采信 `$HOME`：`HOME=relative/home`
  时返回相对路径，Linux/macOS 默认根同样随启动 cwd
  分裂。此前三条环境根里只有 XDG 一条校验绝对性。

## 决策

- `app_paths` 三处收口，口径统一为「环境根必须绝对，
  否则忽略或钉绝对；给了环境根就不得触碰 home」：
  1. `_xdg_dir` 改收默认路径段元组、惰性拼 home，XDG
     在位时零 home 求值；
  2. `APPDATA` 与 XDG 同口径：仅绝对路径采信，相对/空
     回退 `~/AppData/Roaming`；绝对 APPDATA 在位时同样
     不触碰 home（此前已是惰性，行为锁防回潮）；
  3. 新增 `_home_dir()`：相对 home 按当前 cwd 钉绝对
     （位置与旧行为一致、进程内不再漂移），不可解析时
     `RuntimeError` 原样上抛——没有家目录又没给环境根
     时无处可写，静默降级只会把数据写进找不到的地方
     （logger 侧自 ADR-653 起已对该异常降级关文件日志）。
- 四则行为门禁进 `tests/test_ci_platform_closure.py`
  （24 → 28）：XDG 双设 + home 抛错、绝对 APPDATA +
  home 抛错、相对/空 APPDATA 回退、相对 home 钉绝对。
  探针验证：修复前三则报红（XDG 依赖 home、相对
  APPDATA、相对 home），绝对 APPDATA 一则新旧皆绿，
  属防回潮锁。
- 全量单进程跑通作为本轮验证（见提交信息计数），空
  基线一致、新增失败 0。

## 影响

- 正常环境（绝对 HOME / APPDATA / XDG）路径逐字不变；
  界面无可见变化，无截图。任意 uid 沙箱只要给 XDG
  即可启动；损坏的相对环境根不再把数据写进 cwd。
- CI 转绿仍须 voyager 在线推送后远端重跑确证；三仓
  积压待推不变（typetype 本轮提交、texts `4d58bff`、
  hub `e6e7c38`）；hub verify 无签名维持治理例外。
