# ADR-524: L1 规则调试脚本目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`scripts/debug_rule.py` 目标测试收口（`tests/test_debug_rule.py` 新增 26 则）+ 非 dict 规则干净拒绝修复（`load_rule` 两处 dict 守卫）+ 文档同步；OTA 链（ADR-519–523）、门禁链（ADR-478–518）、QML 一字未动
> 前置：ADR-013（`debug_rule.py` 在“删除孤儿脚本”时被记录为合法调试工具）；ADR-519（脚本目标测试收口的模式：importlib 按路径导入脚本模块 + 目标测试 + 变异探针 + 端到端/子进程接线锁定）。

## 背景

- 加载侧无直接测试：`load_rule` 的“文件直接 rule / source 对象解包 / 无 rule_id 回退 path.stem / CLI 直接 rule / source 对象解包 / 无 rule_id 回退 `cli-rule` / 文件优先于 CLI / `rule` 键非 dict 时按直接 rule 处理”此前均无断言——若有人把 `rule_id` 默认值改掉，调试输出的规则标识会静默变化；若把文件优先改成 CLI 优先，`--rule-file` 与 `--rule-json` 同给时的行为会翻转。
- 错误退出无测试：文件不存在与“两个来源都没给”的 `sys.exit(1)` + stderr 文案此前无断言——若有人把退出码改成 0，CI/脚本调用方会把加载失败当成成功继续跑。
- main() 打印与透传无测试：`rule_id` / request / extract / transform / pagination 五行 + 60 横线、条目逐行打印（`entry_id` / title repr / char_count / authority / content 前 80 字）、`--max-pages` / `--max-bytes` 透传、`httpx.Client(timeout=10.0, trust_env=False)` 构造此前均无断言——若有人把预览截断删掉，长正文会整段刷屏；若把 `trust_env=False` 删掉，调试脚本会走环境代理，与生产解释器的隔离口径不一致。
- 空条目分支无测试：`list_entries` 返回 `[]` 与 `None` 都走“未抓到任何条目”四条原因 + 首条请求 URL（缺省 `N/A`）并以 0 退出，此前无断言——若有人把退出码改成 1，空结果会被调用方误判为失败；若把首条 URL 的 `N/A` 兜底删掉，无 request 的规则会在空分支抛 `AttributeError`。
- 非 dict 规则是真 bug：`--rule-json '[1, 2]'` 时 `load_rule` 原样返回列表，`main()` 的 `rule.get(...)` 抛 `AttributeError`；文件侧 JSON 数字时 `"rule" in data` 直接抛 `TypeError`。调试工具的非法输入应以退出码 1 + 一行 stderr 干净拒绝，而不是 traceback。

## 决定

1. **新测试 `tests/test_debug_rule.py` +26 则**，分四组：
   - `load_rule` 文件侧 ×8：直接 rule 用 path.stem 作 rule_id、source 对象解包 rule + rule_id、无 rule_id 回退 stem、`rule` 键非 dict 时按直接 rule 处理、文件不存在退出 1 + stderr、非法 JSON 抛 `JSONDecodeError`、数组 JSON 退出 1、数字 JSON 退出 1。
   - `load_rule` CLI 侧 ×7：直接 rule 默认 `cli-rule`、source 对象解包、无 rule_id 默认 `cli-rule`、数组 JSON 退出 1、非法 JSON 抛错、两个来源都没给退出 1 + stderr、文件优先于 CLI。
   - `main()` ×9（fake `httpx.Client` + fake `OttRuleInterpreter` 替身，`main()` 内 `from ... import` 在调用时读模块属性，monkeypatch 可拦截）：happy path 五行打印 + 60 横线 + 条目逐行 + 解释器调用参数 `(rule, rule_id, 3)` + `max_bytes` 默认 1048576 + Client 构造参数；`--max-pages 7` / `--max-bytes 512` 透传；空条目打印四条原因 + 首条 URL 并退出 0；`None` 同款走空分支；无 request 时首条 URL 为 `N/A`；content 预览截断 80 字且换行压平；缺键条目用默认值；多条目按 `[1]`、`[2]` 编号；`--rule-file` 路径下 rule_id 为 stem。
   - 子进程冒烟 ×2：无参运行退出 1 + stderr、`--help` 退出 0 且含 `--rule-file` / `--max-pages`（收口 `__main__` 接线）。
2. **生产代码修 1 处（6 行）**：`load_rule` 文件侧与 CLI 侧各加顶层 dict 守卫——`json.load` / `json.loads` 后若 `data` 不是 dict，打印“规则必须是 JSON 对象”到 stderr 并 `sys.exit(1)`。守卫放在 `"rule" in data` 之前，数字/字符串等标量不再走到成员检查抛 `TypeError`。先红后修：3 则非 dict 测试先按“退出 1”写、直接跑红定位（文件数组不抛、文件数字抛 `TypeError`、CLI 数组不抛），再加守卫变绿。
3. **其余生产代码一字不动**：`main()` 的打印格式、截断、退出码、`httpx.Client` 构造、`OttRuleInterpreter` 调用均未改；只加测试锁定。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `tests/test_debug_rule.py`（新） | 26 则：加载文件侧×8、加载 CLI 侧×7、main()×9、子进程冒烟×2（含 `_FakeClient` / `_FakeHttpx` / `_FakeInterpreter` 三个替身 + `_run_main` / `_entry` / `_write_rule_file` 三个 helper） |
| `scripts/debug_rule.py` | +6 行：`load_rule` 文件侧与 CLI 侧各加顶层 dict 守卫（非 dict 规则退出 1 + stderr，不再抛 `AttributeError` / `TypeError`） |
| `docs/decisions/524-debug-rule-target-tests.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 524 行） |
| `docs/ARCHITECTURE.md` | OTT 组件表 `OttRuleInterpreter` 行后补 `scripts/debug_rule.py` 行（调试入口 + 目标测试说明） |

## 验证

- 目标测试：`tests/test_debug_rule.py` **26 passed**（先红：3 则非 dict 测试在修前失败——文件数组不抛、文件数字 `TypeError`、CLI 数组不抛；修后 26 全过）。
- 变异探针（`hidden_files/probe_adr524_debug_rule.py`，改后恢复、恢复后 26 全过）：
  - 变异 M1：`--rule-json` 的 rule_id 默认值 `"cli-rule"` 改 `"x"`→2 则失败（默认值测试 + happy path 打印测试）。
  - 变异 M2：content 预览截断 `[:80]` 改 `[:10]`→1 则失败。
  - 变异 M3：无条目 `sys.exit(0)` 改 `sys.exit(1)`→3 则失败。
  - 变异 M4：文件侧 dict 守卫去掉（复现本轮修掉的 bug）→2 则失败。
  - 变异 M5：`list_entries` 的 `max_pages` 透传改写死 3→1 则失败。
  - 变异 M6：`httpx.Client` timeout 10.0 改 5.0→1 则失败。
  - 变异 M7：条目编号 `enumerate(entries, 1)` 改 `enumerate(entries)`→3 则失败。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`.venv`）：改动文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（524 行）；编号 001–524 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr524.txt`）：**7813 passed / 0 failed**（上轮 7787/0，+26 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- `scripts/char_stats_sync.py`（1222 行，脚本入口形态）等剩余无测试脚本——后续自洽收口点候选。
- 无路由器时 API 镜像候选不启用（ADR-522 已知局限，待后续决策）。
- `_check_github_api` 的非字符串 `body` → `release_notes` 为 `""` 的分支未单独立项（ADR-522 已知局限）。
- `load_rule` 的非法 JSON 仍抛 `JSONDecodeError` traceback（与文件不存在的干净退出 1 不一致）；调试工具定位用，暂不收敛。
