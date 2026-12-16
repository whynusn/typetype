# ADR-617: selector.py 目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：`tests/test_adr617_selector.py` 新增 45 则；生产代码一字未动，QML 一字未动
> 前置：ADR-616（fixtures + message_capture 收口；其 tools 全量覆盖快照为本轮基线）；ADR-529 / ADR-532（脚本目标测试收口的模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：本轮先跑新鲜基线（`tests/ui_probe`，23 passed），`--source=tools.ui_probe.selector` 下 selector.py 本进程覆盖为 0——tests/ui_probe 全是子进程执行，子进程覆盖计不到父进程；缺口以 ADR-616 时点全量快照为准：selector.py 117 句 / 40 缺失 / 62 分支 / 17 未走完弧（58%）。
- 缺失的性质：全部是进程内可测但无直接测试的分支——`from_dict` / `describe` 整函数（此前只在场景子进程里经 YAML 反序列化走过）、`read_prop` 的 QJSValue 展开与异常分支、角色推断的全部形态分支（此前只经 ADR-478 的 click 间接走过 objectName 一条线）、`_matches` 各过滤器失配分支、`resolve_one` 两条 LookupError、`describe_node` 的文本与非 QQuickItem 分支。
- 本轮收口 selector.py 全部进程内可测部分：选择器声明解析与描述、属性安全读、文本标识优先级、角色推断七形态、树遍历两分支、六组过滤器、单命中边界、节点摘要两形态。其余 tools/ 缺失（loader / scenario / interact / snapshot / smoke / suite / app_run）仍须依赖 QML 引擎或真机，留待后续轮次按同一模式逐个收口。

## 决定

1. **新测试 `tests/test_adr617_selector.py` +45 则**，分七组——只加测试锁定，生产代码一字未动：
- from_dict / describe ×6：None 返默认 / 全字段往返 / 未知字段抛错（含字段名）/ 空描述返 `*` / 全字段 + props + index 描述 / index=0 不写出。
- has_prop / read_prop ×6：存在与缺失 / 原语直读 / 缺失返 None / `property var` 对象字面量经 QJSValue 展开为 dict / 数组字面量展开为 list / metaObject 抛错时 except 分支返 None。
- node_text ×4：text 优先于 title / title→label→description→placeholderText 逐级回落 / 无文本属性返 `""` / 非字符串 text 属性跳过继续往后找。
- infer_role ×11：checked 优先于类型名 / 真实 QQC Button 自带 checked 故判 checkbox（生产行为锁定，见决策记录）/ 类型名 Button 与 Delegate 判 button / readOnly 假→text-input、真→static-text / cursorPosition 与 edit 各走 text-input / 动态 readOnly 走 132 行 else 弧判 static-text（见决策记录）/ 纯 text 判 static-text / count 与 rows 各判 list / 裸 QObject 判 generic。
- iter_tree ×3：QQuickItem 深度优先顺序与路径 `0/0/1/0/1/0` / 纯 Python QObject 树走 `children()` 分支 / 叶子只产出自身。
- _matches / resolve_all / resolve_one ×12：空选择器全命中 / type 包含匹配与失配 / role 匹配与失配 / objectName 匹配与失配 / text 包含匹配与失配 / text_equals 匹配与失配 / path 匹配与失配 / props 等值匹配与失配（含不存在属性读作 None）/ root 为 None 且无 context 返 `[]` / index 取第 n 个 / 无命中与 index 越界（边界值 index == len(hits)）各抛 LookupError。
- describe_node ×3：QQuickItem 含文本（visible/enabled 均在）/ 隐藏条目 visible 为 False 且无 text 键 / 纯 QtObject 无 visible/enabled 键。
2. **变异探针 `hidden_files/probe_adr617_selector.py`**：13 个，抓获 13，预期无操作 0，问题 0（日志 `hidden_files/probe_adr617_selector.log`）；探针全程恢复校验哈希一致；探针后目标测试重跑 45 passed（防 stale .pyc：探针脚本每轮恢复后删目标模块 `.pyc`，ADR-610 同款加固）。变异原文匹配数逐个实测为 1。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试 45 passed（首轮 28 则失败：`_qml_obj` 助手丢了 `_Tree`、component 析构连带删除 C++ 对象——ADR-616 同款陷阱，改模块级存活登记后通过；另 12 则失败：QtObject 在 QML 里没有 default property、子节点声明报 `Cannot assign to non-existent default property`——混合树改用 Item、QObject 分支改用纯 Python 对象树，见决策记录）。
- 覆盖率：定向覆盖跑（45 则 + test_adr478，exit 0）后 selector.py 全部 100%（117 句、0 缺失、62 分支、0 未走完弧）。
- ruff check 全仓通过；ruff format --check 通过（初版 1 文件待格式化，已格式化后目标测试重跑 45 passed）。
- 变异探针 `hidden_files/probe_adr617_selector.py`：13 个，抓获 13，预期无操作 0，问题 0；探针全程恢复校验哈希一致；探针后目标测试重跑 45 passed。
- 全量（覆盖跑，第一遍 `--source=src`）：**10889 passed / 0 failed / 1 warning**（上轮 10843 passed / 1 failed；总数 10889，+45 恰为本轮新增测试；上轮午夜抖动则本轮通过）。src/ 19785 句仍 100%（0 缺失、0 未走完弧）。
- 全量第二遍（`--source=tools,scripts`）：10889 passed / 0 failed / 1 warning；唯一 warning 为既有 tarfile DeprecationWarning。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-613/614/615/616 轮相同；14 警告为既有无关文档缺状态标记）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 基线比对

- 全量（本轮，`hidden_files/coverage_adr617_full_run.log`）：**10889 passed / 0 failed**（上轮 10843/1，总数 10889，+45 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- tools 全量（本轮，`hidden_files/coverage_adr617_tools.txt`）：selector.py 在全量跑里同样全部 100%（117 句 0 缺失、62 分支 0 未走完）；tools/ 整体 81% → 82%（4256 句 / 缺失 810 → 770，恰为 selector.py 的 40 缺失；未走完弧 31 → 14，恰为其 17 未走完弧）。
- 结论：新增失败 0，可提交。

## 已知局限

- tools/ 仍未 100%：剩余缺失在 loader / scenario / interact / snapshot / smoke / suite / app_run（子进程执行与需 QML 引擎的模块），留待后续轮次按同一模式逐个收口；本轮只锁了 selector。
- 定向基线的方法论修正：`--source=tools.ui_probe.<模块>` 的点分源在无 `tools/__init__.py` 的仓里解析不到模块——ADR-616 的定向基线同样报 `Module ... was never imported` 与 `No data to report`（其 100% 数字来自全量第二遍报告，非定向基线）。本轮定向覆盖改用 `--source=tools` + 报告 `--include` 单文件；ADR-616 的基线结论不受影响（全量数字已复核一致）。
- `infer_role` 第 132 行 else 弧（cursorPosition/edit 分支里 readOnly 为真→static-text）只在动态属性形态可达：静态声明的 readOnly 一定先走 129 行分支；本轮用 `setProperty("readOnly", True)` 的动态属性覆盖，见决策记录。
- 真实 QQC Button 自带 `checked` 属性：`infer_role` 的 checked 分支先命中，真实 Button 判为 checkbox 而非 button；button 分支只对无 checked 的 Button/Delegate 形态生效。这是生产行为现状，本轮只锁定、不改（改角色判定是行为变更，另立 ADR 评估）。
- QtObject 在 QML 里没有 default property：不能直接嵌套 QtObject 子节点；混合树测试改用 Item（default property 是 data），QObject 子项遍历分支改用纯 Python 对象树。

## 决策记录

- **为什么选 selector.py 而不是 scenario.py**：缺口最大仍是 scenario.py（334 缺失），但其主体是场景执行引擎，一轮收不完；selector.py 合计 117 句、缺失 40 句 + 17 弧，全部是纯函数与进程内可测分支（引擎操作只在进程内 QQmlEngine 上做），一轮可到 100%，且失效模式（选择器字段拼错静默失配、角色误判、路径漂移）此前全无进程内测试锁定，性价比最高。interact.py（80 缺失）与 snapshot.py（88 缺失）是下一轮候选。
- **为什么 `_qml_obj` 要模块级存活登记**：`_Tree` 只在助手局部存活时，返回 root 后 component 析构、连带删除它创建的 C++ 对象，28 则一并报 `Internal C++ object already deleted`（ADR-616 的 `_inject_fixture_model` 同款教训）。改模块级 `_LIVE_TREES` 登记，测试进程结束前不释放。
- **为什么混合树改用 Item 而不是坚持 QtObject**：QML 语法层面 QtObject 没有 default property，`QtObject { QtObject {} }` 在 setData 时即报 `Cannot assign to non-existent default property`，与运行时无关。Item 的 default property 是 data，可视子项进 childItems()、非可视子项进 data，iter_tree 的 QQuickItem 分支正好覆盖；QObject 的 `children()` 分支改用纯 Python 对象树覆盖，语义等价。
- **为什么动态 readOnly 能覆盖 132 行 else 弧**：`has_prop` 走 `metaObject().indexOfProperty`，动态属性不在 metaObject 里（恒为 -1），但 `property()` 能读到动态属性值。先探针实测确认（setProperty 前后 has_prop 恒 False、property() 随值变化、角色随之翻转），再写入测试；静态声明的 readOnly 永远先走 129 行分支，else 弧无其他可达形态。
- **为什么真实 Button 的角色断言是 checkbox 而不是 button**：实测 `Button { text: 'OK' }` 的 `checked` 属性索引为 77（AbstractButton 自带），`infer_role` 的 checked 分支先命中。测试锁的是生产实际行为，不是文档字面；若将来要 Button 判 button，需调整判定顺序并另立 ADR（场景里 button 角色的命中口径会变）。
- **为什么 index 越界测试取边界值 2 而不是 5**：`>=` 改 `>` 的变异只在 index == len(hits) 时才漏过；取 5 时两种写法都抛错，探针抓不住。边界值下变异改后落到 `hits[2]` 抛 IndexError，`pytest.raises(LookupError)` 失败，M11 得以抓获。
