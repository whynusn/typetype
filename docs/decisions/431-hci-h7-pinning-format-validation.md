# ADR-431: HCI H7——钉扎可用性（即时格式校验 + Releases 指引，退化方案）

<!-- 状态: accepted | 决策日期: 2026-11-16 | 最后验证: 2026-11-16 -->

> 日期：2026-11-16 ｜ 状态：已接受 ｜ 范围：typetype 客户端（`RepoConfigDialog` 钉扎区）
> 前置：HCI 优化设计 `~/workspace/goals/typetype-ott/files/hci-open-library-design.md` §5 阶段 H7（S-07，修 H-09，P1）；用户 2026-11-16 确认按 H1–H11 顺序推进。

## 背景

HCI 审计发现钉扎是自由文本、用户要凭记忆输 tag（H-09，P1）：输错
只能等后端报错；界面不告诉用户当前最新 tag 是什么、钉住的是哪一版。
设计文档 S-07 的首选是 tag 下拉，但明确留了退化方案——“后端现无
‘列出某订阅可用 tag’的接口；若一期拿不到，退化为：输入框保留自由
文本 + 下方加一行‘不知道 tag？先去订阅地址所在的仓库页面看
Releases 里列出的版本号’+ 校验前置（格式即时提示，非法即红字，
不等后端报错）”。

## 已核实（设计文档附录待核实项 3 至此闭环）

- **后端无“列出某订阅可用 tag”的接口**（2026-11-16 本轮实核）：
  全仓 grep `tag` 只找到内容条目的 tags（`federation.py` /
  `normalize.py` / `pipeline.py` 的条目标签透传）与 manifest 的
  `_normalize_tags`，没有任何 git tag 列表、GitHub API 客户端或
  Releases 读取能力；`ott_sdk.pinning` 只有 `is_valid_repo_ref` /
  `pinned_manifest_url` / `effective_manifest_url` 三个纯函数。
  结论：首选的 tag 下拉一期拿不到，走设计文档的退化方案。
- **即时校验口径取后端 `is_valid_repo_ref` 原样**（`ott_sdk/pinning.py`）：
  单段 git ref，禁 `/`、空白与控制字符、禁 `.. ~ ^ : ? * [ \ @{`、
  首字符禁 `-` / `.`、尾部禁 `.` / `.lock`、长度 1–128；40 hex 与短
  SHA 均满足该口径。前端照抄这一口径，不自造更严的“`vX.Y.Z` 或纯
  数字短 SHA”格式——设计文档 S-07 括号里那句只是举例，按它写会把
  合法分支名（如 `main`）与字母短 SHA 误拦。
- **外链打开有先例**：`WenlaiSection.qml:273` 用 `Text.onLinkActivated`
  + `Qt.openUrlExternally(link)`；Releases 链接可直接复用该模式，
  不新增能力。

## 决定

1. **即时格式校验 `_pinFormatErrorFor(ref)`**（`RepoConfigDialog.qml`，
   展示层 only）：与后端 `is_valid_repo_ref` 同口径，逐条返回人话
   红字（“tag 太长了，最多 128 个字符”“tag 不能以 - 或 . 开头”
   “tag 不能以 . 或 .lock 结尾”“tag 是一段名字，不能含 /；分支名
   里有 / 的，请直接用完整地址订阅”“tag 里不能有空格”“tag 里不能
   含 .. ~ ^ : ? * [ \ @{ 这些字符”）；通过返回 `""`。判前先
   `trim()`，与后端 `setRepoPinnedRef` 的去空白口径一致，末尾空格
   不误拦。控制字符一类输不进来的检查仍留给后端（前端不重复造）。
2. **输入即校验**：`pinRefInput.onTextChanged` 里重算 `_pinFormatError`，
   红字行（`pinRefFormatErrorText`，输入框正下方）非法立刻出现、
   改对立刻消失；换了输入，上次的后端失败红字（`_pinError`）即失效
   （与 H3 同款“改到合法即清”）。摘要回写同步输入框时不覆盖用户
   正在输入的内容（D2 已有 `activeFocus` 守卫，不动）。
3. **提交守卫 `_applyPin()`**：空输入仍走原有拦截（“请输入要钉扎的
   tag（如 v1.2.3）”）；格式非法时把即时红字记进 `_pinError` 后返回，
   **不调 `appBridge.setRepoPinnedRef`**（守卫顺序由静态契约测试锁死）；
   格式通过才清红字、调后端。非法格式的用户在点「钉扎到该 tag」前就
   已看到红字，点下只是再确认一次，不再等后端报错才知道。
4. **Releases 指引**：`_releasesUrl` 由订阅地址派生——
   `raw.githubusercontent.com/<owner>/<repo>/<ref>/…` →
   `https://github.com/<owner>/<repo>/releases`；可钉扎地址才显示一行
   “不知道该填哪个 tag？打开这个仓库的 Releases 页面看看，里面列出
   了可用的版本号”，链接点下走 `Qt.openUrlExternally` 打开系统浏览器。
   非 raw 形态派生不出链接时该行不显示（不可钉扎地址本来就没有输入框）。
5. **钉扎说明改 S-07 线框口径**：“钉扎后该订阅只拉取指定 tag 的内容，
   hub 发新 tag 不会静默生效；可随时改钉新 tag 或清除钉扎。” →
   “钉住后，这个订阅只用你钉住的版本的内容；对方发了新版也不会自己变，
   想换版再来这里改。”（清除钉扎的说明仍在清除按钮行，不重复。）
6. **对话框根加 `objectName: "repoConfigDialog"`** 供 ui-probe 场景锚定
   （与 H3 的 `addRepoDialog` 同款）。

## 不做的事

- 不做 tag 下拉（无后端接口；若以后要做，需新增只读 GitHub tags 拉取
  能力，那是新的网络面，另起决策，不在本阶段顺手加）。
- 不改后端 `is_valid_repo_ref` / `setRepoPinnedRef` 的校验与报错文案
  （后端仍是最终防线，前端校验只是提前提示）；不改钉扎后端
  （ADR-416：单段校验、仅 `raw.githubusercontent.com` 可钉扎）；
  不改信任判定、不改许可白名单。
- 不做 H8 的全仓文案 sweep（本阶段只改钉扎区一处说明与六则校验文案；
  “不支持 tag 钉扎”那句不可钉扎提示留给 H8 统一改）。

## 未决 / 已知缺口

- **目录预览在真机上不渲染（既有缺陷，独立于 H7，另起里程碑修）**：
  见 ADR-426「未决 / 已知缺口」——`repoManifestPreviewed = Signal(object)`
  的 dict 在 QML 侧读不到键。本阶段的真机截图只走管理弹窗的钉扎区，
  不依赖目录预览。
- **离屏截图的对话框背景**：H6 轮 d0c1575 已把 RinUI Dialog 的阴影改成
  背景矩形后面的独立兄弟项；本阶段三张真机截图实测验证，配置弹窗
  背景离屏已是不透明实色，透底伪影已消除（后方「我的订阅」弹窗露
  出边缘是两个弹窗叠放的正常层叠）。
- **组件模式下 Dialog 打不开**（harness 既有限制，非产品缺陷）：
  场景只断言校验函数与提交守卫的同一状态表；对话框打开与点链接行为
  由真机截图覆盖（链接点击本身不实际打开浏览器，只断言链接文本与
  `_releasesUrl` 派生正确）。

## 验证

- 静态契约测试（`tests/test_qml_hub_repo_pinning_dialogs.py` 新增 3 则，
  目标文件 7 passed）：即时校验（函数与状态在位、输入即重算、六则人话
  红字、提交守卫在 `setRepoPinnedRef` 之前且非法记红字返回、Releases
  链接派生 + `Qt.openUrlExternally` + 指引文案、S-07 线框说明文字、
  对话框根 objectName）；QML 禁用子串表与后端 `_FORBIDDEN_SUBSTRINGS`
  逐项一致（防漂移）；场景覆盖断言（非法两路 + 合法三路 + 空输入 +
  Releases 派生 + 无噪声）。
- ui-probe 场景（新增 `component_repo_config_pinning_format.yaml`，
  component 模式，mock bridge）：19/19 步，错误 0、警告 0、绑定环 0——
  可钉扎地址派生 `_releasesUrl` 正确、Releases 指引文案在位；含斜杠
  输入即时红字且点「钉扎」记红字不调后端；双点输入即时红字；末尾空格
  去空白后放行；分支名/短 SHA（`abc`）不误拦；合法 tag 点「钉扎」守卫
  放行、红字为空；空输入原有拦截仍在。说明：组件模式下 Dialog 未打开，
  子树 effective visible 恒假，故场景里只断言红字行的 text（属性值），
  visible 绑定由静态契约测试锁死。
- `ruff check` / `ruff format --check`：改动 Python 文件全过（本阶段
  无 Python 改动；校验见全量）。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（2026-11-16 本轮，
  `full_run_h7.txt`）：6095 passed / 26 failed / 3 errors；基线 34 节点
  逐项比对新增失败 0（26 failed 节点全部为基线既有项；5 个基线环境
  节点本轮未复现，与 H4/H5/H6 同款既有环境性波动）。通过数较 H6
  （6092）+3，即本阶段新增的 3 则契约测试。另：单独跑
  `tests/ui_probe/` 时 `test_every_scenario_passes` 失败——失败项全在
  app 模式场景的装配阶段（`InvalidURL: Invalid port: ':1]'`，沙箱
  代理环境问题）与 `test_app_run.py` / `test_isolation.py` 的 3 个
  ERROR，同 H3 轮次记录的既有模式；本阶段的 component 场景在全量
  内正常通过（CLI 单跑 19/19）。
- 真机截图（`hidden_files/screenshots/h7/`，离屏，零网络）：三张——
  订阅 raw 地址后管理弹窗钉扎区在位（输入框 + Releases 指引链接 +
  S-07 线框说明）；输 `feature/x` 输入框下方即时红字「tag 是一段
  名字，不能含 /；……」；改输 `v1.2.3` 红字消失。截图流程另有两点
  实测发现：① 对话框 `onOpened` 会清空输入框，截图驱动在字段可见后
  立刻输入会被晚触发的 `onOpened` 清掉——`capture_h7.py` 改为
  “输入后复核、被清空就重输”的 `type_stably`（H6 流程同款竞态，只
  是当时时序上没撞上）；② Dialog 本体不在 contentItem 子树里，
  `evaluate_until` 定位不到对话框根，红字消失改断言红字行的 text
  为空。两点均已记入截图脚本注释。另：三张图里配置弹窗背景均为
  不透明实色，d0c1575 的阴影重构离屏已验证；后方「我的订阅」弹窗
  露出边缘是两个弹窗叠放的正常层叠，非透底。
- `scripts/verify-framework.sh`：13 通过 / 14 警告（旧文档缺状态标记，既有）/ 0 错误，与 H1–H6 持平。

## 影响

- `ARCHITECTURE.md`：D6 权利门禁段 H6 句后追加 H7 一句（钉扎即时校验已落地）。
- `CHANGELOG.md`：[Unreleased] Added 补 H7 条目。
- HCI 阶段 H7 已完成；下一阶段 H8（文案大白话，ADR-432）。
- 附录待核实项 3（后端有无“列出某订阅可用 tag”的接口）已闭环：没有，
  本阶段走退化方案；tag 下拉若以后要做，另起决策。
