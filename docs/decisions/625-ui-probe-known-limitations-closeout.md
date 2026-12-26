# ADR-625: ui_probe 收口线已知局限收口——method_name 解码修复 + 三项测试收口

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：`tools/ui_probe/interact.py`（method_name 的 QByteArray 解码修复，生产代码改动 3 行 + docstring 修正）；`tests/test_adr625_closeout.py` 新增 8 则；`tests/test_adr618_interact.py` 四则怪名测试改断言 + 文件头说明更新；QML 一字未动
> 前置：ADR-618（invoke_callable 收口；其已知局限“修正 method_name 的 QByteArray 归一化是行为变更，另立 ADR 评估”即本轮）、ADR-619（binding_loops 真实加载抓不到）、ADR-620（snapshot_target 防御弧）、ADR-624（M67 以探针超时抓获）；ADR-472（多轮小遗留合一轮收口的先例）。

## 背景

ui_probe 收口线（ADR-610→624）把 tools/ 缺失清零后，剩下四项挂在各轮“已知局限”里的尾巴。本轮逐项实测后收口，其中一项是真实生产缺陷，其余三项是测试收口：

- **ADR-618 遗留（生产缺陷）**：`invoke_callable` 的 `method_name` 把 `QMetaMethod.name()` 返回的 `QByteArray` 当 `str()` 处理，得 `"b'greet'"` 形式，与真实方法名永不相等；`isinstance(raw, bytes)` 分支恒为假（`name()` 从不返回 `bytes`）。后果：metaObject 路径对任何真实方法名都不可达——方法若未暴露为 Python 属性，`invoke_callable` 误报 `AttributeError`，而不是调起它。
- **ADR-619 遗留**：`LoadResult.binding_loops` 在真实加载时“抓不到”（width/height 互绑的 QML 加载后 `messages` 为空）。当时只锁了纯单元测试。
- **ADR-620 遗留**：`snapshot_target` 的 `or not harness._instances` 防御弧在真实 harness 上不可达（ok 即有实例），当时用替身 harness 覆盖。
- **ADR-624 遗留**：M67（`--all`/`--scenario` 分支互换）在 runpy 守卫测试里改走真实 discover + 真实子进程场景，只能靠探针 60 秒超时抓获，信号弱于断言。

## 决定

1. **修复 `method_name`（`tools/ui_probe/interact.py`，生产代码改动）**：`QByteArray` 先按字节解码（`bytes(raw).decode()`），`bytes` 仍走 `.decode()`，其余走 `str()` 兜底；补 `QByteArray` 导入。`invoke_callable` 的 docstring 同步修正：QML JS 函数在 PySide6 里以 MetaFunction 属性暴露、走属性路径（此前 docstring 误写“没有 Python 属性”）；metaObject 路径是防御性兜底。修后行为：真实方法名可匹配；怪名 `"b'greet'"` 不再匹配任何方法。
2. **ADR-618 四则怪名测试改断言**（`tests/test_adr618_interact.py`）：`"b'greet'"` / `"b'mapFromItem'"` 四则改报 `AttributeError`（匹配不到方法），文件头说明更新为“ADR-625 已收口该已知局限”。
3. **新测试 `tests/test_adr625_closeout.py` +8 则**，分三组——只加测试锁定，生产代码除第 1 条外一字未动：
- 假 metaObject ×6（假 `QMetaMethod`/`QMetaObject`/`QObject` + 替身 `QMetaObject.invokeMethod`，只录调用）：QByteArray 名解码后真实名匹配（修前报 AttributeError）、同名两重载按实参数量选（2/5 各一则）、无匹配重载走 `candidates[0]` 兜底且 args 截断为 2、str 名走 `str()` 兜底、未知名报 AttributeError、非可调用属性落到 metaObject 扫描后报 AttributeError。
- binding_loops 真实加载 ×1：发散环 QML（`width: height + 1` / `height: width + 1`，写 `tmp_path`、走真实 `OffscreenHarness.load`）断言 `binding_loops` 恰 1 条、severity warning、文案以 `Binding loop detected for property "width"` 结尾。
- M67 加固 ×1：`main([])` 直调 + `discover_scenarios` 替身抛错——未给 `--scenario`/`--all` 时 paths 本就是空列表，discover 根本不应被调；互换后必调替身、断言即抓获。
4. **ADR-620 防御弧只核实、不重复加测**：`tests/test_adr620_snapshot.py` 的 `test_target_ok_but_no_instances_returns_no_root`（替身 harness）已覆盖，本轮确认其在基线内通过。

## 验证

- 探针（本轮新写，只读、不改仓库文件，`/tmp/adr625_probe.py`、`/tmp/adr625_probe2.py`、`/tmp/adr625_probe3.py`）：
- 探针 A：真实 QML 对象的 60 个 meta 方法逐个核查——`QMetaMethod.name()` 全是 `QByteArray`、`isinstance(raw, bytes)` 全为 False；`bytes(QByteArray(b"greet"))` 与 `.data()` 均为 `b"greet"`，可解码；`getattr(root, "greet")` 为 MetaFunction、可调；修前 `invoke_callable(root, "b'greet'")` 报 `RuntimeError`（Qt 侧打印 `No such method ...::b'greet'(QVariant)`）。
- 探针 A3：同一真实对象的 60 个 meta 方法中，**0 个**走不到 getattr——修后 metaObject 路径仍无已知的真实触发对象，保留作防御性兜底，不删除（删掉会改动未知名 exotic 对象的 AttributeError 契约，且兜底本身零成本）。
- 探针 B：非发散环（width: height / height: width）真实加载后 `messages` 与 `binding_loops` 均为 `[]`——环根本不触发（0→0 无变化），ADR-619 的“抓不到”是 fixture 选错，不是属性失效。
- 探针 B2：发散环真实加载后 `messages` 当场含 1 条 warning `Binding loop detected for property "width"`，`binding_loops` 同样 1 条——属性是活的。
- 探针 A2（已否决的思路）：QML `property int update: 7` 并未遮住 `QQuickItem::update`——`getattr` 仍返回 C++ 方法；且该 property 未注册进 metaObject（`propertyCount` 44，无 update）。属性遮蔽方法名走不到 metaObject 路径，故不用它做真实名测试。
- 目标测试 8 则新测试 + 4 则改断言：定向覆盖跑（`test_adr625` + `test_adr618/619/620/624`）**202 passed**；interact.py 165 句、缺失只剩 203/243 两行滚动代码（全量跑里由其余测试覆盖，见基线比对）；loader.py 100%；scenario.py 99%（剩 525->539 不可达弧，ADR-624 已证）；snapshot.py 100%。
- ruff check 全仓通过；ruff format --check 通过（新测试文件与探针脚本各 1 处格式问题，已修）。
- 变异探针 `hidden_files/probe_adr625.py`：**10 个，抓获 10，预期无操作 0，问题 0**（日志 `hidden_files/probe_adr625.log`）；探针全程恢复校验哈希一致；探针后目标测试重跑 12 passed（8 则新测试 + 4 则改断言的怪名测试）。逐个计数：M1/M3 各 7 失败（3 则假 metaObject + 4 则怪名）、M2 3 失败（3 则假 metaObject；怪名测试仍过——bytes 与 str 比对恒不等）、M4–M10 各 1 失败（恰为对应的一则）。M4 的抓获靠 5 参数调用（2 参数调用下截断会把差异抹掉）；M5/M6 的抓获靠 3 参数调用的截断计数。
- 全量（覆盖跑，第一遍 `--source=src`）：**11140 passed / 0 failed / 1 warning**（上轮 11132 passed / 0 failed，+8 恰为本轮新增测试；四则改断言不增总数）。src/ 19785 句仍 100%（0 缺失、0 未走完弧）。唯一 warning 为既有 tarfile DeprecationWarning（test_update_adapter.py），与上轮相同、与改动无关。
- 全量第二遍（`--source=tools,scripts`）：**11140 passed / 0 failed / 1 warning**；tools/ 整体仍 99%（4256 句 / 缺失 0，剩 1 未走完弧 525->539，ADR-624 已证不可达；interact.py 165 句 0 缺失——本轮修复新增的 2 句全部覆盖）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-624 轮相同；14 警告为既有无关文档缺状态标记）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 基线比对

- 全量（本轮，`hidden_files/coverage_adr625_full_run.log`）：**11140 passed / 0 failed**（上轮 11132/0，总数 11140，+8 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- tools 全量（重跑，`hidden_files/coverage_adr625_tools.txt`）：interact.py 在全量跑里 165 句 0 缺失；tools/ 整体 99% 不变（缺失仍为 0）。
- 结论：新增失败 0，可提交。

## 已知局限

- metaObject 路径修后仍无已知的真实触发对象（探针 A3：真实 QML 对象 60 个 meta 方法全可经 getattr 拿到）。它是防御性兜底：只有方法未暴露为 Python 属性时才走到；其正确性由假 metaObject 组锁定，真实触发场景若将来出现，调用方按真实名即可走通，不再误报 AttributeError。
- `method_name` 的 `bytes` 分支（`raw.decode()`）在 PySide6 下不可达（`name()` 从不返回 `bytes`）；保留作跨绑定兼容，行覆盖由 `str()` 兜底侧提供，不单独断言。
- binding_loops 的真实加载测试只锁发散环：非发散环（0→0 无变化）在 Qt 语义里根本不触发警告，不是不报——测试不应对它断言有环。
- M67 的 runpy 守卫测试本身未动：runpy 在全新命名空间重跑模块，monkeypatch 够不着；本轮新增的 `main([])` 直调测试提供断言级抓获，守卫测试仍由探针超时兜底（ADR-624 同款）。
- tools/ 唯一剩余缺口仍是 scenario.py 525->539 不可达弧（ADR-624 已证按构造不可达）；不改生产代码的前提下，tools/ 99% 即天花板。

## 决策记录

- **为什么修 method_name 而不是删 metaObject 分支**：分支本身的逻辑（按参数个数选重载 + Q_ARG/Q_RETURN_ARG 调 invokeMethod）是对的，错的只是名字归一化这一行；探针证实修后真实名可匹配。删除分支会收窄 `invoke_callable` 对 exotic 对象（未暴露为 Python 属性的方法）的支持，且 ADR-618 已用怪名测试把分支行为锁死——修一行、改四则断言，比删分支的风险小。
- **为什么用假 metaObject 而不用真实隐藏方法做测试**：探针 A3 实测真实 QML 对象上 0 个隐藏方法；属性遮蔽的思路也被探针 A2 否决（PySide6 的 getattr 优先返回 C++ 方法，且同名 QML property 未注册进 metaObject）。替身只钉 `method_name` 的返回值与 `invokeMethod` 的调用实参，`invoke_callable` 自身的分支（候选过滤、重载选择、args 截断、未知名 raise）全部真实执行；真实求值路径由 ADR-618 的真实对象测试锁定。
- **为什么 M4 的抓获靠 5 参数调用**：2 参数调用下，错选 5 参数重载后 `args[:5]` 对 2 个实参截断仍得 2 个，录到的调用实参数量相同、不可观测；5 参数调用错选 2 参数重载后截断为 2 个，方可观测。M5/M6 同款：只用 3 参数调用才能观测截断差异。
- **为什么 binding_loops 测试用发散环而不用 ADR-619 的互绑**：ADR-619 的互绑 fixture（width: height / height: width）在 Qt 语义下不触发警告——两个绑定求值均为 0、无变化、无环；探针 B/B2 对比证实这是 fixture 选错。发散环（+1 递推）是 Qt 文档意义上的真环，警告确定性出现。
- **为什么 M67 加固不改 runpy 守卫测试**：runpy 在全新命名空间重跑模块，测试里对已导入模块的 monkeypatch 够不着；改守卫测试本身（例如改 cwd）会让互换变异反而通过（空目录 discover 不到场景、同样返回 2），属于反向加固。直调 `main([])` + 替身抛错是唯一能断言级抓获该互换的位置。
- **为什么本轮合四项收口而不分四轮**：四项各自都小（生产改动 3 行、其余全是测试），且同属“ui_probe 收口线遗留”同一主题；ADR-472 同款做法（同一轮收不同区域的小遗留，合一个 ADR）。
- **下一轮候选**：tools/ 缺失已归零、src/ 100%——覆盖率收口线至此到顶（只剩 525->539 不可达弧）；下一里程碑需另找方向：回到“布局自己会说话”主线的下一页（六页 + 主壳已收口，需盘点对话框/组件级剩余项），或 texts/hub 两仓的待办。盘点见本轮 daily 备忘。
