# ADR-908: CI 收口（六）——信息卡预览未到时展开意图不被吞

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，载文页右栏信息卡展开入口
> （TextInfoCard._toggleExpanded），无界面变化。

## 背景（实证）

PR #55 head 368d04c7（ADR-907 推送后）CI 十六项
检查十五绿，macOS 一事件失败（另一事件同 head
macOS 全过），唯一失败
`tests/ui_probe/test_scenario.py::test_every_scenario_passes`：
场景 app-typing-keyboard-nav 在信息卡 Space 后断言
`_expanded` 期望 true、实际 False。断言默认轮询
5 秒（ADR-644）仍为 false，不是时序抖动；无新评审
（Copilot 仍为 2026-12-08 一条）。texts/hub 公开
API 本轮限流未复核（hub verify 无签名为既有治理
例外，等用户三选一拍板）。

根因：选中条目先同步写标题（场景断言 title 通过），
预览内容经 bridge 信号异步到达
（TextLoadHubPage.onPreviewLoadedRequested 写
previewContent），而 `TextInfoCard._toggleExpanded`
带 `content.length > 0` 守卫（ADR-449/839 口径：
无内容不翻、不许诺假动作）。预览未到时
Space/Enter/点击/读屏 Press 全部被吞，内容到达后
也不展开——慢机器上真人选中后立刻按 Space 同样
毫无反应。本地离屏探针确定性复现：content 为空时
调 _toggleExpanded 后 _expanded 仍 False，写入
content 后仍 False。

## 决策

- **展开意图先记下**：`_toggleExpanded` 去掉
  content 守卫，无条件翻 `_expanded`。高度、内容
  区、复制钮的可见绑定本就自带
  `content.length > 0`，内容到达即按意图展开；
  内容永不到达（预览失败）时无任何视觉变化。
- **不许诺假动作的口径不变**：chevron 与
  `Accessible.checkable`/`checked` 仍只在有内容
  时出现，读屏不被许诺一个当下看不见的展开；
  Press/Toggle 动作与键盘/鼠标同入口，翻的是
  同一个意图位。展开态本就不随选中项重置
  （换一篇仍保持），待展开与之同口径；预览未到
  连按两次意图抵消。
- **旧守卫同步新契约**：ADR-839 与 R4 第三遍
  （test_qml_no_labels_pass3_typing_nav）两处
  「无内容不翻」断言改为新口径，理由记在断言旁。

## 验证

- 新增 tests/test_adr908_info_card_pending_expand.py
  4 则：预览未到翻展开后内容到达保持展开、连按
  两次抵消、有内容翻开/收起不变、无内容不宣告
  checkable 且翻转入口无 content 守卫（行为组走
  OffscreenHarness 真加载 TextInfoCard）。
- 目标 + 相关回归与全量比对见提交信息。
- 无界面变化、无截图。推送后三平台 CI 复核
  macOS 转绿。
