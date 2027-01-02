# ADR-689: 乱序面字素簇收口——三处漏口归单点

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `utils/text_normalize.py`（shuffle_text_clusters 单点）、
> `application/session_context.py`（片内乱序接线）、
> `application/usecases/text_session_usecase.py`（全文乱序接线）、
> `presentation/adapters/typing_adapter.py`（当前文本乱序）、
> `presentation/bridge.py`（分片全文乱序 + shuffleText 槽）、
> `src/qml/typing/TextLoadPanel.qml`（自定义文本乱序）
> 前置：ADR-657 Unicode 规范化、ADR-659 字素簇段界。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内），无新评审（Copilot 评审
> 2026-12-08 一条、review comments 0）；voyager SSH
> Connection closed，待推积压不变（typetype
> 75e2d28..8fdd50a + 本轮、hub c525c27..f2fb7b6）。

## 背景

ADR-659 把片内乱序与 TextSessionUseCase 全文乱序改成簇级，
但全仓乱序面盘点漏了三处（探针：含 q + U+0301 不可组合
序列、ZWJ 家族、国旗的文本，旧口径 200/200 拆簇）：

1. **当前文本乱序**（`typing_adapter.shuffle_and_prepare`，
   工具栏乱序按钮的非分片路径）：`list(text)` 按码点打乱，
   组合符与基字、ZWJ 序列、国旗全部拆散到不同位置，
   拆出的孤立组合符无法正常输入。
2. **分片全文乱序**（`bridge.setupSliceMode` 的
   full_shuffle）：同样 `list(text)`，且在
   `setup_slice_mode` 的 NFC **之前**执行——NFD 文本
   （macOS 导出形态）组合符先被拆散，事后 NFC 救不回。
   此路径带保存的 shuffle_seed 复现分片进度。
3. **自定义文本乱序**（`TextLoadPanel.qml`「乱序」按钮）：
   JS `split('')` 按 UTF-16 **码元**打乱，比码点更碎——
   星平面字（emoji、生僻汉字）的代理对被拆散，探针
   200/200 产出孤立代理，文本直接损坏、无法输入。

其余 shuffle 面盘点无碍：练单器/薄弱字/AI 薄弱字打乱的
是条目列表（整条移动，不切分文本）；大文本 Feistel 物化
路径已是簇偏移口径（ADR-659）。

## 决定

1. **乱序单点** `utils.text_normalize.shuffle_text_clusters
   (text, rng=None)`：先 NFC，再以字素簇为单位 shuffle。
   五处文本乱序面（片内、全文小文本、当前文本、分片全文、
   自定义文本）全部接线到此单点，不再各写一份。
2. **seed 兼容**：无成簇字符时簇列表即码点列表，同 seed
   排列与旧 `list(text)` 口径逐字一致——已保存的分片
   进度 shuffle_seed 复现不受影响（测试锁死）。含簇文本
   旧排列本就拆簇，seed 复现改按簇口径，属修复而非回归。
3. **QML 不自带乱序**：JS 无字素簇口径，自定义文本乱序
   改走 bridge 新槽 `shuffleText(str) -> str`（后端单点）；
   appBridge 不在场时按钮无动作，不回退到损坏文本的
   码元打乱。

## 已知局限

- 超过物化上限的巨型 NFD 文件全文乱序仍走 Feistel 码点
  置换（ADR-659 既有局限，不变）。
- 区域指示符整串一簇、GB9c 未实现等簇口径简化同
  ADR-659，不变。

## 影响

- 含组合符/ZWJ emoji/国旗/星平面字的文本在一切乱序入口
  簇完整、不再产孤立代理；中文等常态文本行为零变化，
  分片进度 seed 复现零变化。
- 9 则收口测试（`tests/test_adr689_shuffle_cluster_closure.py`）
  锁死单点完整性、NFD 先规范化、seed 兼容与三处接线。
- 无界面变化（乱序按钮位置与文案不变），不附截图。
