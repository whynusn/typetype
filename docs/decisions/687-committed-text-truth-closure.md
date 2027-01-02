# ADR-687: 已提交文本真相收口

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `domain/typing_events.py`、`domain/services/typing_service.py`
> （TypingState.typed_text）、
> `presentation/adapters/typing_adapter.py`、
> `src/qml/typing/LowerPane.qml`
> 前置：ADR-399 连对重算、ADR-657 上屏 NFC、ADR-659 字素簇。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内），无新评审；texts PR #2
> 远端 52f9bb3、hub PR #2 远端 c525c27（修复 f2fb7b6 在
> 未推积压、verify 无签名为治理例外）；voyager SSH
> Connection closed，待推积压不变（typetype
> 75e2d28..3505ca8 + 本轮、hub c525c27..f2fb7b6）。

## 背景

探针按 QML 真实形态调用（删除恒以 `("", -N)` 发出，
现有测试用剩余全文形态掩盖了问题），四面同源脱节：

- **删除错字不回算**：删除/替换分支只在
  `for i in range(len(text))` 里更新错字数，`text=""`
  时循环不执行。打「测错错」删掉两个错字后
  `char=1 wrong=2`，字准 -100%，错一罚五有效字数
  被钳到 0——回改窗口内实时成绩全是假的。
- **超打灌水进历史**：追加分支逐字评分在
  `pos>=total_chars` 时 break，但
  `char_count += grow_length` 不钳制。4 字文本粘贴
  44 字 → `charNum=44`、速度按 44 字计，并计入
  typing totals 落历史。
- **星平面退格删两字**：删除的 UTF-16→码点换算拿
  `plain_doc` 当已打文本代理逐字数字宽。已打
  「测😀」一次退格发 `("", -2)`，adapter 按原文
  「试测」数满 2 单位，后端删 2 字，打对的「测」
  被连带删除且错字残留。
- **等长替换不可见**：选中末尾错字改打正确字时
  `growLength=0`，QML `if (growLength)` 门控根本
  不通知后端——下 pane 全对、后端仍记错字且不触发
  完成判定，必须删掉重打。

## 决策

- **已打文本镜像 `TypingState.typed_text`**：下 pane
  实际文本（含超打部分）的状态镜像，每次提交按
  `typed[:begin_pos] + text` 更新；`TotalCharsSet`
  与 char_count 同口径归零，`clear()` 同口径不清
  （QML 异步删除事件靠它对齐）；回放等价性纳入
  `states_equal`。旧状态只有 char_count 无镜像时
  按 plain_doc 前缀补齐（最佳努力）。
- **计分钳制**：`char_count = min(len(typed_text),
  total_chars)`（total>0 时）。超打不计分、不进
  history/totals；删超额字不动计分区间，再删才
  回退。删除只清计分区间内真正被删位置的
  phrase 标记与提交时刻。和弦逻辑击键按钳制后
  计分增量计。
- **错字数不变式收口**：每次提交末尾
  `wrong_char_count = 前缀和[char_count-1]`（或 0），
  删除/替换/追加同口径，字准恒在 [0,100]。
- **完成判定统一收口**：不再只在追加分支判定；
  等长替换改对末字、删超额字回到全文长度同样
  完成（末字正确口径不变）。
- **删除换算按镜像字宽**：adapter 的 UTF-16→码点
  换算走 typed_text 尾部实际字宽，镜像为空时回落
  plain_doc 前缀。
- **QML 等长替换上报**：`growLength===0` 且文本
  变化时按公共前缀 diff 取替换尾段上报
  （growLength 仍为 0，后端按尾段位置回算）；
  纯追加/删除路径不变，中间光标编辑的回滚不变。

## 验证

- 新增 `tests/test_adr687_committed_text_truth_closure.py`
  8 则：删除错字回算、超打钳制（含 history charNum）、
  删超额不回退计分、等长替换回算+完成、只改末字
  完成、星平面退格只删一字（adapter 真实形态）、
  编辑序列回放等价、QML 门控静态断言。
- `test_slice_typing.py` 旧「回改不更新错字数」注释
  同步新契约并加断言。相关套件与全量见提交信息；
  ruff check/format 过。无界面变化（计分真相修正，
  走既有展示面；QML 只改事件上报门控）。

## 已知局限

- typed_text 镜像与下 pane 文本同量级（粘贴超大
  文本时镜像同大）；事件日志本就存提交文本，未另
  设上限，超打文本的物化面与 QML 侧一致。
- 等长替换的 char_stats 不累积（替换分支历来不
  累积，口径不变）；替换是否应计入字符统计留待
  产品口径决定。
- 两处乱序仍按码点切分（typing_adapter
  shuffle_and_prepare、bridge 分片全文乱序）是
  ADR-659 字素簇口径的漏口，下一轮候选。
