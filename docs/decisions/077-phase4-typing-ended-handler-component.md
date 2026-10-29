# ADR-077: Phase 4 跟打结束处理组件化——onTypingEnded 分支判定抽成 TypingEndedHandler（Phase 4-part6）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

Phase 4-part1 至 part5（ADR-072/073/074/075/076）抽出状态条、快捷键、
字体配置、通知与发文格式后，`TypingPage.qml` 的 `onTypingEnded` 仍是
页面内最后一块内聚完整的判定子系统：约 50 行内混写分片结算三路
（fail 降击重打 / pass 不降击重打 / advance 推进或重打当前段）、
晴发文自动分段推进、正常模式复制成绩三类分支，外加三处逐字相同
的清 pane 代码块。它不属于页面布局编排，适合按同一模式整体抽出：
本轮后页面 `onTypingEnded` 只剩分片结果收集与判定委托，不再残留
任何结果分支判定；清 pane 重复代码收敛为一处辅助函数。

## 决策

- 新增 `src/qml/typing/TypingEndedHandler.qml`（qmldir 注册），原
  `onTypingEnded` 的全部分支判定整体迁入 `handleEnded(sliceMode,
  isWenlaiActive, wenlaiSegmentMode, sliceResult, onFailAction)`，
  行为逐字保留：
  - 分片模式：`sliceResult === "fail"` → `sliceFail`；`"pass"` →
    `slicePass`；其余（advance）→ `onFailAction !== "none"` 时
    `sliceAdvanceNext`，否则 `sliceAdvanceReload`；
  - 非分片且晴发文自动分段（`wenlaiSegmentMode === "auto"`）→
    `wenlaiAutoNext`；其余 → `normalFinish`。
- 组件接口收敛为**判定输入参数与信号**，不直接碰 `appBridge` /
  `upperPane` / `lowerPane` / `typingNotifier`（与 ADR-072 至 076
  惯例一致）：分片结果的收集（`collectSliceResult` /
  `checkSliceResult`）与 `getOnFailAction` 的读取仍在页面完成——
  那是 appBridge 编排调用，不是分支判定；清 pane、重打、推进、
  复制成绩与成功通知一律由页面信号接线执行。
- 调用方改动只做机械替换，不改语义：页面 `onTypingEnded` 缩为
  分片分支收集结果后调 `handleEnded(true, ...)`、非分片分支调
  `handleEnded(false, ...)`（`appBridge` 为空时按原逻辑落入正常
  收尾）；三路分片结算共用的清 pane 动作收敛为页面辅助函数
  `_clearTypingPanes()`（下 pane 清空、上 pane 光标归 0 后清空，
  原三处代码块逐字相同）；advance 且 `onFailAction` 为 none 的
  原分支与既有 `handleRetypeRequest()` 逐字等价（只清下 pane、
  重载当前上 pane 文本、延迟同步 `lastText`），直接复用该函数，
  不再重复写一遍。
- `TypingPage` 行数 553 → 558 行：判定迁出节省的行数被信号接线
  与清 pane 辅助占去，但三处重复清 pane 代码合一、判定逻辑彻底
  离页——行数微增是接线显性化的代价，不是回退。

## 不做

- 本轮不动载文 Connections 的信号处理本身（`applyLoadedText`、
  `loadErrorMessage` 赋值、通知调用仍在页面），也不动
  `onActiveChanged` 焦点恢复与分片导航触发函数
  （`triggerPrevSegment` / `triggerNextSegment` /
  `triggerRandomWenlaiText`，留待后续批次）。
- 不把分片结果收集收进组件：`collectSliceResult` /
  `checkSliceResult` 是带副作用的 appBridge 编排，留在调用方，
  组件保持无副作用的纯判定。

## 验证

- `ui_probe` 冒烟：44 个目标（新增组件 1 个），加载失败 0、
  绑定环 0；唯一 1 条警告位于 Main.qml，基线（改动前 stash
  对照）同样存在，与本轮无关；TypingPage 与新组件均为 0 警告。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- 新增 `tests/test_qml_typing_ended_handler.py`（4 测）：组件与
  qmldir 注册、六信号与全部分支判定、组件不引业务对象、页面
  六路信号接线齐全与动作对应、页面 `onTypingEnded` 只剩收集与
  委托且无分支残留、三路清 pane 共用同一辅助；连同既有 typing
  组件测试共 29 测通过。
- ruff：新增测试文件 check 与 format check 均通过（`re.M` 别名
  已按规则改为 `re.MULTILINE`）；全仓 format check 332 文件通过
  的既有口径不变，新增/改动文件无告警。
- 全量 pytest：1616 通过、4 跳过、28 失败、6 错误；失败集与
  `fail_after.txt` 基线逐项比对——28 个 FAILED 与基线 FAILED 集
  完全一致，6 个 ERROR 与基线 ERROR 集同名，无新增失败（既有
  环境性失败：update_checker 等同源于环境代理，ui_probe 真机类
  同源于离屏环境）。

## 后续

- 跟打页结束处理组件化至此收尾；下一 Phase 4 批次按同一模式
  处理跟打页剩余的更大单元（如分片导航触发函数收敛或载文
  Connections 收敛），不再以结束处理为单位开新批次。
