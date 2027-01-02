# ADR-726: CI 场景假同步点收口——关窗等内容消失、按键声明收件人

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：
> `tools/ui_probe/` 场景引擎与场景库。起因：PR #55 CI
> 三平台测试红（远端 head `8d1a345`，check-runs 实查），
> Linux/macOS 唯一可见失败为
> `test_every_scenario_passes` 中
> `app-settings-login-entry` 最后一步：Bridge
> `aiBaseUrl` 期望 `https://example.com/api`、实际仍为
> 默认值；本地同场景 20/20 全过。Windows 同 job 红、
> annotation 未给出具体节点。Copilot 评审仍为
> 2026-12-08 一条 COMMENTED（额度不足未评审），无新意见。

## 背景

失败链是同步点造假，不是产品功能坏：

- 场景 Esc 关晴发文登录对话框后，用「登录按钮
  `visible: true`」等关窗。登录按钮在对话框打开期间
  本来就 `visible`（只是被遮罩盖住），等待立即成立。
- 紧跟的点击 AI 地址字段与 Enter 因此与关窗动画、
  未落定的遮罩、Qt 关窗焦点恢复竞态：慢机器（CI）上
  点击被遮罩吃掉或焦点被恢复抢走，Return 没进字段，
  `onAccepted` 没触发，Bridge 没收到新地址。本地动画
  先落定，全绿掩盖。
- 更新链本身同步（`applyAiConfig` →
  `updateAiBaseUrl` → adapter → runtime config 落盘），
  排除异步回写嫌疑；同类教训场景库已有先例
  （`app-open-library-dialogs-keyboard` 注释「紧跟 Esc
  点按会被未落定的遮罩吃掉」、ADR-448 I20「标题节点
  消失才是真关」），本场景漏网。
- 全场景审计同类：`app-hub-interaction-pass3` 重命名
  Enter 后用「改名后文章 `visible`」等关窗（输入框
  文本/列表行在未关时也能成立）、删除对话框已关用
  文章行 `visible` 证明（打开期间也为真）。

## 决策

- 关窗同步点一律等对话框内容消失：带 `timeout_ms`
  轮询的 `assert exists: false`（框内字段/确认文本）。
  框外元素 `visible: true` 不得冒充关窗证据；静态
  守卫扫全场景「名字含已关 + `visible: true`」。
- `key` 动作可带 `find` 声明收件人：引擎
  `Driver.focus()` 先 `forceActiveFocus`、app 模式
  读回核实 `activeFocus`（没落上报错，不静默发给
  别人），再发键。无 `find` 时沿用当前焦点——Tab/Esc
  测的正是焦点链本身，不能预聚焦。组件模式无窗口、
  `activeFocus` 恒 False，只送焦点不核实。
- 登录场景另在点击后等 AI 字段 `activeFocus` 再
  设值/Enter；hub 重命名 Enter 同样声明收件人，
  删除对话框补确认文本消失断言（文章未删单独断言）。
- 引擎自检加两步：`key.find` 应成立、定位不到必然
  超时（失败数 5→6、轮询类 3→4、必过步两条）。

## 后果

- 场景步数：login-entry 20→21、hub-pass3 20→22，
  本地单跑全过；自检 `ok: true`。
- 产品代码零改动，无界面变化、无截图。CI 是否转绿
  要等积压推送（voyager 不在线，本地 87+ 提交待
  merge 整合）后远端重跑验证；本 ADR 只保证失败类
  在场景层被真同步点与收件人声明消除，静态守卫
  `tests/test_ui_probe_scenario_sync_adr726.py` 防复发。
- Windows 红因 annotation 无节点信息未确证与此同源；
  若推送后 Windows 仍红，按新 annotation 再定位，
  不预先猜修。
