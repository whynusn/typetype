# ADR-527: 分层门禁剩余分支盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 剩余分支盲区目标测试收口（`tests/test_adr527_layering_coverage_gaps.py` 新增 75 则）+ 文档同步；门禁口径一字未动，生产代码一字未动，QML 一字未动
> 前置：ADR-491/492/493/494/495/496/497/498/503/504/505/506/507/509/511/514/516/517（分层门禁链）；ADR-519（脚本目标测试收口的模式：importlib 按路径导入脚本模块 + 目标测试 + 变异探针 + 端到端/子进程接线锁定）；ADR-526（上一轮同款收口，其已知局限点名本脚本为后续候选）。

## 背景

- 覆盖率实测缺口：18 个门禁测试文件合跑 533 则后，`coverage --branch` 显示 `scripts/check_layering.py` 为 88%，缺 80 行、62 处分支未走完。门禁链 ADR-478→517 已把判定口径闭合，但脚本入口形态的分支覆盖从未单独立项：折叠器（`_fold_const_str` / `_fold_const_int` / `_format_width_too_large`）的失败回落分支、getattr 解析器（`_resolve_getattr_module` / `_resolve_getattr_dynamic` / `_resolve_dynamic_expr` / `_resolve_module_alias` / `_is_getattr_func`）的不可见路径、绑定收集（`visit_ImportFrom` / `_drop_base_bindings` / `_bind_attribute_target` / `_bind_subscript_target` / `_clear_target` / `_bind_target` / `_bind_for_target` / `visit_AsyncFor` / `visit_AsyncWith`）的重绑清除分支、相对字面量解析（`_resolve_module` / `_resolve_dynamic_literal`）的边界形态、站点收集与文件/树/入口（`_is_dynamic_import_call` / `_DynamicImportSiteVisitor` / `list_dynamic_import_sites` / `check_file` / `check_tree` / `main()`）的入口分支。若有人把其中一处守卫改错（如重绑不清、折叠失败改返值、基别名还原漏分支），行为会静默变化。
- 三处初看像死分支的形态实测可达，不删代码：994（`_resolve_getattr_dynamic` 末段别名表命中）、1127-1128（`_resolve_dynamic_expr` 属性分支末段别名表命中）、1193-1195（`_resolve_dynamic_expr` 下标 getattr 分支别名表命中）——触发形态都是“基别名指到后成模块别名”：`h = self` 后 `self = importlib` / `self = builtins`，`getattr(h, …)` / `h.import_module` / `h["getattr"]` 经规范基路径查别名表命中（`_resolve_attr_path` 对名字先做 `_resolve_base`，而 `_resolve_module_alias` 查的是原始名，两表查询键不同，故前者 None、后者命中）。本轮以行为测试锁定，不删代码、不改口径。

## 决定

1. **新测试 `tests/test_adr527_layering_coverage_gaps.py` +75 则**，分六组（探针 `hidden_files/probe_adr527_layering_gaps.py` 实测 65 组 + `hidden_files/probe_adr527_layering_files.py` 实测 11 组逐一核对，预期违规数全部一次写对，含 1 处探针计数 bug 修正：站点违规文本含“动态导入”字样，边违规须按“总数 − 站点数”计，不可按文本子串数）：
   - 模块 / 层解析 ×4：相对导入 level 超深（338->337）、`from . import`（340->342）、backend 外文件（362-363 + 2127，白盒直调 `check_file`）、config 非 container 文件导 config 目标（391）。
   - 折叠器 ×10：`%` / `.format()` / f-string 失败回落×8（571、590、637、642、663、666-667、675、703）+ f-string 非法转换码 / 非法段白盒×2（715、721，语法器产不出该值 / 该形态）。
   - getattr 解析 ×23：一参 getattr（534 + 949）、目标下标形路径不可见（543）、目标非常量形（952）、目标嵌套基路径（978->983）、无导入原名（980 + 991、1123-1124、1148、868-869）、经基别名取模块别名（994、1127-1128）、经基别名取 builtins 别名（982、1193-1195、870-871）、嵌套目标 import 成员（989）、属性绑定名即 getattr（812）、未绑定属性形 getattr（806->808）、下标形 getattr 嵌套基（867->872、1190->1196）、下标形 getattr 基路径不可见（874）、下标形 getattr 未绑定单段基（1194->1196）、下标形 getattr 基别名非 builtins（870->872）、属性形 getattr 嵌套基（1094）、拼接式基属性形（502）、白盒直调×3（528、943、502）。
   - 绑定收集 ×19：`from importlib import *`（1293）、`from builtins import` 非导入名（1305->1291）、`from os import *`（1312->1311）、基名重绑清下标绑定（1325）+ 对照、属性 / 下标绑定基路径不可见（1463、1494）、`del` 各形态×5（1526->exit、1528->exit、1532->exit、1535、1538）、非常规清除目标白盒（1544->exit）、非常规绑定目标白盒（1587->exit）、解包星号右值过短（1574）+ 对照、解包长度不等（1586）、顶层星号目标（1587-1588）、for 解包元素形态不齐（1630）、async for（1639-1640）、async with（1661-1663）。
   - 站点 / 文件 / 树 / 入口 ×13：相对字面量 level 超深（1888->1887）、相对字面量无 rest（1890->1892）、一参 getattr 即时调用（1967）、getattr 成员非常量经别名（1978）、async def 内站点（2024）、`__pycache__` 跳过（2071 + 2193）、语法错误文件跳过（2074-2075 + 2130-2131）、`from . import` 模块为空（2142）、`main()` 干净 / 脏树（2200-2213）+ 子进程干净 / 脏树 / `--help`（2217 行为锁定）。
   - 真实树回归 ×1：真实树仍零违规（边与站点双双为空）。
   - 全部 0 违规组锁定“不可见即不报、重绑即清除”，1 违规组锁定“收口后仍报且仅报 1 条”；口径不变——本轮只锁既有行为，生产代码一字未动，无旧 HEAD 对照必要（ADR-526 同款：改前改后行为一致；本轮连死分支删除都没有）。
2. **生产代码一字不动**：折叠器、getattr 解析器、绑定收集、站点收集、文件扫描、`main()` 均未改；只加测试锁定。ARCHITECTURE.md 未动——分层门禁节的事实（判定口径、登记制、两处 runner 调用）无变化。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 527 行）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `tests/test_adr527_layering_coverage_gaps.py`（新） | 75 则：模块/层解析×4、折叠器×10、getattr 解析×23、绑定收集×19、站点/文件/树/入口×13、真实树回归×1（含 6 则白盒直调：折叠非法转换码、非法段、非常规解析节点、非常规清除/绑定目标） |
| `docs/decisions/527-layering-coverage-gaps-target-tests.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 527 行） |

## 验证

- 目标测试：`tests/test_adr527_layering_coverage_gaps.py` **75 passed**（首轮 70 则一次写对 69 则，1 则预期写错后修正：`_one_edge` 助手断言“动态导入”，静态导入边违规的文案是“导入”——助手改为 verb 参数；覆盖率复核新现 4 处后补 4 则；再补 1 则后 75 则）。
- 覆盖率：18 个门禁测试文件 + 本文件共 608 则跑完后，`scripts/check_layering.py` 分支覆盖率由 88% 升至 **99%**（822 行，仅剩 2217 行 `__main__` 接线——子进程冒烟已锁行为，不在 pytest 进程内故统计缺失，属预期，ADR-525/526 同款处理）。
- 变异探针（`hidden_files/probe_adr527_layering_mutations.py`，改后恢复、恢复后 git diff 仅剩本轮新增测试文件）：
  - 变异 M1：571 一元操作数不可折叠改返 0→1 则失败（B1）。
  - 变异 M2：590 中段宽度守卫失效→1 则失败（B2）。
  - 变异 M3：663 `%` 单实参不可见改返模板→1 则失败（B5）。
  - 变异 M4：870-871 下标形 getattr 别名分支失效→1 则失败（C21）。
  - 变异 M5：994 经基别名取模块别名失效→1 则失败（C9）。
  - 变异 M6：1325 基名重绑不清下标绑定→1 则失败（D4）。
  - 变异 M7：1538 del 不清下标绑定→1 则失败（D11）。
  - 变异 M8：1574 解包星号右值过短不清目标→1 则失败（D13）。
  - 变异 M9：1967 一参 getattr 即时调用谎称动态导入→1 则失败（E3）。
  - 变异 M10：2071 `__pycache__` 跳过失效→1 则失败（E6）。
  - 10 变异全 OK。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：改动文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（527 行）；编号 001–527 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr527.txt`）：**7981 passed / 0 failed**（上轮 7906/0，+75 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。
