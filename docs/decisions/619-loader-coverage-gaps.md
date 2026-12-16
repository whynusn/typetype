# ADR-619: loader.py 目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：`tests/test_adr619_loader.py` 新增 23 则；生产代码一字未动，QML 一字未动
> 前置：ADR-618（interact.py 收口；其 tools 全量覆盖快照为本轮基线）；ADR-529 / ADR-532（脚本目标测试收口的模式：目标测试 + 变异探针）；ADR-615（LoadResult 构造已覆盖，本轮只补 `binding_loops` 属性本身）。

## 背景

- 覆盖率实测缺口：本轮先跑新鲜基线（`tests/test_adr615` + `test_adr617` + `test_adr618` + `tests/test_adr619`，145 passed），`--source=tools` 下 loader.py 为 23%（96 句 / 69 缺失 / 22 分支 / 0 未走完弧，与 ADR-618 时点全量快照一致）。
- 缺失的性质：全部是进程内可测但无直接测试的分支——`OffscreenHarness.__init__` 整函数（RinUIWindow + mock bridge 装配，此前只在子进程里间接走过）、`load()` 整函数（相对/绝对目标、三种 fixture 形态、fixture 失败、create() 返回 None）、`close()` 整函数、`_error_dict` 整函数、`LoadResult.binding_loops` 属性（report.py 只用字典键，从未调过该属性）。
- 本轮收口 loader.py 全部进程内可测部分：真实 harness 一次构造覆盖 load() 全部路径；`__init__` / `close()` 依赖进程全局状态的分支（QApplication 单例是否已存在、repo_root 是否已在 sys.path、环境变量是否预置）用替身确定性覆盖两弧。其余 tools/ 缺失（scenario / snapshot / smoke / suite / app_run）仍须依赖 QML 引擎或真机，留待后续轮次按同一模式逐个收口。

## 决定

1. **新测试 `tests/test_adr619_loader.py` +23 则**，分三组——只加测试锁定，生产代码一字未动：
- LoadResult / `_error_dict` ×3（纯单元，无需 Qt 应用）：`binding_loops` 只滤出含 "Binding loop" 的消息 / 无消息时为空并断言默认值 / `_error_dict` 直测（假错误对象：message/line/column 原样转换）。
- 真实 harness ×13（模块级单例，一次构造约 1 秒，load 全组共用）：`__init__` 装配断言（repo_root 已解析 / `QML_DISABLE_DISK_CACHE` 为 "1" / engine 与 mock bridge 就位 / 临时目录在盘上）；仓库外路径用绝对目标 / 仓库内路径用相对目标；缺失文件报组件错误；坏 QML 报 `Expected token `;'`（line 2 / column 31）；坏 QML + fixture 时跳过 fixture 解析（错误表只有 1 条编译错误）；required 属性缺失致 `create()` 返回 None（错误取自 create 后 `errors()`）；字面量 fixture 经 `createObject` 注入（读回 `"hello"`）；`$qml` fixture 注入 `'from-expr'`；`$listmodel` fixture 注入后非空；fixture 解析失败记为加载错误（line/column 均为 0，且不创建实例）；空 fixture 表走 `create()`；close 前先加载（否则清空断言是空泛的，见决策记录）+ close 清空实例/组件表、删临时目录、二次 close 安全。
- 替身 harness ×7（`__init__` / `close` 的进程全局状态分支）：无现存 app 时自建 QApplication（argv 为 `-platform offscreen`，sys.path 补 repo_root，上下文属性 ThemeManager / qmlDebug / resourceBaseUrl / appBridge 均已设置）；已有 app 时复用且 close 不碰引用；repo_root 已在 sys.path 时不重复插入；预置 `QML_DISABLE_DISK_CACHE=0` 时 setdefault 不覆盖；`UI_PROBE_QT_PLATFORM=xcb` 时 argv 跟随；mock bridge 创建失败抛 `RuntimeError`；替身 tmpdir 只清理一次（二次 close 不重复清理）。
2. **变异探针 `hidden_files/probe_adr619_loader.py`**：26 个，抓获 26，预期无操作 0，问题 0（日志 `hidden_files/probe_adr619_loader.log`）；探针全程恢复校验哈希一致；探针后目标测试重跑 23 passed（防 stale .pyc：探针脚本每轮恢复后删目标模块 `.pyc`，ADR-610 同款加固）。变异原文匹配数逐个实测为 1。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试 23 passed（首轮即全过；close 测试初版未先加载，见决策记录）。
- 覆盖率：定向覆盖跑（23 则 + test_adr615/617/618，145 passed）后 loader.py 全部 100%（96 句、0 缺失、22 分支、0 未走完弧）。
- ruff check 全仓通过；ruff format --check 通过（初版 1 文件待格式化，已格式化后目标测试重跑 23 passed）。
- 变异探针 `hidden_files/probe_adr619_loader.py`：26 个，抓获 26，预期无操作 0，问题 0；探针全程恢复校验哈希一致；探针后目标测试重跑 23 passed。
- 全量（覆盖跑，第一遍 `--source=src`）：**10957 passed / 0 failed / 1 warning**（上轮 10934 passed / 0 failed）。src/ 19785 句仍 100%（0 缺失、0 未走完弧）。
- 全量第二遍（`--source=tools,scripts`）：**10957 passed / 0 failed / 1 warning**；唯一 warning 为既有 tarfile DeprecationWarning。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-613/614/615/616/617/618 轮相同；14 警告为既有无关文档缺状态标记）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 基线比对

- 全量（本轮，`hidden_files/coverage_adr619_full_run.log`）：**10957 passed / 0 failed**（上轮 10934/0，总数 10957，+23 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- tools 全量（重跑，`hidden_files/coverage_adr619_tools.txt`）：loader.py 在全量跑里同样全部 100%（96 句 0 缺失、22 分支 0 未走完）；tools/ 整体 84% → **86%**（4256 句 / 缺失 690 → **621**，恰为 loader.py 的 69 缺失）。
- 结论：新增失败 0，可提交。

## 已知局限

- tools/ 仍未 100%：剩余缺失在 scenario / snapshot / smoke / suite / app_run（子进程执行与需 QML 引擎的模块），留待后续轮次按同一模式逐个收口；本轮只锁了 loader。下一轮候选：snapshot.py（88 缺失）——本轮已锁 loader，`snapshot_target` 的依赖链已打通；或 smoke.py（67 缺失）。
- `OffscreenHarness` 在全量套件里恒为 `_owns_app=False`（跑到本文件时 QGuiApplication 早已存在）；单跑本文件时恒为 True。两弧均由替身组确定性覆盖，真实组覆盖的是“当时进程状态给出的那一弧”。
- 真实 harness 的 close() 在 `_owns_app=True` 时会把 `self.app` 置 None（生产代码既有行为：进程退出期静态析构与后台 daemon 线程冲突，实测全量跑到 100% 后 SIGABRT，见 loader.py 注释）。单跑本文件时发生在模块 teardown、进程随即退出，无影响；全量跑里 `_owns_app` 恒为 False，不触发。
- `binding_loops` 在真实加载时抓不到（探针实测：width/height 互绑的 QML 加载时 MessageCollector 收不到 "Binding loop"）；本轮用直接构造 LoadResult 的纯单元测试锁定该属性，真实绑定环的捕获仍由 `tests/ui_probe/test_qml_smoke.py` 的场景覆盖。

## 决策记录

- **为什么选 loader.py 而不是 snapshot.py**：ADR-618 已知局限点名 snapshot.py 为下一轮候选，但其 `snapshot_target` 依赖 loader.py（69 缺失）；先锁 loader 既是 96 句一轮可到 100% 的独立收口，也打通 snapshot 的依赖链。loader 失效模式（装配时 mock bridge 失败静默、fixture 解析失败被吞、组件与实例生命周期脱钩致实例提前释放）此前全无进程内测试锁定，性价比最高。
- **为什么 __init__/close 的分支用替身而不用真实 app 状态**：`_owns_app` 与 sys.path 弧取决于进程全局状态，在全量套件与单跑本文件时跑到的弧正好相反，真实测试无法确定性覆盖两弧；替身只替换重量级依赖（QApplication / RinUIWindow / parse_bridge_file / write_mock_bridge / QQmlComponent / tempfile），分支逻辑本身仍是生产代码在跑。load() 的全部路径由真实组覆盖，替身不碰 load()。
- **为什么 close 测试必须先加载**：初版 close 测试构造 harness 后直接 close，`_instances` 与 `_components` 本就为空，清空断言是空泛的——探针 M14（删 `_instances.clear()`）与 M26（删 `_components.clear()`）初跑均未抓获。补加载后两则断言变为实质断言，探针重跑 26/26 抓获。
- **为什么 M16 变异原文要带注释行**：`if self._owns_app:` 在 loader.py 出现两次（__init__ 建 app 分支与 close 释放分支），裸串匹配数为 2；带上 close 分支独有的注释行后匹配数为 1。
- **为什么不用 `git checkout --` 恢复探针变异**：ADR-618 同款：探针脚本只写回自己读到的原文并校验哈希，绝不触碰工作树其他改动。
