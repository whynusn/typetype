# ADR-651: Linux 路径面收口——尊重 XDG_CONFIG_HOME / XDG_DATA_HOME

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：`config/app_paths.py` Linux 分支
> 前置：ADR-648/649/650 修掉 PR CI 三平台已知红因与编码/文件系统面，
> 修复积压待 voyager 上线推送；本轮继续预审计平台假设——路径解析面

## 背景

开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台测试红为已知
（ADR-648–650 修复在本地未推）；Copilot 评审仍是额度不足、无实质
意见。voyager SSH 仍 Connection closed，待推积压不变。

本轮盘点路径解析面，发现一处真机行为缺口（非 CI 问题）：

`app_paths` 的 Linux 分支硬编码 `~/.config/typetype` 与
`~/.local/share/typetype`，完全不读 `XDG_CONFIG_HOME` /
`XDG_DATA_HOME`（Windows 分支却读 `APPDATA`，口径不一致）。
而 Qt（QStandardPaths，RinUI `AppUIConfigManager` 的 ui 配置与
QML 磁盘缓存走它）与 platformdirs 都优先读 XDG_*——ui_probe
的隔离设计（`tools/ui_probe/env.py`）正是建立在这一事实之上。

后果：桌面会话把 XDG 指向别处、或 Flatpak 沙箱把 XDG 指向
per-app 目录（`~/.var/app/<id>/config`）时，同一应用两套目录
分裂——ui 配置跟 XDG 走，后端 config.json / 打字历史 / 字频库
却写回真实 HOME；沙箱里 HOME 不可写时后端直接写失败。实测
`XDG_CONFIG_HOME=/tmp/xdgcfg` 启动解析仍返回 `~/.config/typetype`。

全仓硬编码 `.config` / `.local` 的生产代码只有 `app_paths` 一处
（其余为注释与 ui_probe 隔离构造），单点修复即可全覆盖：所有
派生路径（config、char_stats.db、texts/ziti/trainer/fonts、
indexes、registry_cache 等）都经 `user_config_dir()` /
`user_data_dir()`。

## 决定

1. **Linux 尊重 XDG**：新增 `_xdg_dir(env_name, default)` 单点——
   `XDG_CONFIG_HOME` / `XDG_DATA_HOME` 为绝对路径时用
   `$XDG_*/typetype`，与 Qt/platformdirs 同口径；未设置时保持
   既有默认（`~/.config` / `~/.local/share`），存量用户零迁移。
2. **相对路径与空值忽略**：XDG 规范要求相对路径视为无效，
   与空值一同回退默认，不把数据写进相对 CWD 的目录。
3. **config 与 data 独立**：只设其一时另一条保持默认，互不牵连。
4. **Darwin / Windows 不变**：macOS 继续 Application Support，
   Windows 继续 APPDATA；XDG 变量在这两个平台上不生效。
5. **收口断言锁死**：新增 `tests/test_xdg_paths_closure.py`
   8 则——绝对路径生效且派生路径全跟随、config/data 独立、
   相对/空值回退、未设置默认不变、Darwin/Windows 忽略 XDG；
   既有两处 Linux 默认口径断言（test_app_paths、test_adr555）
   补 `delenv` 隔离宿主环境，CI 宿主预置 XDG 也不误红。

R3 三重收益：UX（Flatpak/自定义 XDG 下配置与数据落在用户
预期的目录、沙箱可写）、DX（后端与 Qt/ui_probe 隔离同一
口径，不再两套目录）、AX（单点 `_xdg_dir` + 扫描外全仓无
第二处硬编码，断言锁死防回退）。

## 影响

- 生产行为仅 Linux 且预置了绝对 XDG_* 的环境：config/数据
  目录从硬编码 HOME 改为跟随 XDG；未预置 XDG 的存量用户
  路径逐字不变，无迁移。
- 无界面变化，不出截图。
- 待推积压：typetype 75e2d28..本轮提交（ADR-640–651）、hub
  c525c27..f2fb7b6，voyager 上线后先补推再看三平台 CI 新暴露面。
