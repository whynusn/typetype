# ADR-734: runner 镜像钉版——CI 环境不再随 latest 漂移

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：`.github/workflows/`
> 三个 workflow。起因：ADR-732 钉版 actions SHA、ADR-733
> 关 checkout 凭据持久化后，继续审计 workflow 漂移面；
> PR #55 远端 head 仍 `8d1a345`（本地 ADR-726–733 修复
> 待 voyager 推送后远端重跑，voyager 本轮仍不在线）。

## 背景

探针实测（改前，解析三 workflow YAML）：

- 共 13 个 job（ci 5 / multi-platform 3 / build-release 5）
  全部使用浮动 `*-latest` runner 标签
  （ubuntu-latest ×9 / windows-latest ×2 / macos-latest ×2）。
- GitHub 会静默把 `latest` 指向新镜像：OS 大版本、预装
  工具链、默认架构都可能变。同一提交的 CI 结果因此随
  上游镜像漂移、与本地基线脱钩——今天绿明天红（或反之）
  无从归因；release 打包的 glibc/工具链基线同样漂移，
  产物兼容性下限在不知情中被抬高。
- 与 ADR-732 同理：决定 CI 跑什么的东西（actions 代码、
  runner 镜像）不应由上游浮动指针决定。

## 决策

- 13 个 job 全部钉到具体镜像标签，取改前 `latest` 的
  当前指向，行为零变化：`ubuntu-24.04` ×9、
  `windows-2025` ×2、`macos-15` ×2。
- 升级镜像走显式改标签的提交（可评审、可回滚），不走
  静默漂移；镜像退役前由守卫与 CI 失败显式暴露。
- 新增守卫 `tests/test_adr734_runner_pinning.py`（3 则）：
  job 总数与逐个钉版、无 `-latest` 残留、三平台覆盖计数
  不变（9/2/2）。

## 影响

- 产品代码零改动，无界面变化。CI/打包环境从「随 latest
  漂移」变为「钉版可复现」；新 job 若用浮动标签，守卫
  因总数/清单不符失败，迫使显式选镜像。
- 已知残留：`setup-python` 的 `3.12`/`3.14` 仍浮动补丁
  版（取安全修复，属有意浮动）；apt 系统包未钉版
  （runner 镜像钉版后其仓库基线已收窄）。
