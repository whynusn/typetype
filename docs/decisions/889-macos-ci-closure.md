# ADR-889: macOS CI 收口——探针字体注入 + 两处平台口径断言

<!-- 状态: accepted | 决策日期: 2026-12-20 | 最后验证: 2026-12-20 -->

> 日期：2026-12-20 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ui_probe 装配一处 + 测试断言
> 两处，无产品行为变化、无界面变化。

## 背景

ADR-888 推送后 PR #55 新 head `00d8ec69`
CI：Linux 与格式/风格/分层/ADR 索引/
配置兼容全过，macOS 双事件均 3 failed
（15650 passed），Windows 仍在跑。
三处失败逐条定位：

1. `test_scenarios_are_free_of_qml_noise`：
   每个场景一条
   `Populating font family aliases …
   missing font family "Monospace"`。
   ADR-786 已让真实 app 经上下文属性
   `systemFixedFontFamily` 注入真实系统
   等宽族名，但 ui_probe 的
   `OffscreenHarness` 复刻 main.py 装配时
   漏了这一项，QML 回退通用名
   `monospace`——Linux 有该别名不刷
   警告，macOS 无此字体必刷。
2. `test_inbox_forwards_repo_url_verbatim`：
   本地路径投递时 `resolve()` 绝对化
   （ADR-855）把 `/tmp/a.txt` 解析为
   `/private/tmp/a.txt`（macOS `/tmp`
   是符号链接），测试期望写死了未解析
   形式。产品行为正确。
3. `test_process_limit_exit_launch_and_escape_hatch`：
   硬上限 16 时断言退出 1，macOS 实测
   退出 143（被测试 terminate）。Darwin
   的 `RLIMIT_NPROC` 不限制线程创建，
   16 线程实探通过、应用正常播种运行；
   探针口径（ADR-772：以能否建线程为
   唯一证据）下放行是正确产品行为，
   断言把 Linux 口径写死为全平台。

## 决策

- `tools/ui_probe/loader.py` 与 main.py
  同口径注入 `systemFixedFontFamily`
  （`system_fixed_font_family()` 单点），
  替身装配与断言同步
  （`tests/test_adr619_loader.py`）。
- 信箱测试期望值对本地路径同口径
  `Path(...).resolve()`，仓库链接两项
  仍断言原样。
- 进程上限启动测试按平台分支：Darwin
  断言播满且无「进程数上限过低」、
  逃生开关断言播满；其余平台断言
  不变（退出 1 / 建不出线程证据）。

不改产品代码：三处均为装配漏项或
测试口径问题，真实 app 在 macOS 上
的字体与进程上限行为本就正确。
