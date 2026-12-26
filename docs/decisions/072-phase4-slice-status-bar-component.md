# ADR-072: Phase 4 首个组件化——跟打页分段状态条抽成 SliceStatusBar（Phase 4-part1）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

Phase 3b 已宣告完成（ADR-071，part50），本轮起进入 Phase 4（UI
组件化、跟打页重做、分发瘦身）。`TypingPage.qml` 约 918 行，其中
分段状态条是一块内联 Rectangle：展示逻辑（主/副文本、达标条件、
达标次数）与段间导航按钮（上一段/随机段/下一段）混写在页面里，
且直接读取 `appBridge`。它是跟打页内聚最完整、依赖最清晰的一块，
适合作为 Phase 4 的第一个组件化里程碑。

## 决策

- 新增 `src/qml/typing/SliceStatusBar.qml`（Rectangle 根，与
  `ScoreArea` 等 typing 组件同目录、同 qmldir 注册方式），
  原内联块整体迁入，视觉与行为逐字保留：
  - 副文本为空时仍显示兜底文案“分段模式下的成绩仅本地记录，
    不提交排行榜”；达标次数、段号按钮的启用/可见规则不变。
- 组件接口收敛为**展示属性 + 导航信号**，不直接碰 `appBridge`：
  属性 `primaryText / secondaryText / criteriaText / passCount /
  sliceMode / sliceIndex / totalSliceCount`；信号
  `prevSliceRequested / randomSliceRequested / nextSliceRequested`，
  由 `TypingPage` 接信号后转发 `appBridge.loadPrevSlice /
  loadRandomSlice / loadNextSlice`。
- 可见性（仅分片模式显示）与外层 Layout（上下边距 8、高度 40）
  仍由调用方控制，与 `ScoreArea` 等 typing 组件的惯例一致——
  组件不管自己在页面布局里的占位，只管条内展示与交互。
- `TypingPage` 保留 `sliceStatusPrimaryText() /
  sliceStatusSecondaryText()` 两个派生函数，改作组件属性的
  供给方；页面行数 918 → 825 行。

## 不做

- 本轮不动字帖提示条（zitiHintBar）、底部合计条等其余内联块：
  逐块抽取、逐块验收，不把跟打页重做做成一次性大改。
- 不碰 `../components` 与 `QQC` 两条既有 unused-import（基线
  即有，qmllint 实测抽取前后同类告警未新增）。

## 验证

- `ui_probe` 冒烟（mock bridge，离屏加载全部 QML）：35 个目标
  （新组件计入发现覆盖），加载失败 0、绑定环 0、警告 0；
  其中 `SliceStatusBar.qml` 与改动后的 `TypingPage.qml` 均 0
  错误 0 警告。注意：勿手动设 `QT_QPA_PLATFORM=offscreen`，
  该平台插件在本机因缺 `libEGL.so.1` 导入失败；harness 默认
  平台路径可正常工作（本轮实测）。
- `qmllint`：改动文件无新增告警类别（RinUI 类型未解析的 Info
  噪声与未改动的 ToolLine 同源；TypingPage Info 行数 186 → 165，
  减少量即迁出块的噪声）。
- 新文件 `qmlformat` 干净（与同目录 ScoreArea 一致的风格）；
  TypingPage 本体不整体重排，保持最小 diff。
- `tools/ui_probe/lint.py` 全树扫描：0 违规。
- 新增 `tests/test_qml_slice_status_bar.py`（6 测）：组件声明
  的属性/信号与页面实例绑定一一对应、信号处理转发到
  appBridge、组件代码不引 appBridge、页内无旧内联块残留。
- 全量 pytest：1592 过、4 跳过、26 失败、3 ERROR；失败集与
  `fail_after.txt` 基线逐项比对——全部为基线项，无新增归因
  失败；基线中 5 项 ui_probe 测试（冒烟/隔离/场景自检）本轮
  实际通过，属基线收窄而非回归（见提交信息）。

## 后续

- 下一 Phase 4 批次按同一模式抽取 zitiHintBar 或 typingTotalsBar；
  真机（app_run）与全场景类测试仍为基线失败项，随环境改善
  再复查，不归因于本批。
