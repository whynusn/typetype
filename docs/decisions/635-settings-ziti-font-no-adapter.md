# ADR-635: 设置页字提示/字体无适配器失败信号收口——刷新不再永久转圈、开关翻转回滚、增删不再静默

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：桥接无适配器失败信号（字提示列表/方案/导入/启用开关、字体加载/添加/删除、两个文件对话框入口）、新增 `zitiEnabledChangeFailed` 信号与 `ZitiSection` 承接
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）；ADR-630（两卡错误行与六路失败承接）、ADR-634（无适配器回失败同款，其已知局限点名本轮字提示）

## 背景

ADR-630 让字提示/字体六路失败进卡下错误行，ADR-632–634 把「无适配器必回失败信号」推广到更新检查、晴发文、本地长文/练单器/AI。复扫设置页两卡，容器 lane 未就绪（适配器为 None）时桥接仍静默返回，错误行承接齐全却永远等不到信号：

1. **字提示刷新永久停留**：QML `_requestZitiSchemes` 先置 `_refreshingSchemes=true` 再调 `loadZitiSchemes`，无回包则刷新按钮永久禁用、转圈永转（ADR-632 同款）。
2. **方案下拉与开关说谎**：选方案无回包时下拉显示新名、实际方案未换且不回滚；启用开关已在 QML 侧翻转，无状态变更信号回滚，与实际 `zitiEnabled=false` 不一致。
3. **导入/添加选完文件无事发生**：两个文件对话框入口不查适配器，用户选完文件才静默。
4. **字体空态门控失效、删除永久禁用**：加载静默时模型为空，对话框「暂无字体」与真空同貌（ADR-630 门控靠失败文案）；删除先置进行中标志，无回包则删除按钮永久禁用；添加静默。

生产装配里两适配器恒注入，本轮与 ADR-632–634 同为防御性口径（lane 未就绪/替身环境），不改变正常路径行为。

## 决定

**无适配器必回失败信号，进既有错误行；布局承接，不新增提示文字。**

1. **字提示四路**（`Bridge`）：列表/方案/导入各回既有失败信号；启用开关无专用失败信号，新增 `zitiEnabledChangeFailed(str)`——先发 `zitiStateChanged` 让 QML 把开关回滚到实际值，再发失败进错误行（`ZitiSection.onZitiEnabledChangeFailed`）。
2. **字体三路**：加载回 `fontsLoadFailed`，添加/删除回 `fontAdded/fontRemoved(false, …)`（删除回包同时清对话框进行中标志）。
3. **对话框入口先查适配器**：`openZitiFileDialog` / `openFontFileDialog` 无适配器时不打开对话框、直接报导入/添加失败，不让用户选完文件才发现无事发生。
4. `getZitiHint` 无适配器回空串口径不变（同步查询，与「无提示」同义）。

R4 三遍合并收口：第一遍功能确认即上表复扫；第二遍 UI 即失败信号进既有两条错误行（无删字、无新组件）；第三遍交互——错误行无可聚焦控件，焦点链一字未动，失败后重试入口都是现成控件（刷新/下拉/导入/管理）。

## 测试

新文件 `tests/test_settings_ziti_font_no_adapter.py`（7 则）：字提示三路失败、导入对话框先报失败、开关回滚信号序与实际值、字体三路失败、字体对话框先报失败、有适配器仍正常委托且不误报、QML 开关失败接线锚点。断言状态不断言文案（R5），失败文案只断言非空。既有 pin 同步：`test_adr614_mock_bridge_chain.py` 信号计数 160→161；`test_adr582_src_gaps.py` / `test_adr585_src_gaps.py` 六则对话框测试补适配器替身（无适配器时对话框不再打开，原断言会假绿）。

## 截图对照（R5）

脚本 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr635/capture_adr635.py`，新鲜沙箱 HOME，不走网络（置空桥接字提示/字体适配器后真实打开设置页并触发刷新与加载）。before 用改前 HEAD `4fae0c2`（独立 worktree）、after 用当前检出，同名 2 组：

- `settings-ziti-font-no-adapter-1280.png`：before 阅读字体卡下无任何错误（与正常同貌）；after 红色错误行「字体管理不可用」出现，不挤压卡内控件。
- `settings-ziti-no-adapter-1280.png`：before 字提示卡下无错误；after 红色错误行「字提示不可用」出现，刷新按钮可用（未永久禁用）。

开关回滚与对话框先报失败无法在真机场景注入时序，由单元测试覆盖；截图覆盖无适配器真实信号路径与两条错误行渲染。目视复核通过；两版 QML 消息均为 0 条。

## 决定

1. **无适配器回失败信号**（字提示四路、字体三路），空态只认成功回包、进行中标志必清。
2. **新增 `zitiEnabledChangeFailed`**，开关先回滚再报失败；其余复用既有信号。
3. **文件对话框入口先查适配器**，无适配器不打开、直接报失败。
4. **R4 三遍合并收口**，不再另开 ADR。
5. **文档同步**：`docs/reference/bridge-slots.md` 本就没有字体/字提示信号条目（ADR-630 已记录的既有缺口），本轮不补；ARCHITECTURE.md 未逐信号列设置页失败路由（既有口径），不同步。
6. **CHANGELOG**：Unreleased Fixed 追加一行。

## 验证

- 目标测试 `tests/test_settings_ziti_font_no_adapter.py` + `tests/test_settings_font_ziti_load_failures.py` + `tests/test_adr582_src_gaps.py` + `tests/test_adr585_src_gaps.py` + `tests/test_adr614_mock_bridge_chain.py` + `tests/test_qml_settings_ziti_section.py`：**182 passed**。
- `ruff check` 全仓通过；`ruff format --check`（改动文件）通过。
- 全量（`--source=src`，`hidden_files/coverage_adr635_full_run.log`）：**11222 passed / 2 failed / 1 warning**——2 则失败均为 ADR 索引未 `--apply`（本轮新 ADR 行未写入索引），`regen_adr_index.py --apply` 后 `--check` 通过、该文件 10 则单跑全过；有效全量 **11224 passed / 0 failed**（上轮 11217，+7 为本轮新增）；与空基线比对新增失败 0；src/ 19855 句 100%。
- hub / texts 本轮未动。
- 本阶段有界面变化（无适配器时两卡下出现红色错误行），截图对照见上。

## 已知局限

- 注册表（registry）簇无适配器仍静默：添加/刷新/移除/启停/钉扎/信任/联邦条目与联邦载文两路，含多处永久进行中标志（`_awaitingAdd`、`_loading`、`_pinApplying`、载文 busy）；信号与 QML 承接大体齐全（`SubscriptionsDialog` 无失败承接需一并补），面最大，留待下一轮单独收口。注册表适配器内部配置为 None/移除返回 False 时冒充成功同属该轮。
- 晴发文 `loadNextWenlaiSegmentWithScore` 把无适配器与在飞合并静默（绕过 `loadNextWenlaiSegment` 的失败信号）；AI 配置写四路、源刷新覆盖写、键盘设备两路无适配器静默且无专用失败信号——均留待后续复扫轮次。
- 错误文案直接展示异常消息（与 ADR-629–634 同款），不做文案加工；全仓统一治理另立项。
