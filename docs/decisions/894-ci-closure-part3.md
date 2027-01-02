# ADR-894: CI 收口（三）——三平台残余失败逐类

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，产品两处小修 + 测试/场景平台
> 口径，无界面变化。

## 背景（实证）

PR #55 head 5acd9f94（ADR-892/893 推送后）CI：
格式/风格/分层/ADR 索引/配置兼容双事件全过，
三平台测试残余 Linux 1 failed / macOS 2 /
Windows 11（15701/15665/15639 passed）。逐类：

- 跨午夜（Linux/macOS/Windows 同 1 例）：
  `regen_adr_index.TODAY` 在 import 时定格，
  CI 于 15:58 UTC 启动、跨 CST 午夜后断言
  `_today_cst() == TODAY` 分属两天。
- macOS ui_probe 场景 app-open-library-keyboard
  5 步 assert 失败（de66b731 时 macOS 全过，
  ADR-893 子集字体转真 TTF 后布局/时序变化）：
  默认展开断言无轮询超时、合成 click 给搜索框
  焦点的落点不可靠，Down 链未进列表，后续
  currentIndex/选中/载入断言连环错位。
- Windows seccomp 探针假管道 3 例：ADR-893 的
  socketpair 只补了 select 半边（Windows
  select 只认 socket），`os.read` 不认 socket
  fd，探针有界读循环落空判不可用。
- Windows 路径口径 2 例：对话框路径产品发
  正斜杠形（as_posix / absolute().as_posix()），
  测试期望反斜杠形 / 写死 `/tmp/...`。
- Windows CRLF 1 例：run_bounded 合法语义
  子进程 `print('hi')` 文本模式把 `\n` 转
  CRLF，断言 `b"hi\n"` 不成立。
- Windows 平台门控 2 例：cpu 上限矩阵注入
  假函数但未传 platform_name，真 Windows
  平台门控先返回 None；updater creationflags
  真 Windows 常量存在（520），测试写死 0。
- 产品真问题 2 例：`FONTCONFIG_FILE=/dev/null`
  在 Windows 被误剔（os.devnull='nul'，
  realpath 对不上字面量）；并发原子写同一
  文件时 `os.replace` 抛 PermissionError
  （sharing violation），一次保存直接丢。

## 决策

产品两处：

- `inherited_state._is_special_env_file`：
  `/dev/null` 字面量一并豁免，不只认
  realpath(os.devnull)。
- `atomic_write._replace_with_retry`：
  commit_staged 的 replace 对 PermissionError
  有界退避重试（60 次、5ms 起倍增封顶 50ms，
  总预算约 1 秒），真权限错误耗尽后原样抛错、
  临时文件照常清理、目标保持原内容。

测试/场景口径：

- adr531：TODAY 断言放宽为今/昨任一（import
  定格语义不变，新鲜度标记仍写 TODAY）。
- adr568：真 Windows 上假探针补读路径替身
  （select 直返就绪、os.read 经 fd 注册表转
  socket recv，未知 fd 回落真 os.read）。
- adr585 q3：路径按 Path 等价断言。
- adr723：子进程写字节 `b'hi\n'`。
- adr867：期望按 absolute().as_posix() 归一
  （同字体面既有口径）。
- ci_platform cpu 矩阵：非 win32 用例传
  platform_name="linux"。
- update_adapter：creationflags 期望按
  getattr(DETACHED_PROCESS|CREATE_NEW_PROCESS_GROUP)。
- 场景 app_open_library_keyboard：默认展开
  与 classic 行断言加轮询超时；搜索框焦点改
  forceActiveFocus 定焦点（同文件 Esc 段既有
  先例，合成 click 落点离屏不可靠），
  Down→列表转移仍真测。

守卫：tests/test_adr894_ci_closure_part3.py
锁死两处产品改动（devnull 字面量豁免、
replace 瞬时失败重试成功、耗尽抛错不残留）。

## 后果

- 无界面变化、无截图。推送后三平台 CI 复核
  残余是否清零；workflow 的 --tb=short 提交
  （1f7f5976）仍待 voyager 在线或 PAT 补
  Workflows 权限，本轮提交排在其前推送。
