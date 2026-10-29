# ADR-088: Phase 4 载文中心桥接同步接线组件化——抽成 HubBridgeSync，页面只剩实例与信号接线（Phase 4-part17）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part16（ADR-087）把 TextLoadHubPage 的启动编排抽成
HubLaunchHandler 后，页面仍持有两组 AppBridge Connections：第一组以
`root.active` 为开关，管本地/练单器同步（列表到达与失败、段加载、
内容预览、删除/重命名回流，12 个处理器）；第二组常驻联邦接线不依赖
active。ADR-087 的“后续”把第一组列为下一轮候选的完整子系统。本轮
按同一模式落地第一组：守卫与标题回退迁入组件，页面只做信号动作执行。

## 决策

- 新增 `src/qml/hub/HubBridgeSync.qml`（qmldir 注册 `module hub`，
  与 HubLaunchHandler 同目录，因为它属于载文中心而非跟打页），
  第一组 Connections 整体迁入，行为逐字保留：
  - 输入一律由页面以属性供给，不直引页面属性与面板实例：
    `bridge`（只作 Connections target，不调其方法；删除/重命名成功
    后的 `loadLocalArticles` 仍在页面接线里调）、`active`（既是
    Connections 的 `enabled` 开关，也是各处理器内原
    `if (root.active ...)` 守卫的等价条件——原块本就双重守卫，
    逐字保留不合并）、`currentSource`（列表/预览类处理器各守各的
    来源，本地与练单器不可合并）、`selectedItem`（只用于段标题回退）；
  - 判定在组件、动作在页面：组件发八路信号，页面接线执行——
    `localArticlesLoadedRequested` / `localArticlesFailedRequested`
    （列表整形仍在页面的 `_syncToCurrentList` 里，组件只转发原始
    数据；原样塞 bridge 原始数据时列表项没有 title/subtitle/raw
    三件套，ListModel.append 遇 undefined 成员会警告且不建 role，
    词库点了没反应——整形点不动）、`trainersLoadedRequested` /
    `trainersFailedRequested`、`segmentLoadedRequested`（标题已在
    组件内解析：段自带 title 用段标题，否则本地段用 articleTitle、
    练单器段用 trainerTitle）、`segmentFailedRequested`、
    `previewLoadedRequested`（content 已在组件内做 `|| ""` 归一化）、
    `localArticleMutationRequested`（删除与重命名两路原体逐字相同，
    合并为一路；本地段与练单器段的成功/失败两对原体除标题回退外
    也逐字相同，各合并为一路；合并点均在组件文件头注明）；
  - 预览处理器保留原早返回写法（`if (!active || 来源不符) return`），
    不改写为与其它处理器相同的 `if` 包裹形——守卫形态是语义。
- 页面改动只做机械替换：删第一组 Connections，增一处组件实例与
  八路信号接线；接线体逐字搬运原处理器体（列表整形调用、属性写入、
  checkProgress、删除/重命名成功后的重载）。
- 既有测试同步：新增 `tests/test_qml_hub_bridge_sync.py`（7 测）：
  组件与 qmldir 注册、12 个处理器齐全与来源守卫、八路信号声明、
  组件不直写页面属性/不调桥接方法、标题回退与预览归一化、页面
  实例绑定与八路接线齐全且无第一组处理器残留。
- 页面行数 1119 → 1093 行（删第一组 Connections，增实例与接线）。

## 不做

- 不动常驻联邦 Connections（不依赖 root.active，含
  federatedContentLoading 清理与跨页面失败回流）与 addRepoDialog
  内的订阅 Connections：它们不是本组“active 开关的本地/练单器
  同步”接线；
- 不改守卫与时序：enabled 开关、处理器内双重守卫、预览早返回、
  段标题回退、删除/重命名成功后重载均不变；
- 不合并本地与练单器的来源守卫、不把列表整形迁入组件（整形点
  在页面 `_syncToCurrentList`，动它会改动练单器警告修复的语义）；
- 不碰 TypingPage 的同名接线与 SettingsPage。

## 验证

- ui_probe 冒烟：新组件自动纳入目标（按 qmldir/目录发现），加载
  失败与绑定环见提交信息；HubBridgeSync 与 TextLoadHubPage 均加载成功。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- 新增 tests/test_qml_hub_bridge_sync.py 7 测通过；ruff 新/改测试文件
  check 与 format check 均通过。
- 全量 pytest：见提交信息；失败节点集按节点 ID 与
  `fail_after.txt` 基线及上一轮 part16 全量结果逐项比对无新增失败
  （既有环境性失败）。

## 后续

- 载文中心剩余大块：选择与展示函数（selectListItem /
  itemDisplay* / checkProgress / continueLastProgress）、常驻联邦
  Connections、对话框群；下一轮按同一模式评估其中一个完整子系统，
  或转入分发瘦身（Phase 4 后段）。
