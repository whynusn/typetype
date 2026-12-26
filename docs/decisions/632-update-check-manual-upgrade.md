# ADR-632: 更新检查手动/自动竞速——手动请求不再被自动回包冒充、无适配器不再永久转圈

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：更新检查竞速（`UpdateAdapter.check_now` / `_on_check_finished` / `_on_check_worker_finished`、`UpdateWorker` 失败文案兜底）、桥接无适配器失败信号（`checkForUpdate` / `downloadAndInstallUpdate`）、`UpdateSection.qml` 下载失败空文案兜底
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）；ADR-629/630/631（失败有信号、空文案兜底同款）；ADR-451 I12（更新区焦点回落，本轮不动）

## 背景

ADR-629–631 把“失败必须有信号、空态只认成功回包”推广到薄弱字、字体/字提示、键盘设备后，本轮复扫设置页剩余异步区，更新区有三处同款塌陷：

1. **手动点击撞上自动检查在飞被静默丢弃**：启动自动检查（`start_auto_check`，失败静默、24h 节流）在飞时用户点「检查更新」，`check_now` 因 `_checking` 直接返回；QML 已置 `updateChecking = true`，自动回包到达时 `wasManual` 为真——而自动失败的 error 被 worker 静默成空串、节流跳过与“无新版”同形 `(False, "", "")`，于是界面误显「已是最新版本」，这次点击其实什么都没查。
2. **无更新适配器时永久转圈**：容器在更新 lane 未就绪时 `update_adapter` 为 None，桥接 `checkForUpdate` / `downloadAndInstallUpdate` 静默返回；QML 点下已置检查中/下载中标志且按钮禁用，无任何回包清标志——转圈永久停留。
3. **空失败文案与成功同形**：手动检查异常消息为空（`str(RuntimeError()) == ""`）时 worker 发 `(False, "", "")`，与无新版不可区分，同样误显「已是最新版本」；下载失败 `error:` 后缀为空时 QML 错误行因空文案整行收起，失败与无事发生同貌。

## 决定

**手动请求必须得到手动结果；失败必须有非空信号。** 布局承接，不新增提示文字（兜底文案为 R2 错误行动项例外）。

1. **手动请求排队补跑**（`UpdateAdapter`）：自动检查在飞时 `check_now` 置 `_pending_manual_recheck` 而非丢弃；自动回包在排队期间不向 UI 发射（它不是这次点击的结果，可用版本信息保留待复查重新确认）；自动 worker 落定后立即补一轮强制检查（绕过节流、失败向 UI 抛错）。手动检查在飞时重复点击仍忽略（按钮本就禁用）；无手动点击时自动检查行为一字不变（失败仍静默）。
2. **无适配器回失败信号**（`Bridge`）：`checkForUpdate` 无适配器时发 `updateCheckFinished(False, "", "更新检查不可用")`，`downloadAndInstallUpdate` 发 `updateStatusChanged("error:更新下载不可用")`——QML 据此清转圈、显既有错误卡，焦点回落走 ADR-451 既有单出口。
3. **空文案兜底**：`UpdateWorker` 手动失败消息为空时兜底「检查更新失败」；`UpdateSection.qml` 下载失败后缀为空时兜底「下载更新失败」（ADR-629/630/631 同款）。

R4 三遍合并收口：第一遍功能确认即上表三处塌陷复扫；第二遍 UI 即失败信号进既有错误卡（无删字、无新组件）；第三遍交互——错误卡与转圈均无可聚焦控件，检查/下载按钮禁用与焦点回落链一字未动，失败后按钮恢复可用即现成重试入口。

## 测试

新文件 `tests/test_update_check_manual_upgrade.py`（8 则）：自动在飞手动点击排队补跑且失败上报、节流自动不冒充最新且强制复查真查、手动在飞重复点击忽略、无手动点击自动失败仍静默、空异常消息兜底非空、桥接无适配器检查/下载各回失败信号、QML 下载空文案兜底锚点。断言状态不断言文案（R5），兜底只断言非空。既有 `test_qml_settings_update_section.py` 静态 pin 同步翻为兜底形态。

## 截图对照（R5）

脚本 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr632/capture_adr632.py`，新鲜沙箱 HOME，不走网络（置空桥接更新适配器后真实点击「检查更新」）。before 用改前 HEAD `1612c0b`（独立 worktree）、after 用当前检出，同名 1 组：

- `update-check-no-adapter-1280.png`：before 状态卡只剩转圈（`updateChecking: True, updateErrorText: ''`，按钮灰置，永久停留）；after 状态卡标题「检查更新失败」+ 红色错误行（`updateChecking: False`，按钮恢复可用）。

手动/自动竞速路无法在真机场景注入时序，由单元测试覆盖；截图覆盖无适配器真实信号路径与错误卡渲染。目视复核通过；两版 QML 消息均为 0 条。

## 决定

1. **手动请求排队补跑**：自动在飞时手动点击不丢弃，自动回包不冒充手动结果，落定后强制复查。
2. **无适配器回失败信号**：检查/下载均不再静默，转圈必有落点。
3. **空失败文案兜底**（worker 手动失败 + QML 下载失败），防失败与成功/无事同形。
4. **R4 三遍合并收口**，不再另开 ADR；自动检查静默与节流口径不变。
5. **文档同步**：ARCHITECTURE.md 未逐函数列更新适配器竞速细节（既有口径），不同步；`docs/reference/bridge-slots.md` 本轮未新增信号，不动。
6. **CHANGELOG**：Unreleased Fixed 追加一行。

## 验证

- 目标测试 `tests/test_update_check_manual_upgrade.py` + `tests/test_update_adapter.py` + `tests/test_adr574_src_gaps.py` + `tests/test_qml_settings_update_section.py` + `tests/test_adr480_adr_index_generator.py`：**157 passed**。
- `ruff check` 全仓通过；`ruff format --check` 通过（902 文件）。
- 全量（`--source=src`，`hidden_files/coverage_adr632_full_run.log`）：**11199 passed / 0 failed / 1 warning**（上轮 11191 总数，+8 为本轮新增）；`compare_full_run.py` 与空基线比对新增失败 0；src/ 19800 句 100%。
- `verify-framework.sh`：14 通过 / 14 警告 / 0 错误（与 ADR-631 轮相同）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段有界面变化（无适配器时错误卡出现、转圈清除），截图对照见上。

## 已知局限

- 手动点击恰落在自动 `checkFinished` 已发射、`finished` 未到之间的极小窗口时，自动回包先到 UI（可能短暂误显），强制复查回包随后覆盖——最终状态正确，不做发射延迟。
- 排队复查期间用户点「忽略此版本」清掉可用版本后，复查回包可能重新显示新版本——用户刚点过检查更新，重新显示与请求一致，不视为回归。
- 错误文案直接展示异常消息（与 ADR-629/630/631 同款），不做文案加工；全仓统一治理另立项。
