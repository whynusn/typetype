# ADR-1125: 场景 click 等可见 + 弹窗摘要条件等待

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，tools/ui_probe 交互引擎与
> app-open-library-dialogs-keyboard 场景。
> 无界面变化（R2）：只改验收同步点，
> 产品代码与文案零改动。

## 背景

2026-12-30 推送 ADR-1124 后，PR #55 的
macOS 检查（pull_request 事件）失败：
ui_probe 场景 app-open-library-dialogs-
keyboard 的 J2 步点击 trustConfirmButton
报「目标不可见，点击落空」，后续步骤连锁
失败（焦点、删除确认、钉扎区全部够不着）。
同 head 的 push 事件 macOS 检查全绿，
此前多轮双事件全绿——是时序抖动，不是
产品回归。但抖动有确定的根因，不靠重跑
掩盖：

- 引擎 `Driver.click` 的 `timeout_ms`
  只等节点存在（`locate_until`）。信任行
  是条件可见控件：`RepoConfigDialog`
  打开时 `_setRepo(null)` 后异步
  `refreshRepos()`，摘要回包前信任按钮
  已在对象树里但不可见。慢 runner 上
  回包晚于点击，拿到不可见节点直接
  假失败。
- 场景打开管理弹窗后用固定
  `wait ms: 1000`「等摘要刷新落定」，
  固定时长猜回包落地，慢机器上不够，
  也没有可观测的完成信号。删除按钮
  可见只证明弹窗打开，证明不了摘要
  已到。

## 决策

1. 引擎：新增 `Driver.locate_clickable_
   until`——非豁免 `click` 在
   `timeout_ms` 总预算内轮询到目标
   可见 + 使能，每轮重新定位（节点
   重建不拿旧引用）；超时仍不可见 /
   禁用时返回节点，由 ADR-727 的落点
   核实报出具体原因，报错口径不变。
   豁免点击（`allow_unreachable`，有意
   点不可达目标）保持一次性定位。
2. 场景：三处固定摘要等待改条件等待
   ——两次打开待确认订阅等信任行
   `visible: true`（超时 15s），raw
   坏订阅等钉扎区 `pinRefField` 可见。
   条件等待是可观测同步点，快机器上
   立即通过，慢机器上等到回包为止。
3. 守卫：`tests/test_adr1125_click_
   waits_visible.py` 钉死引擎等待口径、
   豁免路径不变、场景三处条件等待与
   J2 点击前的可见等待，固定时长等
   摘要不得回来。

## 不做的事

- 不给场景步骤加重试或放宽断言：
  失败仍是失败，只是同步点从猜时长
  换成等条件。
- 不改 `call` / `type` 的定位口径：
  本次三处场景等待已覆盖 forceActive
  Focus 与钉扎输入的前置条件；引擎
  通用化留待同类失败再出现时评估。
- 产品代码零改动：弹窗打开先显骨架、
  摘要后到是既有设计，真机用户看到的
  是信任行随后出现，不构成缺陷。
