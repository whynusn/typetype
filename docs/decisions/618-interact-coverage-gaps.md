# ADR-618: interact.py 目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：`tests/test_adr618_interact.py` 新增 45 则；生产代码一字未动，QML 一字未动
> 前置：ADR-617（selector.py 收口；其 tools 全量覆盖快照为本轮基线）；ADR-529 / ADR-532（脚本目标测试收口的模式：目标测试 + 变异探针）；ADR-477 / ADR-478（scroll_into_view 与 pump 已在进程内覆盖，本轮不重复）。

## 背景

- 覆盖率实测缺口：本轮先跑新鲜基线（`tests/test_adr477` + `test_adr478` + `test_adr617`，98 passed），`--source=tools` 下 interact.py 为 46%（163 句 / 80 缺失 / 72 分支 / 8 未走完弧，与 ADR-617 时点全量快照一致）。
- 缺失的性质：全部是进程内可测但无直接测试的分支——`resolve_key` / `resolve_modifiers` 整函数（此前只在场景子进程里间接走过）、`invoke_callable` 的 metaObject 扫描与信号发射分支、`Driver.find` 的上下文分支、`_scroll_flickable_into_view` 的四道守卫、`click` 的视口守卫与非可视项弧、`type_text` 三模式整函数、`press_key` / `call` / `set_prop` 整函数。
- 本轮收口 interact.py 全部进程内可测部分：键名/修饰键解析、三种 invoke 路径、find/locate、点击、三种文本注入、特殊键、方法调用、属性写入、滚动守卫分支。其余 tools/ 缺失（loader / scenario / snapshot / smoke / suite / app_run）仍须依赖 QML 引擎或真机，留待后续轮次按同一模式逐个收口。

## 决定

1. **新测试 `tests/test_adr618_interact.py` +45 则**，分八组——只加测试锁定，生产代码一字未动：
- resolve_key / resolve_modifiers ×8：int 直通 / 裸名 / `Key_` 前缀 / 未知键名抛错 / None 与空列表 / `Control` 后缀形 / 直接形与组合 / 未知修饰键抛错。
- invoke_callable ×9：Python Slot（echo/bump）/ 信号发射路径（连接槽观测到发射）/ QML JS 函数（greet/add）/ 查无此法抛错 / 非可调用属性值落到 meta 扫描分支（ro=7）/ None 值属性落到 meta 扫描分支（cb=null）/ 怪名 `"b'greet'"` 走到 invoke 分支（见决策记录）/ 怪名参数个数兜底 / 怪名多重载选择。
- Driver.find / locate ×3：上下文命中与缺失抛错 / locate 上下文路径为 `"context"` / 非上下文 locate 路径与类型。
- Driver.click ×4：真窗口点 MouseArea（计数 1）/ 无窗口点可视项 / 非可视项跳过事件注入 / 视口外抛错。
- Driver.type_text ×7：ime / key / set（真窗口）/ 未知模式抛错 / 无窗口 ime+key / 非可视项 ime+key / 双输入框焦点优先（见决策记录）。
- Driver.press_key ×3：Return 与带修饰键 F2（返回值字典 + Keys 处理器记录的键与修饰键）/ 无窗口走 root / 未知键名抛错。
- Driver.call / set_prop ×4：Python Slot 经 selector / QML JS 函数经 selector / set_prop 成功 / 只读属性写入失败抛错。
- _scroll_flickable_into_view 守卫 ×6：非 QQuickItem flickable / 无 contentItem 的 Item / 视口尺寸为 0 / 内容小于视口 / 内容恰等于视口且目标在外 / 目标在视口上方回滚（contentY 100→2）。
2. **变异探针 `hidden_files/probe_adr618_interact.py`**：26 个，抓获 22，预期无操作 4，问题 0（日志 `hidden_files/probe_adr618_interact.log`）；探针全程恢复校验哈希一致；探针后目标测试重跑 45 passed（防 stale .pyc：探针脚本每轮恢复后删目标模块 `.pyc`，ADR-610 同款加固）。变异原文匹配数逐个实测为 1。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试 45 passed（首轮 5 则失败：Python 桥对象 parent 到 QQuickItem 下 selector 找不到——改自成一棵树的根；TextInput 类名实为 `QQuickPre64TextInput`——改后缀断言；`int(KeyboardModifier)` 不可转——改 `.value`；`mapToScene` 不在 metaObject 方法表里——改用实测在表的 `mapFromItem`；QML 属性不在 PySide6 的 Python 属性暴露之列——改用 Python Property 走 92 行弧；见决策记录）。
- 覆盖率：定向覆盖跑（45 则 + test_adr477/478/617，101 passed）后 interact.py 全部 100%（163 句、0 缺失、72 分支、0 未走完弧）。
- ruff check 全仓通过；ruff format --check 通过（初版 1 文件待格式化，已格式化后目标测试重跑 45 passed）。
- 变异探针 `hidden_files/probe_adr618_interact.py`：26 个，抓获 22，预期无操作 4，问题 0；探针全程恢复校验哈希一致；探针后目标测试重跑 45 passed。
- 全量（覆盖跑，第一遍 `--source=src`）：**10934 passed / 0 failed / 1 warning**（上轮 10889 passed / 0 failed）。src/ 19785 句仍 100%（0 缺失、0 未走完弧）。
- 全量第二遍（`--source=tools,scripts`）：首跑 10932 passed / 2 failed——两处均为 `test_adr480` 索引检查（ADR 文件在本轮第一遍跑动中途落盘，第二遍开始时索引还是 617 行；见基线比对）；索引刷新（`regen_adr_index.py --apply`，+1 行）后单跑 `test_adr480` 10 passed，重跑全量第二遍：10934 passed / 0 failed / 1 warning；唯一 warning 为既有 tarfile DeprecationWarning。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-613/614/615/616/617 轮相同；14 警告为既有无关文档缺状态标记）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 基线比对

- 全量（本轮，`hidden_files/coverage_adr618_full_run.log`）：**10934 passed / 0 failed**（上轮 10889/0，总数 10934，+45 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- tools 全量（重跑，`hidden_files/coverage_adr618_tools2.txt`）：interact.py 在全量跑里同样全部 100%（163 句 0 缺失、72 分支 0 未走完）；tools/ 整体 82% → 84%（4256 句 / 缺失 770 → 690，恰为 interact.py 的 80 缺失；未走完弧 14 → 6，恰为其 8 未走完弧）。首跑 `coverage_adr618_tools.txt` 的 2 个失败节点经 `compare_full_run.py` 确认为仅有的新增失败，均为索引过期（上文），索引刷新后重跑归零。
- 结论：新增失败 0，可提交。

## 已知局限

- tools/ 仍未 100%：剩余缺失在 loader / scenario / snapshot / smoke / suite / app_run（子进程执行与需 QML 引擎的模块），留待后续轮次按同一模式逐个收口；本轮只锁了 interact。下一轮候选：snapshot.py（88 缺失）——但其 `snapshot_target` 依赖 loader.py（69 缺失），需先探 loader 的可测边界；或 smoke.py（80 缺失）。
- `invoke_callable` 的 metaObject 分支（105-112 行：候选按参数个数挑一个 + `Q_ARG`/`Q_RETURN_ARG` 调 `invokeMethod`）在 PySide6 下对真实方法名不可达：`QMetaMethod.name()` 返回 `QByteArray`，`method_name` 里 `str(QByteArray(b'greet'))` 得 `"b'greet'"`，与真实方法名永不相等，`candidates` 恒为空；真实方法（QML JS 函数、Python Slot、信号）全部走 py_attr 路径——QML JS 函数在 PySide6 里以 `MetaFunction` 属性暴露，`getattr` 直接拿到。本轮用怪名 `"b'greet'"` 锁定该分支的可观测行为（`invokeMethod` 被调起、QML 引擎以 `RuntimeError` 拒掉不存在的方法名），不改实现。修正 `method_name` 的 `QByteArray` 归一化（例如 `bytes(raw).decode()`）会让此前报 `AttributeError` 的调用改走 `invokeMethod`，是行为变更，另立 ADR 评估。
- `invoke_callable` 的 92 行 False 弧（属性值非 None 且不可调用）只在 Python 侧可达：QML 属性不在 PySide6 的 Python 属性暴露之列（`getattr(QML 项, "label")` 报 `AttributeError`，探针实测），QML 属性形态走 88 行 False 弧；本轮用 Python 只读 Property（ro=7）覆盖。
- `Driver` 构造标注要 `QApplication`，但测试只能用 `QGuiApplication`：同一进程已有 `QGuiApplication` 单例时再建 `QApplication` 报 `RuntimeError`（探针实测）；Driver 只用 `app.processEvents`（`QGuiApplication` 同款有）与 `QApplication.sendEvent`（静态方法），鸭子类型够用，见测试文件头。
- Python QObject 若 parent 到 QQuickItem 之下，`selector.iter_tree` 走 `childItems()` 便找不到（ADR-617 同款：非可视子项不在 `childItems` 里）；本轮桥对象自成一棵树的根。
- 本机 Qt 的 TextInput 类名是 `QQuickPre64TextInput`（实现类名，非文档名）；`mapToScene` 不在 `QMetaObject` 方法表里（`mapFromItem`/`mapToItem` 在），多重载怪名测试改用 `mapFromItem`（参数个数 2 与 5 两重载，探针实测）。
- 变异探针 4 个预期无操作：M23（contentItem 守卫：`mapToItem(None)` 不抛错、返 `(0,0)`，内容尺寸缺失读作 0 时下一道 `content<=view` 守卫兜底）、M24/M25（怪名分支：QML 引擎按方法名查找先失败，候选选择与返回类型不可观测）、M26（flickable 类型守卫：下一道 contentItem 守卫兜底）。四处均非“没测到”，是探针证实的不可观测。

## 决策记录

- **为什么选 interact.py 而不是 snapshot.py**：ADR-617 决策记录已点名 interact.py 与 snapshot.py 为下一轮候选；interact.py 合计 163 句、缺失 80 句 + 8 弧，全部是纯函数与进程内可测分支（引擎操作只在进程内 `QQmlEngine`/`QQuickView` 上做），一轮可到 100%，且失效模式（键名拼错静默失配、信号误调、焦点错位致输入落到别的框、视口外静默点空）此前全无进程内测试锁定，性价比最高。snapshot.py（88 缺失）需经 loader.py 加载真实 QML 目标，依赖链更长，留待下一轮。
- **为什么用怪名 `"b'greet'"` 锁定 105-112 行而不是加 pragma**：ADR-613 的 pragma 只用于已证全输入不可达的分支；此处分支以怪名输入真实可达（探针 spy 证实 `invokeMethod` 被调起），pragma 会把“可达”写成“不可达”，不诚实。怪名测试锁的是生产实际行为（引擎拒掉不存在的方法名），且是一根绊线：将来修正 `method_name` 的 `QByteArray` 归一化时，此则会失败，迫使修改者同步更新测试与 ADR。
- **为什么双输入框测试能抓获 M22 而单输入框不能**：无焦点项时窗口也会把输入法事件递给目标（探针实测：无 `focus: true` 的单框，ime 仍落到目标），`forceActiveFocus` 的缺失不可观测；焦点已在 ti2 上时，不先聚焦 ti1，提交会落到 ti2（探针实测：ti1 空、ti2 得 "hello"）。双框测试把“先聚焦目标”变成可观测行为。
- **为什么 `_Bridge` 要自成一棵树的根**：首轮失败：`bridge.setParent(root)` 后 `Driver.call` 报 `LookupError`——`iter_tree` 对 QQuickItem 只走 `childItems()`，Python QObject 子项不在其中（ADR-617 的 QtObject 混合树同款教训）。桥对象作 Driver 根时 `resolve_one` 首个即命中根本身。
- **为什么 `label` 测试改用 Python Property**：首轮失败：`root.property("label")` 返 `None`——`_QML_FUNCS` 里根本没有 `label` 属性（与探针 QML 搞混了）；补上属性后仍不走 92 行弧——探针实测 `getattr(QML 项, "label")` 报 `AttributeError`，QML 属性不在 PySide6 的 Python 属性暴露之列。92 行 False 弧只能用 Python 侧非可调用属性值（只读 Property ro=7）覆盖。
- **为什么多重载怪名测试改用 `mapFromItem`**：首轮失败：`mapToScene` 不在 `QMetaObject` 方法表里（`getattr` 能拿到它是另一回事——PySide6 的属性暴露与 meta 方法表不是同一张表），怪名候选为空报 `AttributeError`。探针实测方法表：`mapFromItem` 有参数个数 2 与 5 两重载，`mapToItem`/`mapFromGlobal`/`mapToGlobal` 同款在表。
- **为什么 M23/M26 记预期无操作而不是补测试**：M23 的 contentItem 守卫失效后，`mapToItem(None)` 返 `(0,0)` 不抛错，且无 contentItem 的对象其 content 尺寸也缺失（读作 0），下一道 `content<=view` 守卫恒跳过，返回值恒为 False；M26 同理，下一道守卫兜底。两者是防御性守卫的层叠，删除任一道都不改变可观测行为——探针证实，不是测试缺口。
