# ADR-630: 设置页字体/字提示失败反馈收口——六路失败不再静默

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：设置页外观卡（字体加载/添加/删除）+ 字提示卡（列表刷新/方案加载/导入）的失败信号 QML 承接
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）；ADR-629（薄弱字三态，失败信号扫查的上一站）；ADR-471（键盘刷新错误行，本轮错误行同款）；ADR-451（字提示刷新转圈/字体删除进行中标志）

## 背景

ADR-629 收口薄弱字后，把扫查口径扩到全仓：桥接全部 `*Failed` 信号逐个核对 QML 是否有 `on<Signal>` 承接。结果 4 路无承接、2 路承接了但丢文案，全部落在设置页两张卡：

| 失败路 | 改前形态 | 后果 |
|---|---|---|
| `fontsLoadFailed` | 无 QML 承接 | 首次加载失败时模型为空，对话框显示「暂无字体」、卡上「未选择」，与真无字体同貌；增删后重载失败静默保留旧列表 |
| `fontAdded(success=false)` | 处理器空实现（注释） | 添加失败静默，列表不变、无任何反馈 |
| `fontRemoved(success=false)` | 只清进行中标志，message 丢弃 | 删除失败静默（按钮恢复可用是唯一线索） |
| `zitiSchemesLoadFailed` | 只清刷新标志，message 丢弃 | 刷新失败静默保留旧列表 |
| `zitiSchemeLoadFailed` | 无 QML 承接 | 选方案失败时下拉显示新名、描述与实际方案未换——界面说谎 |
| `zitiSchemeImportFailed` | 无 QML 承接 | 导入失败静默，像没点过 |

第 4 路无承接信号 `localTextContentsLoadFailed` 核查后排除：`requestLocalTextContents` 全仓无 QML/Python 调用方（本地预览批量读取的死路径），用户不可达，不为它造 UI（见已知局限）。

信号链本身齐全（适配器 → 桥接转发都在），缺的只是 QML 最后一公里，不需要动 Python。

## 决定

**两卡各一条卡下错误行，六路失败全部进文案；布局承接，不新增提示文字。**

1. **外观卡**（`AppearanceSection`）：新增 `_fontErrorMessage` + 卡下整行宽错误行 `fontErrorText`（SettingCard 内容区是右侧 RowLayout，塞卡内会挤压控件，故放卡下；ADR-471 同款 Caption + `systemCriticalColor` + 可见条件绑文案长度，无错误整行收起）。`onFontsLoadFailed` / `onFontAdded(false)` / `onFontRemoved(false)` 三路写入（文案为空时各有兜底，防错误行收起又与空态同貌）；`onFontsLoaded` 与增删成功清。字体操作主线程同步执行，无 loading 态、不加转圈。
2. **字体对话框**（`FontManagerDialog`）：新增 `fontErrorMessage` 属性由外观区供给（单一事实源），框内错误行 `fontDialogErrorText`——对话框模态时卡下错误行被遮，增删失败必须在框内可见；空态「暂无字体」门控改为 `count === 0 && fontErrorMessage.length === 0`，加载失败不再冒充真空。删除回包清标志 + 焦点回列表（ADR-451）不动。
3. **字提示卡**（`ZitiSection`）：新增 `_zitiErrorMessage` + 卡下错误行 `zitiErrorText`（同款）。刷新失败写文案（清标志行为保留）；方案加载失败写文案 + **下拉回滚到实际当前方案**（`_revertZitiComboToCurrent`，同步锁内改 index 不误派发）；导入失败写文案。三处派发（刷新/选方案/导入）先清旧文案；方案加载成功清文案并同步下拉到实际方案——顺带修导入后列表回包与方案回包竞速时下拉停在旧方案。列表刷新成功不清文案（派发时已清；避免导入竞速中列表成功回包擦掉方案加载失败文案，最后事件胜出）。

R4 三遍合并收口：第一遍功能确认即上表全仓失败信号扫查；第二遍 UI 即两条错误行 + 对话框空态门控（无删字，错误文案为 R2 例外）；第三遍交互——错误行无可聚焦控件、焦点链一字未动，失败后重试入口都是现成控件（管理/刷新/下拉/导入），不新增重试按钮。成功反馈不新增（增删/导入成功由列表与描述变化自明，R1）。

## 测试

新文件 `tests/test_settings_font_ziti_load_failures.py`（8 则）：桥接四信号声明在位、字体三路进错误行且成功清、兜底文案存在、对话框错误行 + 空态门控（含旧判据不在位）、字提示刷新失败保文案清标志、加载失败回滚下拉（同步锁内）、导入失败与加载成功清文案。断言状态不断言文案（R5）。既有外观/字提示区块与 R4 第三遍静态测试全过；`app_settings_interactions` 场景复跑见验证。

## 截图对照（R5）

脚本 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr630/capture_adr630.py`，新鲜沙箱 HOME，不走网络。before 用改前 HEAD `459daad`、after 用当前检出，同名 2 组：

- `settings-font-error-1280.png`：before 无错误行（失败与正常同貌）；after 定格 `_fontErrorMessage` 示例文案，阅读字体卡下红色错误行在位（`fontErrorText visible: True`），不挤压卡内控件。
- `settings-ziti-error-1280.png`：before 同貌无错误行；after 定格 `_zitiErrorMessage`，字提示卡下红色错误行在位（`zitiErrorText visible: True`）。

信号路径由单元测试覆盖，定格只验渲染与布局。目视复核通过；两版 QML 消息均为 0 条。

## 决定

1. **六路失败全承接**：字体加载/添加/删除、字提示刷新/加载/导入，文案进各自卡下错误行（ADR-471 同款），空文案兜底，成功/新派发清。
2. **字体对话框同步错误行 + 空态门控**：模态时失败框内可见；「暂无字体」只认无失败的真空。
3. **字提示加载失败回滚下拉**到实际方案；加载成功同步下拉（修导入竞速）；列表成功不清文案、最后事件胜出。
4. **R4 三遍合并收口**，不再另开 ADR；Python 一字未动，信号链复用既有。
5. **文档同步**：`docs/reference/bridge-slots.md` 本就没有字体/字提示信号条目（既有缺口，本轮未新增信号，不在本轮补）；ARCHITECTURE.md 未逐文件列 settings 组件（既有口径），不同步。
6. **CHANGELOG**：Unreleased Fixed 追加一行。

## 验证

- 目标测试 `tests/test_settings_font_ziti_load_failures.py` + 外观/字提示区块 + R4 盘点静态测试：**107 passed**。
- `ruff check` 全仓通过；`ruff format --check` 通过（900 文件）；`verify-framework.sh` 14 通过 / 14 警告 / 0 错误。
- 全量第一遍（`--source=src`）：**11185 passed / 0 failed / 1 warning**（上轮 11177/0，+8 为本轮新增）；基线比对新增失败 0；src/ 19789 句 100%。
- 全量第二遍（`--source=tools,scripts`）：11184 passed / 1 failed——失败为 `test_every_scenario_passes` 内 `app-load-text-chain` 选篇步骤时序抖动（未找到「打词必备单字」节点，与本轮设置页改动无关；第一遍同测试通过）；该测试单跑复验 **1 passed**（232s，全部场景过，含 `app_settings_interactions`），证实抖动非回归；tools/ 4258 句 99%（剩 1 已证不可达弧）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段有界面变化（失败时两卡下出现红色错误行、字体对话框内错误行、空态门控），截图对照见上。

## 已知局限

- `localTextContentsLoadFailed` 无调用方（死路径）：`requestLocalTextContents` 桥接/适配器/信号齐全但全仓无人调用。若将来本地预览复活，失败承接须随调用方一起补；死代码删除另立项（涉及桥接 API 面）。
- 字提示多路共用一条错误行、最后事件胜出：导入竞速中列表刷新失败后方案加载成功会清掉列表失败文案（方案已生效、列表略旧，下次刷新自愈）；反序则错误行保留方案失败文案。字体三路同步执行，无此竞速。
- 错误文案直接展示异常消息（与 ADR-629/471 同款），不做文案加工；全仓统一治理另立项。
- 字体加载失败时卡上仍显示「未选择」（模型为空的如实状态），由错误行说明原因；不为此改标签文案（R2）。
