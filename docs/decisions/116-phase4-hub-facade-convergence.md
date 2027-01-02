# ADR-116: Phase 4 载文中心薄转发函数区收敛——页面具名函数清零（Phase 4-part45）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

ADR-115 收口上传页时点名下一轮评估载文中心薄转发函数区收敛或分发
瘦身；评估结论是先做薄转发收敛。TextLoadHubPage 在 part27 / part28
之后仍持有 14 个薄转发函数：loadCurrentSource / loadSlicePrefs（分派）、
_syncToCurrentList / selectListItem / itemDisplay*（4）/ progressKeyType /
progressIdentifier / checkProgress / continueLastProgress（选择与展示）、
currentSourceLoading / canLoad / canContinue（就绪判定）。它们已不含任何
本体逻辑，全部调用点都在页面自身的信号接线与绑定里——转发层本身就是
最后一层可删的间接层。分发瘦身（Nuitka 打包体积）与本轮无关，留待后轮。

## 决策

- HubSelectionHandler 新增信号化选择入口 applySelection(source,
  originalIndex)（qmldir 与组件文件不变，无新组件文件）：
  包住 selectListItem()，改以信号回页面——选中发 selectionApplied
  （source / selected / statusMessage / needsPreview / previewId 五参，
  source 透传点击来源，供页面预览分支原样调 SrcBehav.startPreview，
  不可偷换为 currentSource）、越界发 selectionCleared、去重不发信号。
  selectListItem() 本身的返回值契约不变，仍供组件内复用与旧测试。
- TextLoadHubPage 删除全部 14 个薄转发函数，页面具名函数清零（剩余
  function 均为信号接线内的匿名回调）：
  - 激活接线与刷新接线直接调 hubLoadDispatcher.loadCurrentSource() /
    loadSlicePrefs() 并按返回值执行赋值（分派胶水因此在两处接线各
    出现一次，各 4 行，接受重复——收进组件会要求组件写页面属性，
    违反组件不直写页面属性的约定）；
  - 同步由桥接接线直调 hubSelection.syncToCurrentList() 并按返回值
    赋值；展示与进度 key 由各绑定点直调 hubSelection.card*() /
    progressKey()；进度检查由各调用点直写 hasProgress =
    hubSelection.checkProgress()；继续进度由调用点直调
    hubSelection.continueLastProgress()；
  - 就绪判定由 readyForLoad 绑定与各 panel 输入直调
    hubLoadDispatcher.canLoad() / currentSourceLoading() / canContinue()。
- 七组 hub 组件文件头中指向已删页面函数的旧注释同步改指组件方法
  （HubLaunchHandler / HubHeaderBar / HubRightPanel / HubActionBar /
  HubActivationHandler / HubBridgeSync / HubProgressRestoreDialog，纯注释，
  无行为变化）。

## 陷阱与修正（本轮实测，须逐字保留）

- 信号参数遮蔽页面同名属性：selectionApplied 的 statusMessage 参数
  与页面 statusMessage 属性同名，接线里裸写 `statusMessage =
  statusMessage` 是对参数的自赋值、页面属性纹丝不动；必须写
  `root.statusMessage = statusMessage`。同理检查其余接线赋值：selected /
  previewContent / errorMessage / hasProgress 均无同名参数，可裸写。
- 预览分支的来源入参必须是点击来源：原 selectListItem 胶水调
  SrcBehav.startPreview(appBridge, source, previewId)，source 是点击
  入参而非 currentSource；信号若不透传 source，页面只能用
  currentSource 替代，在切源竞态下语义不等价——故 selectionApplied
  必须带 source 一参。
- 冒烟 1 条警告的归因：本轮冒烟 95 目标 0 失败 0 绑定环 1 警告
  （RinUI Base_QMLTYPE_84 的 enabled 成员覆盖警告，无目标路径）；
  在 git stash 干净树（part44）上重跑冒烟同样 1 警告，证实为既有
  环境性警告、非本轮引入；part44 ADR 记的 0 警告应为当次运行 variance，
  不以此为回归门禁，门禁以“干净树对照一致”为准。
- 测试的 _code() 会剥离 // 注释：新测试里截取 applySelection 函数体
  时不可用注释行作边界，改用下一个函数名 `function cardTitle()` 作界。

## 不做

- 不改选择查表、去重守卫、预览分支三条件、进度检查守卫、分派
  顺序、偏好归一化、就绪判定与超时定时器的任何语义；
- 不碰跟打页、上传页、设置页、个人中心页、薄弱字页与三仓
  （open-typing-texts / ott-source-hub）；分发瘦身留待后轮。

## 验证

- ui_probe 冒烟：95 个目标（无新组件文件，数量不变），加载失败 0、
  绑定环 0、警告 1（干净树对照同样 1 条，见上文陷阱）。
- `tools/ui_probe/lint.py` 全树扫描：Connections 内 Window 附加属性
  引用 0 条。
- 新增 tests/test_qml_hub_selection_handler.py::test_component_apply_selection_signals
  （信号签名、越界 / 去重 / 选中三路、信号入口不写页面属性）；
  既有 12 个 hub 相关测试文件的页面契约断言同步迁移（转发函数名
  改指组件方法 / 信号入口，页面具名函数清零断言）；目标测试合跑
  79 过，ruff check / format 通过。
- 全量 pytest：28 failed、1794 passed、4 skipped、6 errors（合计 1832 测，
  较 part44 的 1831 测 +1，即本轮新增 1 测且通过）；失败节点 34 个，与
  fail_after.txt 基线 34 节点逐项一致、无新增失败（较 part44 轮次的
  29 节点多出的 5 个均为基线内 ui_probe 场景 / 隔离类抖动节点，
  part44 轮次恰好通过、本轮复现为失败，属既有环境性失败，见上文陷阱）。
  细节见 hidden_files/full_run_phase4_part45.txt。

## 后续

- 载文中心页至此只剩状态、组件实例、信号接线与别名转发，Phase 4
  的 UI 组件化在页面层全部收口；页面层再无可抽取的函数区。
- Phase 4 下一轮评估分发瘦身（Nuitka 打包体积），不与本轮混做。
