# ADR-079: Phase 4 载文结果处理组件化——六路 Connections 抽成 TypingLoadResultHandler（Phase 4-part8）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

Phase 4-part1 至 part7（ADR-072 至 078）抽出状态条、快捷键、
字体配置、通知、发文格式、结束处理与分片导航触发后，
`TypingPage.qml` 首个（不守卫 `active` 的）Connections 仍混写着
载文结果处理子系统：`onTextLoaded`、`onTextLoadFailed`、
`onWenlaiLoadFailed`、`onAiTextPartial`、`onAiTextFailed`、
`onLocalArticleSegmentLoadFailed` 共六路处理。其中四类失败处理
是逐字相同的三行（`loadErrorMessage` 回写、
`handleTextLoadFailed`、标题不同的 `notifyError`），只有标题
不同；它是页面里最后一处成组重复的载文处理代码，适合按同一模式
整体抽出：本轮后页面不再残留任何载文失败标题直写与六路处理分支，
只剩组件实例、三路信号接线与 Connections 转发。

## 决策

- 新增 `src/qml/typing/TypingLoadResultHandler.qml`（qmldir 注册），
  六路分发与失败标题判定整体迁入，行为逐字保留：
  - `handleLoaded(text, textId, sourceLabel)`：原样转发
    `loaded` 信号；`applyLoadedText`、`refreshZitiHint` 与
    `textId` / `sourceLabel` 的条件回写是动作执行，仍在页面接线
    （与 ADR-077 分片结果收集留在调用方的划分一致）；
  - `handleLoadFailed(kind, message)`：`kind` 取值
    `text` / `wenlai` / `ai` / `local`，按 kind 映射标题
    （载文失败 / 晴发文加载失败 / AI 文本生成失败 /
    本地文章加载失败，未知 kind 回退通用标题）后统一发
    `failed(title, message)`；页面接线只做一次
    `loadErrorMessage` 回写、`handleTextLoadFailed` 与
    `notifyError`，原四处逐字相同的三行收敛为一路；
  - `handleAiPartial(text, aiTextLoading)`：加载中转发
    `aiPartial`，否则静默丢弃；调用方在 `appBridge` 为空时
    传入 `false`，与原 `appBridge && appBridge.aiTextLoading`
    守卫等价。
- 组件接口收敛为**判定输入参数与信号**，不直接碰 `appBridge` /
  `upperPane` / `lowerPane` / `typingPage` / `typingNotifier`
  （与 ADR-072 至 078 惯例一致）；多参信号带类型声明
  （`loaded(string, int, string)` 与 Bridge
  `textLoaded(str, int, str)` 一致），无类型多参信号会被
  qmllint 报语法错误，本轮初版即因此修正。
- 调用方改动只做机械替换，不改语义：页面载文 Connections 六路
  一律改调组件函数；`active` 不守卫的语义不变（异步载文完成时
  页面非活跃仍处理，否则 `readOnly` 卡死）；失败标题的 `qsTr`
  由页面移到组件内，源文字符串不变。
- `TypingPage` 行数 554 → 564 行：六路内联处理省下的行数少于
  组件实例与三路信号接线新增的行数，行数不是本轮目标——判定
  逻辑与四处重复彻底离页才是。
- 受影响的既有测试随接线同步更新（不是放宽断言）：通知测试的
  `notifyError` 计数由 4 改为 1（一路 `onFailed` 接线），四类
  标题断言改为组件内映射断言与页面零直写断言；新测试
  `tests/test_qml_typing_load_result_handler.py`（3 测）锁死组件
  信号、全部 kind 标题映射、AI 局部守卫、页面三路接线与六路转发。

## 不做

- 本轮不动其余 Connections（光标/字帖、历史与结束、LowerPane
  焦点、工具栏、分片状态）与 `onActiveChanged` 焦点恢复
  （留待后续批次）。
- 不把载文动作（`applyLoadedText`、清 pane、通知展示）收进组件：
  组件保持无副作用的分发与标题判定，动作执行仍在调用方。

## 验证

- `ui_probe` 冒烟：46 个目标（新增组件 1 个），加载失败 0、绑定环
  0、警告 1；唯一警告位于 Main.qml（既有 `propertyCache.append`
  警告，part6 轮次基线对照同样存在）；TypingPage 与新组件均为
  0 消息。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- `qmllint`：新组件 0 警告；`TypingPage` 0 警告（仅 Info 级
  `Unqualified access`，为全页既有上下文属性模式）。
- 新增 `tests/test_qml_typing_load_result_handler.py`（3 测）：组件与
  qmldir 注册、三信号与全部 kind 标题映射、组件不引业务对象、
  页面三路信号接线齐全与动作对应、六路转发齐全、页面四类失败
  标题零直写；连同既有 typing 组件测试与 QML 页面测试共 45 测通过。
- ruff：新测试文件 check 与 format check 均通过；改动的通知测试
  文件无新增违规（其 `re.M` 别名告警为既有，分片导航测试同类
  告警亦然，本轮未动相关行）。
- 全量 pytest：见提交信息中的基线比对结果；失败集与
  `fail_after.txt` 基线逐项比对无新增失败（既有环境性失败）。
- 环境修复（与本轮改动无关）：本轮初全量收集因缺系统
  `libEGL.so.1` 中断；`hidden_files/qtlibs/` 为断链（VM 替换后目标
  丢失），按 ADR-043 既有做法从 apt 缓存恢复 `libegl1` /
  `libegl-mesa0` 系统包后冒烟与全量恢复正常。

## 后续

- 载文结果处理组件化至此收尾；下一 Phase 4 批次按同一模式
  处理跟打页剩余的更大单元（如 `onActiveChanged` 焦点恢复收敛
  或剩余 Connections 收敛），不再以载文结果为单位开新批次。
