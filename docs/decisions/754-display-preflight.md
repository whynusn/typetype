# ADR-754: 显示环境预检——无显示不再播种后 abort

<!-- 状态: accepted | 决策日期: 2026-12-14 | 最后验证: 2026-12-14 -->

> 日期：2026-12-14 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–753）。
> PR #55 远端 head `8d1a345` 未变、voyager 不在线，
> ADR-726–753 修复全在本地待推。本轮补环境轴的
> 显示面：main 此前不判定显示环境是否可用。

## 背景（实证）

- 离屏探针六形态（隔离 HOME）：无
  `DISPLAY`/`WAYLAND_DISPLAY`、`DISPLAY=` 空、
  `DISPLAY=:99` 失效、`QT_QPA_PLATFORM=wayland`
  配失效 socket、回退列表 `wayland;xcb` 全死、
  `QT_QPA_PLATFORM=` 空——全部先播种 29 个文件，
  再由 QApplication 平台插件初始化失败直接
  abort，退出码 134（SIGABRT），报错还是误导性
  的「重装应用可能修复」。
- 后果：SSH 无转发 / tty 里启动的用户看不出
  真正原因是没有可用显示；脚本只看到崩溃退出
  码；每次失败启动还在配置目录留一地播种文件。
- 对照：`QT_QPA_PLATFORM=offscreen` 正常拉起
  进事件循环（timeout 124），无头路径本身没问题，
  缺的只是判定与说明。

## 决策

- 新单点 `utils/display_preflight.py`（纯 stdlib）：
  Qt 导入与任何播种之前判定。main 的 `__main__`
  块在 ADR-753 参数判定之后调用，不可用打中文
  说明到 stderr 退出 1；`bootstrap()` 程序化
  调用同口径抛 `RuntimeError`（已有
  QApplication 实例不拦，ui_probe 离屏路径不变）。
- 只在 Linux 判定；Windows/macOS 原生窗口系统
  不靠环境变量寻址，原样放行。
- 有效平台规格：`-platform` 参数优先于
  `QT_QPA_PLATFORM`，都缺省按 Qt 默认
  （wayland/xcb 互为回退）；支持 `;` 回退列表
  与 `name:options` 形，任一可用即放行。
- xcb：`-display`/`DISPLAY` 非空，本地形
  （`:N`、`unix/:N`）再探
  `/tmp/.X11-unix/XN` socket（文件系统形与
  Linux 抽象形都试连，只连不发数据）；远程形
  （`host:N`）无法本地核实，放行给 Qt。
- wayland 系：`WAYLAND_DISPLAY`（缺省
  `wayland-0`）解析 socket 试连；相对名靠
  `XDG_RUNTIME_DIR` 定位，缺失即不可用。
- 只拦「确定起不来」：offscreen/minimal/eglfs
  等无头平台、未知平台名（可能是自定义插件）、
  socket 探活不明（权限等）一律放行，不替 Qt
  做插件清单判定，不误拦真机。
- 说明文字给出出路：桌面会话运行、SSH 转发、
  修正 `DISPLAY`/`WAYLAND_DISPLAY`、或
  `-platform offscreen` 无窗口运行；回显值
  剥控制字符截断，防终端转义注入（同 ADR-753）。

## 影响

- 无显示/失效显示启动立即得到明确原因与出路、
  退出码 1、零播种；正常桌面、offscreen、
  自定义平台路径逐字不变。界面无可见变化，
  无截图。
- 四则门禁进 `tests/test_ci_platform_closure.py`
  （62 → 66）：无显示与失效 `DISPLAY` 子进程
  退出 1 零播种、平台规格矩阵（回退/无头/未知/
  参数优先/远程形/探活不明）、Wayland socket
  路径解析、main/bootstrap 接线顺序 + 真实
  socket 探活。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
