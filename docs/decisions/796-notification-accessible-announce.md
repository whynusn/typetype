# ADR-796: 全局通知无障碍收口（创建即播报）

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-793/794/795 无障碍线同类残差
> （图标钮/输入控件/加载转圈之后，通知是最后一个
> 完全静默的反馈通道）。

## 背景（实证）

离屏探针（`QAccessible.setActive(True)` 后查接口与
子节点遍历）实证 AppNotification（RinUI InfoBar，
Frame 派生）：

- **role=Border、Name/Description 均空**；标题/正文
  在内层 Text，不在无障碍树里。
- 子节点只有复制钮（text「复制」，有名）与关闭钮
  （纯图标，无名——ADR-793 盘点只扫 src，漏了
  vendored InfoBar 内部）。
- 通知自动关闭即销毁，读屏用户无从得知发生过
  什么；错误通知（`duration=-1` 常驻、带复制钮）
  同样静默，只有视觉图标+底色传达严重度。
- `Accessible.announce(message, priority)` 在
  Qt 6.10 可用（Polite=0 / Assertive=1，探针实证
  两形均可调）。ADR-795 因近即时操作刷屏而不用在
  加载转圈上；通知恰是用户动作的结果反馈
  （复制成功/失败、信任待确认、更新可用、载文
  错误），播报是其本职，不构成刷屏。

## 决策

- **AppNotification 给 `Accessible.role:
  Accessible.AlertMessage` + `Accessible.name`**
  （`_announceText()` 拼装：Warning/Error 前缀
  「警告/错误」补回视觉严重度，标题、正文，带
  动作按钮时附「可操作：<动作名>」——动作钮虽在
  树里有名，但通知自动消失、焦点不转移，不附名
  读屏用户不知道有可操作项）。Success/Info 不加
  前缀，避免成功播报冗长。
- **创建即播报**：`Component.onCompleted` 调
  `Accessible.announce`——管理器排队中的通知在
  真正显示时才创建，故播报时机与视觉出现一致，
  不提前、不重复；空通知（标题正文皆空）不播。
  Error/Warning 用 Assertive（打断当前播报），
  Success/Info 用 Polite（排队等空闲）。
- **InfoBar 关闭钮补名「关闭通知」**（RinUI
  vendored，LOCAL_MODIFICATIONS 15），ToolTip
  文案同步中文化并获焦显示（delay 600 +
  `!pressed`，ADR-793 防提示吃点击同款）。

## 后果

- 每条通知出现时读屏即播报内容与严重度；浏览
  到通知本体也有完整名称；鼠标路径、布局、可见
  文案零变化（关闭钮提示文案由英文 Close 改
  「关闭通知」，与界面语言一致）。
- 契约测试
  `test_adr796_notification_accessible_announce.py`
  锁死角色/名称拼装/播报优先级/关闭钮命名；
  离屏探针复核 name=「错误：T：M」、
  role=AlertMessage、关闭钮名「关闭通知」、
  动作附名与空通知空名。
- 无界面变化（仅读屏播报与提示文案），无截图。
