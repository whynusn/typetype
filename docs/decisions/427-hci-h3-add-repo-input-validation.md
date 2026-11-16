# ADR-427: HCI H3——添加订阅输入校验（空/非法 URL 前端拦截，对话框不再静默关闭）

<!-- 状态: accepted | 决策日期: 2026-11-16 | 最后验证: 2026-11-16 -->

> 日期：2026-11-16 ｜ 状态：已接受 ｜ 范围：typetype 客户端（`HubAddRepoDialog`）
> 前置：HCI 优化设计 `~/workspace/goals/typetype-ott/files/hci-open-library-design.md` §5 阶段 H3（S-03，修 H-03，P0）；用户 2026-11-16 确认按 H1–H11 顺序推进。

## 背景

HCI 审计发现「添加订阅」对话框的 URL 输入没有任何前端校验（H-03，P0）：
空输入点「确定」直接静默关窗，什么都不发生；粘贴仓库主页地址
（`https://github.com/xxx/yyy`）同样静默关窗，订阅悄悄失败，用户
只能从“列表里没出现新源”反推。H1 已把订阅失败的反馈闭环做出来
（失败重开对话框 + 行内红字），但那是后端失败的兜底；输入本身的
问题应在提交前就拦住。

## 已核实（设计文档附录待核实项 2 至此闭环）

- **RinUI `Dialog` 的 `onAccepted` 内不能阻止关闭**（2026-11-16 本轮
  离屏实测，裸 `QtQuick.Controls.Dialog` + `standardButtons`）：
  `accept()` 发 `accepted` 信号时对话框仍可见，但信号处理完即关窗，
  `visible` 变假；信号处理里再调 `open()` 也无用（关窗发生在信号
  之后）。结论：标准按钮路径下“点确定 → 校验不过 → 不关窗”做不到。
- **自定义 footer 可以门控**（同轮实测，RinUI `Dialog` + 自定义
  `footer: DialogButtonBox`，先例见 `SliceProgressRestoreDialog.qml:168`）：
  `ActionRole` 按钮点下只发 `clicked`，`DialogButtonBox` 不对其自动
  `accept()`（`dialogAccepted` 计数 0，对话框保持可见）；校验通过后
  显式 `accept()` 只触发一次 `accepted`；`RejectRole` 的「取消」照常
  一次 `rejected` 关窗。`accept()` 后的 `visible` 翻转为假需事件循环
  跑完退出渡（100 ms），手动 `processEvents` 循环里看似“还可见”是
  harness 假象，真机事件循环下正常关闭（另以 `QTimer` + `app.exec()`
  复核）。

## 决定

1. **提交唯一入口 `_submitUrl()`**（`HubAddRepoDialog.qml`，展示层 only）：
   先校验、不过写 `_error` 返回 `false`，对话框不关闭；通过才记
   `_awaitingAdd` / `_awaitingUrl`、调 `bridge.addRepo(u)`，返回 `true`。
   `_awaitingAdd` 为真时直接返回 `true`：`accept()` 触发的 `onAccepted`
   会重入本函数，守卫保证 `addRepo` 只发一次。`onAccepted` 只作兜底，
   经同一函数，不再直写提交逻辑。
2. **校验规则 `_urlValidationError(u)`**（设计文档 S-03 + 一处实核 carve-out）：
   - 空（去首尾空白后）→ `请先粘贴订阅地址`。
   - 不以 `https://` 开头、或不以 `ott-repo.json` 结尾 → `地址格式不对：
     订阅地址一般以 https:// 开头、以 ott-repo.json 结尾，你粘贴的是
     不是仓库主页地址？`（「浏览注册表」按钮本就常驻对话框内，作备选）。
   - `file://` 开头且以 `ott-repo.json` 结尾 → 通过。**不是设计文档
     原文，是本轮实核后加的例外**：后端明确支持 `file://` 本地订阅
     （`ott_repo_manifest` 的 `file://` 直读分支；H2 截图流程即经本
     对话框重订 `file://` 演示仓库），按原文只放 `https://` 会把既有
     合法用法误拦成非法。
   - 判前先去末尾斜杠（与后端 `addRepo` 的 `rstrip("/")` 同口径，
     `https://…/ott-repo.json/` 不误拦）；查询串/锚点不放行（从严，
     设计原文只认“以 ott-repo.json 结尾”）。
3. **自定义 footer**（`Dialog.NoButton` + `footer: DialogButtonBox`）：
   - 「确定」是 `ActionRole` 按钮（`objectName: "addRepoOkButton"`，
     高亮），`onClicked` 里 `if (root._submitUrl()) root.accept()`；
     校验不过不调 `accept()`，对话框 stays open，红字即现。footer 内
     不得出现 `AcceptRole`（否则点「确定」会绕过校验直接关窗，契约
     测试锁死）。
   - 「取消」保持 `RejectRole`（`objectName: "addRepoCancelButton"`），
     点下即 `reject()` 关窗。
   - 两按钮沿用标准 delegate 的版式（各占 footer 一半宽、右对齐），
     外观与标准按钮一致；对话框根加 `objectName: "addRepoDialog"` 供
     ui-probe 场景锚定。
   - 副作用：标准按钮文案由 Qt 默认的 `OK` / `Cancel` 变为中文
     `确定` / `取消`（与 S-03 线框一致）；`capture_h2.py` 里按文本
     `OK` 点「确定」的选择器随之改为 `确定`（见验证）。
4. **输入框回车与「确定」同一入口**：`TextField.onAccepted` 同样
   `if (root._submitUrl()) root.accept()`（此前回车无任何反应）。
   输入改到合法后，上次的校验红字即清（`onTextChanged` 里重算；
   后端失败红字同理：换了地址即旧文案失效）。
5. **说明文字改 S-03 线框口径**：`粘贴源仓库订阅 URL（ott-repo.json）：`
   → `粘贴源仓库订阅地址（以 https:// 开头，结尾是 ott-repo.json，
   例如 https://example.com/ott-repo.json）：`，加 `wrapMode: Text.Wrap`
   防溢出。

## 不做的事

- 不改后端 `addRepo` 的校验与报错文案（后端仍是“任意非空串都入库”，
  格式门禁只在展示层；见决定 2）；不改预览流程；不改订阅协议与
  后端数据口径；不改信任判定、不改许可白名单。
- 不做 H8 的全仓文案 sweep（本阶段只改这一处说明文字与两则校验文案）。

## 未决 / 已知缺口

- **目录预览在真机上不渲染（既有缺陷，独立于 H3，另起里程碑修）**：
  见 ADR-426「未决 / 已知缺口」——`repoManifestPreviewed = Signal(object)`
  的 dict 在 QML 侧读不到键。本阶段的真机截图只走 URL 输入路径，不
  依赖目录预览。
- **离屏截图的对话框亚克力背景缺失（截图环境限制，非产品缺陷）**：
  见 ADR-426 同款说明。

## 验证

- 静态契约测试（`tests/test_qml_hub_add_repo_dialog.py` 新增 3 则，
  目标文件 10 passed）：校验规则（空 / 格式错两则人话红字、
  `https://` + `file://` 开头、`ott-repo.json` 结尾、末尾斜杠先去、
  「浏览注册表」备选在位）；提交入口（先校验、不过写 `_error` 返回
  false、通过才记守卫并调 `bridge.addRepo`、`_awaitingAdd` 幂等防重入、
  `onAccepted` 只作兜底不再直写提交、回车同一入口、改到合法即清红字）；
  自定义 footer（`NoButton` + `ActionRole` 确定 + `RejectRole` 取消、
  footer 内无 `AcceptRole`、确定高亮、两按钮各占一半宽、S-03 线框说明
  文字 + 换行）。
- ui-probe 场景（新增 `component-add-repo-validation.yaml`，component
  模式，mock bridge）：18/18 步，错误 0、警告 0、绑定环 0——空输入 /
  仓库主页地址 / `http://` 地址各一路红字且 `_awaitingAdd` 为假；
  改到合法地址红字即清；合法 `https://`、末尾斜杠、`file://` 各一路
  提交（`_awaitingAdd` 真 + `_awaitingUrl` 记下）；「确定」/「取消」
  按钮文案在位。说明：离屏组件模式下 Dialog 打不开（无窗口附着），
  「确定」点后对话框仍在的断言由真机截图覆盖；footer 按钮在对象树
  里经 contentItem 与 popup 铬两条路径到达，同一按钮会被遍历到两次，
  故场景里不对 footer 按钮 assert `count`（harness 既有现象，非两
  个按钮）。
- `ruff check` / `ruff format --check`：改动 Python 文件全过（本阶段
  无 Python 改动；校验见全量）。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（2026-11-16 本轮，
  `full_run_h3.txt`）：6083 passed / 26 failed / 3 errors；基线 34 节点
  逐项比对新增失败 0（26 failed 节点全部为基线既有项；8 个基线环境
  节点本轮未复现——`test_app_run.py` / `test_isolation.py` /
  `test_qml_smoke.py` / `test_scenario.py` 的环境项，与 H2 轮次同款
  既有环境性波动）。通过数较 H2（6080）+3，即本阶段新增的 3 则契约
  测试。另：单独跑 `test_scenario.py`（清代理变量）时 `test_every_scenario_passes`
  会失败——失败项全在 app 模式场景（既有「Parameter not declared」
  噪声警告 + 本地文库种子数据/视口相关的步骤失败），出自
  `TypingPage.qml` / `TextLoadHubPage.qml` / `HubMainLayout.qml` 等
  未改动文件与未改动场景，与 H3 无关；全量运行时这些场景因沙箱代理
  setup 失败而不计入步骤断言，故不影响基线比对结论（基线里该测试本
  就是 ERROR）。
- 真机截图（`hidden_files/screenshots/h3/`，离屏，零网络）：两张——空输入点「确定」红字「请先粘贴订阅地址」对话框不关闭；仓库主页地址点「确定」红字格式提示对话框不关闭。截图经「直接打开对话框」（QObject 子树 walk 找到页面实例调 `open()`，不经「我的订阅」中转），透底只有一层列表。另：截图脚本把 H2 流程里按文本 `OK` 点「确定」的选择器改为 `确定`（按钮文案变更所致），H2 截图流程重跑一次仍全通（三张均重新捕获）。「确定」按钮在离屏图里呈白字白底：实测其 QML 状态正确（`highlighted: true`，`backgroundColor` 与背景矩形 `color` 均为主题主色紫蓝），只是离屏软件渲染不画 `layer.effect: OpacityMask` 图层；真机有 GL 时蓝底白字，与改动前标准高亮「确定」按钮同款渲染路径（同组件、同 `highlighted` 标志），非产品缺陷；与 ADR-426 的亚克力透底同属离屏限制。
- `scripts/verify-framework.sh`：13 通过 / 14 警告（旧文档缺状态标记，既有）/ 0 错误，与 H1/H2 持平。

## 影响

- `ARCHITECTURE.md`：D6 权利门禁段 H2 句后追加 H3 一句（输入校验已落地）。
- `CHANGELOG.md`：[Unreleased] Added 补 H3 条目。
- HCI 阶段 H3 已完成；下一阶段 H4（「载入跟打」禁用原因，ADR-428）。
- 附录待核实项 2（Dialog `onAccepted` 能否阻止关闭）已闭环：不能，
  本阶段以自定义 footer 的 `ActionRole`「确定」按钮实现门控；设计文档
  S-03 的退化方案（「确定」平时禁用）因主方案可行而未采用。
