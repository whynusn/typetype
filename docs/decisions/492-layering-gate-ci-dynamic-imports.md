# ADR-492: 分层门禁进 CI + 动态导入封口 — 让门禁在提交链路上不可绕过

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`.github/workflows/ci.yml` 新增无依赖 `layering` job + `scripts/check_layering.py` 新增动态导入规则 + 新测试 `tests/test_adr492_layering_gate_ci.py`；生产代码与 QML 一字未动
> 前置：ADR-491（分层门禁脚本落地；遗留链 478→491 已收口，分层不变量由门禁脚本锁死）。本轮封死 ADR-491 的两处已知口子：门禁只在本地手动跑（CI 要等重型多平台测试跑完才变红）、门禁只扫静态 `import`（动态导入可绕过 AST 扫描）。

## 背景

ADR-491 的门禁有两处口子，都是“写出来才被发现”的类型：

- **CI 没有门禁 job**。`ci.yml` 只有 config-python314 / lint / format-check /
  docs-index 四个 job；分层不变只由全量测试里的
  `test_adr491_layering_conformance.py` 间接锁死——而全量测试跑在
  `multi-platform-tests.yml` 的三个重型 job 里（uv sync + Qt 依赖 +
  全量 pytest，约 6 分钟）。有人顺手写出跨层直引，最快反馈也要等重型
  job 跑完；且测试 job 一旦因环境原因跳过（如依赖安装失败），分层
  回归就静默落地。
- **动态导入绕过 AST 扫描**。门禁只认 `Import` / `ImportFrom` 节点。
  `importlib.import_module("backend.integration.x")` /
  `__import__("src.backend.integration.x")` 在运行时建立同一条跨层边，
  AST 导入扫描看不见。实测全仓现状：生产代码里零动态导入（仅
  `importlib.metadata.version` 的标准库调用与沙箱 runner 的受限
  `__import__(name, ...)` 变量名形态），所以本轮是“封口”而非“修复”——
  但没有规则在，下一轮顺手写出来就是静默退化。

## 决定

1. **CI `layering` job**：`.github/workflows/ci.yml` 新增 job，与
   `docs-index` job 同款——只 checkout + setup-python 3.12 + 跑脚本，
   不装 uv 依赖、不装 Qt、不跑 pytest：
   ```yaml
   layering:
     name: 分层规则检查
     runs-on: ubuntu-latest
     steps:
       - uses: actions/checkout@v4
       - uses: actions/setup-python@v5  # python-version: '3.12'
       - run: python3 scripts/check_layering.py
   ```
   工作流级 `on:`（push / PR 到 main、develop、dev/overhaul）已覆盖全
   部 job，新 job 无需另配触发条件；脚本只用标准库，job 在几秒内给出
   分层结论，先于重型测试跑。
2. **动态导入规则**：`scripts/check_layering.py` 新增判定，与静态导入
   同一口径（同一 `_edge_violation`：叶子豁免、组合根/入口豁免、
   `ott_sdk` 零依赖、层间允许表）：
   - 覆盖 `importlib.import_module("...")`、裸 `import_module("...")`、
     内置 `__import__("...")` 三种写法，首参为字符串字面量时按字面量
     指向的模块判定；相对字面量（`"..integration.x"`）按调用方所在包
     解析，与 `ImportFrom` 同口径。
   - 首参非字面量（变量名）不拦截：沙箱 runner 的受限
     `__import__(name, ...)`（`integration/ott_script_runner.py`）
     只接受变量名、只放行白名单模块，那是用户脚本的执行入口，不是
     backend 层间直引；`importlib.metadata.version(...)` 等非导入调用
     不在规则内（函数名不是 `import_module` / `__import__`）。
   - 违规信息写明机制：`{源层} -> {目标层}（动态导入 {模块}）`，与静态
     导入的“导入”措辞区分。
3. **不改动**：全部生产代码、全部 QML、`container.py` 装配、
   `check_layering.py` 的静态导入判定逻辑（仅把边判定抽成
   `_edge_violation` 供两路共用，行为一字未变——ADR-491 的 12 则测试
   全过可证）。
4. **测试口径**：新测试 9 则——动态导入违规×3（`import_module` 字面量、
   `__import__` 字面量、相对动态导入）、放行×2（变量名参数与第三方
   动态导入、Port 与叶子动态导入）、真实树全量断言（含新规则）、CI
   契约×2（真实 ci.yml 含 layering job 且跑门禁脚本、无 `uv sync` /
   `uv run`；helper 负例：去掉 job 的文本必判无 job）、脚本 CLI×1
   （真实树 exit 0、含动态导入违规的合成树 exit 1 且报“动态导入”）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `.github/workflows/ci.yml` | 新增 `layering` job（checkout + setup-python 3.12 + `python3 scripts/check_layering.py`） |
| `scripts/check_layering.py` | 边判定抽成 `_edge_violation`（静态/动态共用）；新增 `_dynamic_import_literal` / `_resolve_dynamic_literal`；`check_file` 增加 `ast.Call` 动态导入分支；模块 docstring 补动态导入规则与 CI job 说明 |
| `tests/test_adr492_layering_gate_ci.py`（新） | 9 则：动态导入违规×3、放行×2、真实树全量断言、CI 契约×2、CLI×1 |
| `tests/test_adr481_ci_trigger_branches.py` | job 集合断言同步新增 `layering`（ADR-481 的“job 集合不应增减”契约是有意变更：加 job 必须同步改本断言），并补 layering job 跑门禁脚本的断言 |
| `docs/decisions/492-layering-gate-ci-dynamic-imports.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 492 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：补 CI job 指针与动态导入规则口径 |
| `AGENTS.md` §7 | CI 表 `ci.yml` 行：补 `layering` job（见 ADR-492） |

## 验证

- 目标测试：`tests/test_adr492_layering_gate_ci.py` +
  `tests/test_adr491_layering_conformance.py` +
  `tests/test_adr481_ci_trigger_branches.py` **31 passed**
  （其中本轮新增 9 则；ADR-481 的 job 集合断言同步更新）。
- 首轮全量 6716 passed / 1 failed：唯一失败是 ADR-481 的
  `test_ci_jobs_intact_and_docs_index_runs_check`——job 集合断言按
  设计拦截了新增的 `layering` job（契约生效，非回归）；按“加 job
  必须同步改断言”的规则更新断言并补 layering 跑脚本断言后，重跑
  全量全绿（见“基线比对”）。
- 静态契约在改前 HEAD 上必红：`git stash push` 仅还原
  `scripts/check_layering.py` / `.github/workflows/ci.yml` 后，
  新测试 6 则失败（动态导入违规×3、CI 契约×2、CLI 动态脏树×1），
  3 则放行测试照常通过；`git stash pop` 恢复改动后 9 则全过。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0
  （“分层规则通过（ADR-491）”）；含动态导入违规的合成树 exit 1
  （测试覆盖）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（492 行，0 行差异；编号 001–492 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，
  `uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr492.txt`）：**6717 passed / 0 failed**（仓内 `.venv` pytest 9.0.3，416.51s；上轮 6708/0，+9 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。

## 已知局限

- 动态导入规则只认字符串字面量：`import_module(f"backend.{name}")`、
  变量拼接的模块名无法静态解析，不拦截——这是 AST 门禁的固有限制；
  全仓现状是零动态导入，此规则封的是“顺手写字面量”这一最常见的
  绕过形态。
- CI `layering` job 只跑门禁脚本，不跑测试：`test_adr491` /
  `test_adr492` 的真实树全量断言仍由多平台测试 job 覆盖；两者是
  互补的两层（脚本快、测试全），不是重复。
- 门禁仍只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与
  `tools/` 不在门禁内（测试为验证目的直引任何层是合理的；
  `tools/ui_probe` 是独立验收层）；QML 侧的层间引用不在 AST 门禁
  覆盖内，仍靠 `ui_probe` 静态规则。
- 遗留链收口：478→…→491→492；至此分层不变量既由门禁脚本锁死，也
  由 CI 在提交链路上先于重型测试检查，静态导入与字面量动态导入
  两路均不可绕过。
