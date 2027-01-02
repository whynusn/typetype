# ADR-087: Phase 4 载文中心启动编排组件化——抽成 HubLaunchHandler，页面只剩实例与信号接线（Phase 4-part16）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part1 至 part15（ADR-072 至 086）把 TypingPage 抽到只剩
组件实例、薄转发接线与布局编排后，`TextLoadHubPage.qml`（1235 行）
成为最大的未组件化页面。其启动编排是一组互相咬合的具名函数：
`buildLaunchRequest`（四来源请求组装）→ `startTypingFromRequest`
（按 launchKind 分发）→ `startSegmentedSource` /
`startFederatedEntry` / `startMaterializedText`（三路启动）→
`setupSliceCriteria`（切片参数两路桥接调用），另有
`loadSelectedItem` / `startCustomTyping` 两个入口。它们直接读写
页面属性与三个面板（sliceSettingsPanel / sliceCriteriaPanel /
textLoadPanel），是载文中心最核心、也最不敢动的一段逻辑。

## 决策

- 新增 `src/qml/hub/HubLaunchHandler.qml`（qmldir 注册 `module hub`，
  页面新增 `import "../hub"`；不在 typing 目录下，因为它属于载文
  中心而非跟打页），七个函数整体迁入，行为逐字保留：
  - 输入一律由页面以属性供给，不直引面板与 appBridge：
    `bridge`（只作空守卫，不调其方法）、`currentSource` /
    `selectedItem` / `itemTitle`（页面以 `root.itemDisplayTitle()`
    供给）、`sliceModeChecked`、自定义三件套（页面绑定时做
    `||` 回退：sourceKey 回退 `"custom"`，sourceLabel 回退
    “自定义文本”）、分片三件套（sliceSize / startSlice /
    totalSlices）、达标十二项（conditionChecked / keyStrokeMin /
    speedMin / accuracyMin / passCountMin / onFailAction /
    autoDecreaseEnabled / keyStrokeDecrease / speedDecrease /
    accuracyDecrease / advanceMode / fullShuffleChecked）；
  - 判定在组件、动作在页面：组件发十路信号，页面接线执行——
    `launchError`（写 errorMessage；未知来源的 build 回退仍静默
    返回 null，与原行为一致）、`clearPendingRestoreRequested`、
    `sliceCriteriaRequested(saveCriteria, setCriteria)`（两路
    入参以对象承载；save 的 onFailAction 不受 criteriaOn 门控，
    set 的在 criteriaOn 为假时为 `"none"`，与原两路逐字一致）、
    `navigateRequested`、`federatedLoadingRequested`（busy 置位 +
    超时定时器重启；分片联邦分支在 navigate 之后、inline 分支
    在 navigate 之前发射，与原两路顺序一致）、四路启动信号
    （segmented / federatedSegmented / federatedInline /
    materialized，入参对象已含钳制后段号、全文覆盖、sliceOpts
    与恢复进度 JSON，页面接线在 Qt.callLater 里调桥接方法，
    与原 callLater 时序一致）；
  - 入口 `launch(rp)` / `launchCustom(rp)` 对应原
    `loadSelectedItem` / `startCustomTyping`（同一路径）。
- 页面改动只做机械替换：删七个启动函数，增一处组件实例与
  信号接线；六处调用点（继续进度 2、双击条目 1、载入跟打按钮 1、
  进度恢复弹窗 3 处中的 startCustomTyping / build + start /
  loadSelectedItem）全部改为组件入口；`navigateToTyping` /
  `currentSourceLoading` / `readyForLoad` 不属于启动编排，留在页面
  （替换区间初版曾误删三者，既有桥接契约测试当即失败，已逐字
  恢复并经 diff 核对与原版一致——区间替换必须先清点区间内所有
  成员，不能只按函数名清单删）。
- 既有测试同步：`test_qml_pages.py` 的启动器测试改为断言组件
  持有启动函数、页面走组件入口、组件不直读面板分片属性；新增
  `tests/test_qml_hub_launch_handler.py`（7 测）：组件与 qmldir
  注册、请求组装四路分支与失败消息、save/set 参数差异、启动三路
  语义（钳制 / 全文覆盖 / sliceOpts / 达标门控）、不直引业务对象、
  页面实例绑定与十路接线齐全且无启动函数残留。
- 页面行数 1235 → 1119 行（git diff +103/−219：删启动函数与
  旧调用点，增实例与接线，恢复 navigate / currentSourceLoading /
  readyForLoad）。

## 不做

- 不动选择、展示、进度恢复判定与两路 AppBridge Connections：
  它们不是启动编排，仍留在页面；
- 不改守卫与时序：bridge 空守卫、rp 为空才清待恢复进度、
  联邦 busy 与超时定时器的置位/重启点、callLater 延迟调用均不变；
- 不合并 save/set 两路切片参数调用：两路入参差异（onFailAction
  门控、advanceMode / fullShuffle 仅 set 有）是语义，不是重复；
- 不碰 SettingsPage 与 TypingPage 的同名接线。

## 验证

- ui_probe 冒烟：56 目标（新增 HubLaunchHandler 一个目标），
  加载失败 0、绑定环 0，警告 1（与真基线同类同源，Main.qml
  既有 propertyCache 警告）；HubLaunchHandler 与
  TextLoadHubPage 均加载成功。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- qmllint：HubLaunchHandler 0 警告；TextLoadHubPage 仅 Info 级
  既有继承环提示（与 part15 时一致）。
- 新增 tests/test_qml_hub_launch_handler.py 7 测与
  test_qml_pages.py 启动器测试同步更新后，目标测试 17 测通过；
  ruff 新/改测试文件 check 与 format check 均通过。
- 全量 pytest：见提交信息；失败节点集按节点 ID 与
  `fail_after.txt` 基线逐项比对无新增失败（既有环境性失败）。

## 后续

- 载文中心剩余大块：选择与展示函数（selectListItem /
  itemDisplay* / checkProgress / continueLastProgress）、两路
  AppBridge Connections、对话框群；下一轮按同一模式评估
  其中一个完整子系统，或转入分发瘦身（Phase 4 后段）。
