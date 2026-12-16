# ADR-787: Windows launch 测试环境隔离补齐

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，PR #55 CI 二轮 Windows job
> 90 分钟超时被取消的收口。

## 背景（实证）

ADR-785 推送后 CI 二轮 Windows job 跑满
90 分钟 job 上限被取消，annotations 只有
超时一条、无测试失败记录——套件在 Windows
上慢到跑不完。launch 类测试 env 只重定向
HOME 与 XDG，Windows 应用按 app_paths 口径
走 APPDATA/TypeType（Path.home 走
USERPROFILE），播种文件不落进每例隔离
home：等待循环等不到播满、每例白等满
60 秒期限，数十例叠加即超时，且播种断言
口径在 Windows 上恒假。

## 决策

- test_ci_platform_closure 全部 28 处 launch
  env 与两处 _run_main_cli 助手补齐
  USERPROFILE / APPDATA / LOCALAPPDATA
  指向隔离 home（与 ADR-739 测试隔离口径、
  ADR-785 单实例测试同形）。Linux/macOS
  应用不读这三个变量，逐字不变。

## 后果

- Windows launch 测试播种落进隔离 home，
  等待循环播满沉降即返回，套件时长回到
  与 Linux/macOS 同量级；播种断言三平台
  同口径。
