# ADR-443: “布局自己会说话”新主线——源详情弹窗溢出布局修复（滚动区 + 操作行钉底）

<!-- 状态: accepted | 决策日期: 2026-11-23 | 最后验证: 2026-11-23 -->

> 日期：2026-11-23 ｜ 状态：已接受 ｜ 范围：typetype 客户端开源文库源详情弹窗（SourceInfoDialog）
> 前置：ADR-440（两弹窗盘点表 + R4 第一遍功能确认）、ADR-441（R4 第二遍删 8 条文字 + 2 条改布局表达）、ADR-442（R4 第三遍两下钻弹窗交互收口）；设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）。

## 背景

ADR-442 截图复核时发现的既有布局缺陷（本轮修复）：`SourceInfoDialog` 高度硬上限 460 px，内容列隐含高 390 px、实得 331 px，溢出 59 px；末行刷新按钮行被推到内容区之外、落在页脚区之后，像素上不可见——键盘用户能 Tab 到一个看不见的按钮，鼠标用户根本看不到刷新入口。健康状态三行、刷新频率行、所属订阅源一节均无条件显示，只有权利来源/状态两行与描述/许可行是条件显示——内容稍长的源都会溢出，内置源默认态必现。

这是布局本身在撒谎（R1 的反面）：信息在对象树里存在、在像素上不存在。修复按 R1——层级与关系由布局表达：标题固定在顶、信息区可滚、操作行永远可见；不靠加文字、不靠抬高上限。

## 决定

### 结构重组（SourceInfoDialog.qml，只改布局）

1. **标题区固定在顶**：源名 + tier 徽章行、分隔线不动，仍在滚动区之外——弹窗标题与当前源身份一眼可辨，不随滚动消失。
2. **中间信息区进 `QQC.ScrollView`**（新增 `objectName: "sourceInfoBodyScrollView"`，`Layout.fillWidth: true` + `Layout.fillHeight: true`，`clip: true`）：权利信息 / 健康状态 / 刷新频率 / 所属订阅源四区整体进滚动区；区内另起 `ColumnLayout`（`width: parent.width`，FontManagerDialog 同款），区内间距仍 10 px，与改前一致。内容超高时在区内滚，内容短时不出现滚动条、布局与改前一致。
3. **操作行钉在底部**：转圈 + 「立即刷新这个源」+「管理所属订阅」移出滚动区，作为外层内容列的末行、永远可见；原来把操作行顶到底部的 `Item { Layout.fillHeight: true }` spacer 删除——剩余高度由滚动区接管。
4. **460 px 高度上限不动**：小窗下的兜底是滚动，不是抬高上限；对话框宽高、标题、页脚均不动。
5. **文案零改动**：`qsTr(` 数量改前改后均为 24 处；刷新按钮、管理按钮、各字段标签原文案原样在位。
6. **交互接线不动**：Tab 顺序（刷新频率下拉框 → 刷新按钮）不变，滚动区不打断 Tab 链；Esc 关窗兜底仍在外层内容列上（ADR-442 J7）；刷新进行中禁用 + 转圈（ADR-442 K1）原样保留。

### 间距变化（唯一视觉差异）

内容列隐含高由 390 px 变为 380 px：原来外层列 7 处 10 px 间距，改后外层列 3 处 + 内层列 3 处共 6 处，少一处（spacer 占的那处）。操作行上移约 10 px，仍钉底；其余行位置不变。

## 几何对照（真机离屏探针，内置源默认态，窗口 1280×900）

探针 `hidden_files/screenshots/adr443/capture_adr443.py`（`geometry-before.json` / `geometry-after.json`）：

| 指标 | 改前 before | 改后 after |
|---|---|---|
| 对话框 | 440×460 | 440×460（上限不动） |
| 内容列（RinUI contentItem）y / h / implicitH | y=244、h=331、implicitH=390 | y=244、h=331、implicitH=380 |
| 刷新按钮场景坐标 | x=504、y=597、w=153、h=33 | x=504、y=538、w=153、h=33 |
| 页脚顶边 | y=599 | y=599 |
| 按钮底边 − 页脚顶边 | **+31 px（被盖住）** | **−28 px（完全可见）** |
| 滚动区视口 / 内容高 | 无滚动区 | h=175、contentHeight=224，**可滚 49 px** |
| 滚到底后 License 行场景 y | 559（视口外） | 510（视口内） |

## 截图对照（`hidden_files/screenshots/adr443/`）

- `sourceinfo-before.png`：改前——「License：CC-BY-SA-4.0」之后一片空白，「立即刷新这个源」「管理所属订阅」完全不可见，只有 Close。
- `sourceinfo-after.png`：改后默认态——两按钮完整可见于 Close 之上；滚动区内「所属订阅源」一行在视口边缘半切，提示下方还有内容。
- `sourceinfo-after-scrolled.png`：改后滚到底——「所属订阅源 / TypeType 内置文本源 / 内置文本库：离线静态短句 + 可选的中文维基文库 L1 规则源。/ License：CC-BY-SA-4.0」全部可见，操作行仍钉在底部不动。

离屏对话框背景透明、与下层重叠是已知离屏渲染 artifact（见 MEMORY），不是产品 bug。

## 探针发现（两处陷阱，已记入 AGENTS.md §8）

1. **`QQC.ScrollView` 没有 `contentY` 属性**：直接 `setProperty("contentY", 49)` 不报错——Qt 会静默创建一个不起作用的动态属性，读回是 49，但内容坐标一动不动（License 行场景 y 恒为 559）。滚动必须走 ScrollView 内部的 Flickable：`Driver.scroll_into_view`（按 `contentY`/`contentHeight` 找 Flickable 祖先）同款做法；滚到底后 License 行 y 559 → 510，截图随之变化。探针初版踩了这个坑，已改用 `scroll_into_view`。
2. **组件模式下 Dialog 打不开，内容布局不解算**：离屏组件模式加载 `SourceInfoDialog.qml` 时，滚动区内层列 effective `visible` 恒 False、`contentHeight` 恒为默认值 132，注入 `_repo`/`_status`/权利字段后也不增长——几何增长无法在组件场景里断言，只能由真机离屏探针的 before/after 对照证明。组件场景只断言滚动区结构接线（在位、`clip` 真、内容已接线 `contentHeight > 100`）与刷新按钮仍可用；`visible` 不断言（ADR-442 同款处理）。另：对话框内容在对象树里出现 3 份是 QObject 子级与可视子级两条路径走出的同一批对象（AGENTS.md 已记），`findChildren` 计数会数出 3 倍，个数不断言。

## 验证

- 目标测试：`tests/test_qml_no_labels_source_info_overflow.py`（新，8 则）与 3 个关联测试文件共 **38 passed**（新测试改前跑 5 fail / 3 pass，改后 8 pass；`ruff check` / `ruff format --check` 全过）。
- ui_probe：新组件场景 `component-source-info-overflow` **4/4 步全过**；ADR-442 组件场景 `component-source-info-pass3-interaction` **16/16 步全过**；`tests/ui_probe/` 套件 **19 passed / 3 failed**（3 个失败节点全部在 `fail_after.txt` 基线内，见下）。
- 全量测试与 `hidden_files/fail_after.txt` 基线逐项比对（本轮，`full_run_adr443.txt`）：**6223 passed / 3 failed / 0 errors**（268.49s），与基线逐项比对，**新增失败 0**（见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr443.txt`）：**6223 passed / 3 failed / 0 errors**（268.49s）。基线 `fail_after.txt` 为 34 个失败/错误节点；逐项比对：
  - passed 由 6189 增至 6223，+34：其中 +8 为本轮新增测试（`test_qml_no_labels_source_info_overflow.py`）；其余 +26 为基线环境节点本轮未复现（更新检查器网络测试等既有环境性波动，与 ADR-437–442 轮同款）。
  - 3 个失败节点全部在基线内：`test_app_run.py::test_real_client_boots_without_qml_errors`、`test_scenario.py::test_every_scenario_passes` 与 `test_scenarios_are_free_of_qml_noise`（基线中记为 ERROR，本轮记为 FAILED——同一批测试、同一环境根因，见下）。
  - 基线中另 31 个节点本轮未复现，属环境抖动（与 ADR-437–442 轮相同的波动口径）。
- ui_probe 套件 3 个失败节点全部在基线内：`test_app_run.py::test_real_client_boots_without_qml_errors`、`test_scenario.py::test_every_scenario_passes`、`test_scenario.py::test_scenarios_are_free_of_qml_noise`（基线中记为 ERROR，本轮记为 FAILED——同一批测试、同一环境根因：`app-open-library-dialogs-keyboard` 场景本轮装配成功但带 10 条既有 `TypingPage.qml` 参数警告，ADR-433 已记为既有；与 ADR-437–442 轮相同的波动口径）。
- **结论：新增失败 0，可提交。**

## 不改什么

- 功能逻辑：订阅/预览/刷新/信任流程、模型行结构、后端一律不动。
- 文案：本轮零文案改动；ADR-441 的删/改与例外保留原样，盘点消项测试仍全绿。
- 交互接线：Tab 链、焦点环、焦点回归、Esc 关窗、刷新进行中反馈均不动。
- 布局尺寸：对话框 460 px 上限、宽度 440 px、标题与页脚均不动；RepoConfigDialog 不动。
- ADR-439 遗留 I5（组头刷新 / 详情按钮的键盘等价）仍留待后续，不在本轮解决。
