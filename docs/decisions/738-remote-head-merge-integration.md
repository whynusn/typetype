# ADR-738: 远端 head 合并整合——推送恢复快进

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 分支整合（合并远端 head `8d1a345`）。
> 起因：PR #55 远端 head 与本地自分叉点 `75e2d28`
> （ADR-639）分叉——用户 2026-12-12 向远端推了 4 个 CI
> 修复提交（`e22ae3e`–`8d1a345`），本地同期积累 99 个
> 提交（ADR-640–737）。本地不是远端后代，bundle →
> voyager 推送必被非快进拒绝；此前多轮只记「须 merge
> 整合」未动手，积压随每轮变大。本轮 CI 红优先的正确
> 动作是先整合、使推送可快进，再谈远端重跑转绿。

## 背景

远端 4 个提交改三处，逐处核对本地等价物：

- workflow 三平台加 `QT_QPA_PLATFORM: offscreen`：本地
  ADR-648 已有同一设置（带引号、注释更全），且 annotate
  插件本地已钉 `==0.4.3`（ADR-732），远端未钉版。
  合并冲突 3 处，取本地。
- conftest 整文件平台跳过（win32 跳 ADR-559/560、非
  Linux 跳 ADR-567/568/571）+ Windows 注入假 `fcntl`
  模块让收集不崩：本地 ADR-648/650 口径是测试去顶层
  fcntl 导入、沙箱测试钉平台/可用性、文件锁 fcntl/
  msvcrt 双路。假 fcntl 有实害：`file_lock` 以
  `fcntl is not None` 选路，假模块使该判断为真、
  `flock` 属性缺失被降级 `except` 吞掉，msvcrt 路径
  永不达——Windows 文件锁静默失效且无信号。整文件
  跳过还丢掉本地已平台化的覆盖。此块不保留。
- ui_probe 场景点击前等 delegate 渲染：本地已有同名
  同参步骤，与远端文件逐字一致，合并零差异。

## 决策

- 以 merge commit 把 `8d1a345` 合入本地 dev/overhaul，
  冲突与自动合并带入的 conftest 块均按本地语义解，
  合并树 = 本地树 + 本 ADR 与守卫测试。远端提交的
  意图全部保留、实现取本地更优口径，用户提交进入
  历史不被改写。
- 新增守卫 `tests/test_adr738_remote_merge_integration.py`
  （5 则）：三平台 offscreen + annotate 钉版、无假
  fcntl / 无整文件跳过、conftest offscreen 兜底、
  file_lock 双路顺序、场景 wait 在 click 前。
- 合并后本地为远端 head 的后代，推送恢复快进；
  voyager 在线时 bundle 以 `8d1a345` 为 prerequisite
  即可。texts（`4d58bff`）、hub（`e6e7c38`）积压
  不变，一并待推。

## 影响

- 产品代码零改动，无界面变化。CI 转绿仍须推送后
  远端重跑验证（本地全量绿不等于三平台绿，Windows/
  macOS 特有失败只能远端确证）；hub verify 无签名
  维持治理例外，不在本轮处理。
