# ADR-727: 场景 click/type 假成功收口——落点核实与 expect 轮询

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：
> `tools/ui_probe/` 场景引擎。起因：PR #55 CI 三平台测试
> 仍红（远端 head `8d1a345` 未变，本地 ADR-726 修复待
> voyager 推送后远端重跑）；Copilot 评审仍为 2026-12-08
> 一条 COMMENTED，无新意见；texts PR #2 绿，hub PR #2
> schema 红已在本地 `f2fb7b6` 修复待推、verify 无签名为
> 既有治理例外。本轮延续 ADR-726 的假成功审计，把核实
> 从「关窗同步点」前移到交互原语本身。

## 背景

全场景审计（47 条 / 808 步）同类假成功三处：

- `click` 不核实落点：目标被未落定遮罩盖住、不可见或已
  禁用时，鼠标事件照发、步骤照 pass，点击被吃掉要等
  后续断言才显形——ADR-726 的 CI 红正是这一类（点击被
  遮罩吃掉、Enter 没进字段），当时靠场景改同步点绕开，
  引擎本身仍会假成功。
- `type`（ime/key）不核实焦点落点：`forceActiveFocus`
  后不读回，关窗焦点恢复抢走焦点时文本静默打进别的
  字段（`key.find` 在 ADR-726 已核实，`type` 漏网）。
- `type`/`call` 的 `expect` 一次性求值：`call` 触发异步
  回包、`type` 后统计晚一帧落地时，慢机器误报失败、
  快机器掩盖；`assert` 自 ADR-644 起默认轮询，口径不一。
- 文本字段 Return 两处（登录用户名/密码框）未声明收件人，
  靠「上一步 type 应该聚焦了」推测。

## 决策

- `click` 发送前核实三件事，任一不成立即报错（不发事件）：
  目标可见、使能、且场景坐标处最顶层吃左键的项
  （`_mouse_blocker`：按堆叠序找第一个可见、使能、含该点
  且 `acceptedMouseButtons` 含左键的项）是目标本身、其
  子孙或其祖先。合法不可达须在步骤显式声明
  `allow_unreachable: true`（全场景实跑确认 3 处：有意点
  失能按钮验无事发生 1 处、组件模式对话框未打开按钮
  不可见直接事件驱动逻辑 2 处；同级 MouseArea 覆盖同款），
  声明数量由静态守卫钉死、新增须评审。
  - 不用 `childAt` 几何命中：RinUI 的 ShaderEffectSource
    背景层盖满窗口却不吃鼠标，几何命中全是误报
    （本轮首跑 login 场景第一步实测）。
  - 目标不在根子树内（如弹窗内容被重挂到根外）判不了，
    不误报；无任何吃键项时同样放行（TapHandler 等指针
    处理器不在 `acceptedMouseButtons` 口径内）。
- `type`（ime/key）app 模式在聚焦后读回核实
  `activeFocus`，与 `key.find` 同口径；组件模式无窗口
  跳过。`set` 模式是构造前置状态，不核实。
- `type`/`call` 的 `expect` 与 `assert` 同口径轮询
  （`_evaluate_step_expect`，`timeout_ms` 与定位共用
  步骤预算，默认 5s，0 = 一次性）。
- 登录场景两处文本字段 Return 补 `find` 声明收件人；
  无收件人 Return 只剩焦点链类 5 处（列表行/历史区
  Enter，测的正是当前焦点落点，预聚焦会掩盖回归），
  数量由静态守卫钉死。
- 引擎自检加两步轮询 expect 必然超时（失败数 6→8、
  轮询类 4→6）。

## 后果

- 产品代码零改动，无界面变化、无截图。CI 是否转绿仍要
  等积压推送（voyager 不在线，本地 88+ 提交待 merge
  整合）后远端重跑验证；Windows 红因 annotation 无
  节点信息仍未确证同源，不预先猜修。
- 静态守卫 `tests/test_ui_probe_click_hit_adr727.py`
  防复发：引擎接线、allow_unreachable 数量、Return 收件人
  口径全部钉死。
