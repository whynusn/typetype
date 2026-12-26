# ADR-450: “布局自己会说话”新主线——R4 第三遍（设置页键盘入口收口）

<!-- 状态: accepted | 决策日期: 2026-11-23 | 最后验证: 2026-11-23 -->

> 日期：2026-11-23 ｜ 状态：已接受 ｜ 范围：typetype 客户端设置页（settings/）的键盘入口——晴发文登录对话框、AI 服务配置字段、注册链接、开关标签
> 前置：ADR-437–449（R4 第一遍功能确认、第二遍 UI、第三遍交互 I1–I19 盘点，I1/I2/I5/I7/I9 与 I3/I4/I11/I8/I18a 已收口）；设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）。

## 背景

R4 第三遍（交互）的审计（`~/workspace/goals/typetype-ott/hidden_files/adr448_interaction_audit.md`，2026-11-23）盘点出 20 个交互缺口。ADR-448/449 收口了其中的 I1、I2、I7、I5、I9 与 I3、I4、I11、I8、I18a。本轮收口下一批——设置页键盘入口主题：I6（晴发文登录对话框）、I16（AI 服务配置字段 Enter）、I17（注册链接 + 开关标签），全部是交互接线、不改文案与功能逻辑。

## 改动清单

### I6：晴发文登录对话框键盘入口（P1）

`WenlaiSection.qml`：此前用户名/密码框均无 `onAccepted`，Enter 全无效，必须 Tab 到「登录」按钮；登录是异步 worker，进行中只有按钮禁用、无转圈，失败只回显错误文案、不送回焦点。

- 登录提交收敛为唯一入口 `_submitWenlaiLogin()`（对话框级函数）：「登录」按钮 `onClicked` 与密码框 `onAccepted` 共用；进行中 `_loggingIn` 守卫防重入；空字段报错并把焦点送回对应输入框（用户名空 → 用户名框，密码空 → 密码框）。
- 用户名框 Enter 进密码框（与同文件 `wenlaiBaseUrlField` / `wenlaiLengthField` 的 `onAccepted` 惯例一致）；密码框 Enter 即提交登录。
- 进行中反馈：对话框级 `property bool _loggingIn`，提交置真、回包两路清；驱动「登录」按钮禁用 + 按钮行内 20px 固定占位转圈（`BusyIndicator`，ADR-439 C 同款，出现/消失不推挤两边按钮）。
- 失败回焦点：`onWenlaiLoginResult` 失败分支在回显错误文案后 `wenlaiUsernameField.forceActiveFocus()`；成功关窗走 Qt 焦点恢复。用户中途取消/Esc 关窗后回包到达时，`_loggingIn` 照常清零，对已关闭对话框的字段调 `forceActiveFocus()` 是空操作，无副作用。

### I16：AI 服务配置字段 Enter 应用（P2）

`AiSection.qml`：`aiBaseUrlField` / `aiModelField` 无 `onAccepted`，Enter 无事发生，必须 Tab 到「应用」；同文件 `aiMaxCharsField` 早有 `onAccepted`，此处是漏网。改：两字段各补 `onAccepted: applyAiConfig()`，与 `aiMaxCharsField` 一致。

### I17a：注册链接可聚焦（P2）

`WenlaiSection.qml`：登录对话框内「没有账号？请先在「晴跟打」注册」是不可聚焦的 `Text` 内嵌 `onLinkActivated`，键盘用户够不到这个唯一注册入口。改：换成 RinUI `Hyperlink`（flat Button，`url` 指向原链接，Enter/Space 激活即外部打开）。Button 文本居中，与旧居中 Text 视觉一致；链接文案本身未动。

### I17b：开关标签收进 Accessible.name（P2）

五处并列标签 + 开关（`WenlaiSection` 自动换段/精确、`NetworkSection` 远程脚本、`TypingSection` 和弦模式/错一罚五）与成绩文本动态开关：标签是与 `Switch` 并列的独立 `Text`，未与开关关联——键盘 Tab 到开关时读屏/探针拿不到标签。改：各开关加 `Accessible.name`（取标签文案；动态开关取 `modelData.label`）。不收进 `Switch.text`：RinUI Switch 的 `contentItem` 会把 `text` 渲染在开关右侧，会改动布局；`Accessible.name` 是纯关联，视觉零变化，符合 R2“不补提示文字，只做关联”。锁定开启的三项成绩开关是 `enabled: false`，Tab 跳过，不另加。

## 附带改动（场景可定位性）

- 给场景要定位的控件加 `objectName`（ADR-439 同款）：`wenlaiLoginDialog`、`wenlaiUsernameField`、`wenlaiPasswordField`、`wenlaiRegisterLink`、`wenlaiLoginButton`、`wenlaiLoginErrorText`、`aiBaseUrlField`、`aiModelField`。`objectName` 不影响渲染与布局。
- 新场景 `tools/ui_probe/scenarios/app-settings-login-entry.yaml`（20 步）：打开即焦点在用户名框、用户名 Enter 进密码框、密码框 Enter（空用户名）同步报错并回焦点、Tab 走到注册链接可获焦、Esc 关窗、AI 地址字段 Enter 应用（Bridge `aiBaseUrl` 收到新值）。真登录走网络异步，不在场景断言；不点注册链接（会调外部浏览器）。

## 决定

1. **I6/I16/I17a/I17b 按审计建议收口**：登录提交唯一入口 + 两框 Enter、进行中转圈 + 失败回焦点、AI 两字段 Enter 应用、注册链接改 Hyperlink、开关标签进 Accessible.name。
2. **开关标签不收进 Switch.text**：RinUI Switch 会把 `text` 画在开关右侧，改布局；`Accessible.name` 零视觉变化，是审计给出的二选一中更贴 R2 的一侧。
3. **密码框 Enter 只验空用户同步分支**：真登录是异步 worker + 网络，场景里不断言时序；同步分支（空字段报错 + 焦点回落）是确定性的，场景与静态测试双锁。
4. **ARCHITECTURE.md 本轮不同步**：未改源码结构与目录，只动 QML 表现层 + 测试 + 场景；与 ADR-447/448/449 同款处理。

## 验证

- 目标测试：`tests/test_qml_no_labels_pass3_settings_entry.py` 10 则通过（提交唯一入口、两框 Enter、空字段回焦点、`_loggingIn` 驱动按钮 + 转圈、回包清标志 + 失败回焦点、AI 两字段 Enter、Hyperlink、五处 + 动态开关 Accessible.name、objectName pin）。
- ui_probe 场景：`app-settings-login-entry.yaml` 20/20 通过（0 错误；6 条警告全是既有 `TypingPage.qml` 信号参数 deprecation，与本轮无关）。初版 17/20：用户名框打开即获焦一步是时序问题（`onOpened` 尚未触发时断言），改为 `wait until`；AI 字段 `type mode: set` 不聚焦点，补点进字段一步——均为场景写法修正，非产品问题。
- 全量测试：6341 passed / 3 failed（295.69s；ADR-449 轮 6331 passed / 3 failed，+10 正好是本轮新增目标测试）。3 个失败节点全在 `fail_after.txt` 基线内（`test_real_client_boots_without_qml_errors`、`test_every_scenario_passes`、`test_scenarios_are_free_of_qml_noise`，均为既有 QML 信号参数 deprecation 噪声）；全量场景 39 个中失败的 11 个与 ADR-449 轮 `full_scenarios_adr449.json` 的 11 个同名（本轮新场景 `app-settings-login-entry` 在套件内同样通过）。新增失败 0。
- ruff：`ruff check` / `ruff format --check` 通过。
- 截图：`hidden_files/screenshots/adr450/` before+after 各 3 张（登录对话框打开态 / `_loggingIn` 置真转圈 / 空用户名 Enter 报错），目视复核通过。改前三张完全相同（Enter 无事发生、无转圈）；改后注册链接变主色、转圈在取消/登录按钮之间出现、红色报错行出现。离屏截图里「登录」按钮白字白底是已知离屏渲染 artifact（RinUI Dialog DropShadow 层离屏不渲染，见 MEMORY.md 2026-11-16 条目），真机不受影响，改前截图同款。

## 遗留

审计其余缺口 I10/I12–I15/I18(b)/I19 留待后续 R4 第三遍轮次。
