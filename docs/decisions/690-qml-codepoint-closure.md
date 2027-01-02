# ADR-690: QML 码元切字收口——用户文本取字/截断/计数归码点单点

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `src/qml/helpers/CodePointText.js`（新建单点）、
> `src/qml/typing/TypingZitiHint.qml`、
> `src/qml/typing/LowerPane.qml`、
> `src/qml/typing/TypingShareFormatter.qml`、
> `src/qml/upload/UploadContentArea.qml`、
> `src/qml/upload/UploadSubmitHandler.qml`、
> `src/qml/helpers/TextSourceBehaviors.js`
> 前置：ADR-687 已提交文本真相、ADR-689 乱序面字素簇。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内），无新评审（Copilot 评审
> 2026-12-08 一条、review comments 0）；voyager SSH 连接
> 超时（banner exchange timeout），待推积压不变
> （typetype 75e2d28..91c44e5 + 本轮、hub c525c27..f2fb7b6）；
> texts/hub PR 未查（PAT 无权限）。

## 背景

JS 字符串 `length` / `charAt` / `substring` 是 UTF-16 码元
口径：星平面字（CJK 扩展 B 起的生僻字、emoji）占两码元。
后端 Python `str` 是码点口径，字提示方案解析也按码点存键
（`len(char) == 1`），但 QML 侧多处直接按码元切用户文本
（探针按 JS 语义实测旧口径）：

1. **字提示取字**（`TypingZitiHint.refresh` 的
   `upperText.charAt(cursorPos)`）：光标落在星平面字上时
   取到孤立高代理 U+D840，后端按完整字存的提示永远查不到
   ——字提示正是为生僻字而设，星平面生僻字恰好全灭。
2. **等长替换公共前缀**（`LowerPane` ADR-687 的 diff）：
   两星平面字共享高代理（如 U+20000 → U+20001）时前缀停在
   高代理之后，diff 尾段是孤立低代理 U+DC01，上报后端
   即损坏文本。
3. **上传截断与计数**（`UploadContentArea` /
   `UploadSubmitHandler`）：上限 10000「字」按码元计，星
   平面字算两个；截断点落在代理对中间时产出孤立代理，
   损坏文本进入上传。
4. **预览截断**（`TextSourceBehaviors.cardContent` 前
   1000 字）：同理可切出孤立代理进预览卡。
5. **发文字数**（`TypingShareFormatter` 的 `text.length`）：
   星平面字算两个，与后端/机器人按码点的字数对不上。

ASCII 标识面（日期、指纹、ref、路径首字符）不受影响，
不在本轮范围。

## 决定

1. **码点单点** `src/qml/helpers/CodePointText.js`
   （`.pragma library`）：`codePointCount`（后端 `len`
   口径）、`charAtUnit(text, unitPos)`（接受 Qt 光标的
   码元位置、返回完整码点，落在低代理时吸附回对起点）、
   `truncateToCodePoints`（截前 N 字绝不拆对）、
   `commonPrefixUnits`（公共前缀码元长，边界不落对内）。
2. **五处接线**全部改走单点（见范围列表）；上传上限、
   计数显示与提交校验三处同改码点口径，口径一致不再
   出现「计数没超、提交被拒」或反之。
3. **不变式**：无星平面字的文本（绝大多数中文练习）所有
   结果与旧码元口径逐字一致；光标位置仍是码元口径，
   不动 Qt 侧契约。

## 已知局限

- 字素簇（组合符/ZWJ 序列）在 QML 侧仍按码点切：预览
  截断可能切在簇中间（显示问题，不产孤立代理）；簇级
  口径在后端单点（ADR-659/689），QML 不复制一份。
- `UpperPane` 退格回滚阈值按码元数删字（星平面字算
  两字、略早触发滚动），属滚动手感不涉文本真相，未改。

## 影响

- 星平面生僻字字提示可查、等长替换上报完整字、上传/
  预览截断不产孤立代理、发文字数与后端一致。
- 5 则收口测试（`tests/test_adr690_qml_codepoint_closure.py`，
  QJSEngine 实跑单点 + 接线静态锁死）。
- 无界面变化（布局与文案不变），不附截图。
