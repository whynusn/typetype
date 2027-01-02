# ADR-472: 已知局限收口——ruff 全仓清零 + 测试 httpx.Client 代理 + 趋势图分组行纵向成本决议（收口 ADR-458/460/469 遗留）

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：`src/backend/integration/ott_federation_provider.py`（`declared_*` 薄转发导入上移顶层）；`src/backend/integration/ott_rule_interpreter.py`（`ott_dsl` / `regex_worker` 导入上移顶层）；`docs/examples/ott-sdk-mini-client/main.py`（hub_client 导入加 `# noqa: E402`）；`src/backend/application/gateways/score_gateway.py` 与 `tests/test_ott_sdk_pinning.py`（ruff format 归一）；`tests/test_builtin_default_source.py` 与 `tests/test_ott_rule_interpreter.py`（5 处裸 `httpx.Client()` 加 `trust_env=False`）；`src/qml/profile/ProfileTrendChart.qml`（不动，只实测几何后决议保留分组行）；`tests/test_adr472_closeout.py`（新静态契约测试 6 则）

## 背景

三处遗留各来自不同轮次，本轮一并收口（ADR-458 剩余遗留收口同款做法：

同一轮收不同区域的小遗留，合一个 ADR）：

1. ADR-458 注：全仓 `ruff check .` 4 处 E402 + `ruff format --check` 漂移，
   均在未动文件上（`docs/examples/ott-sdk-mini-client/main.py`、
   `ott_federation_provider.py`、`ott_rule_interpreter.py`、
   `score_gateway.py`、`runtime_config.py`、`test_ott_sdk_pinning.py`）。
   其后 ADR-464 顺带修了 `runtime_config.py` 一处折行漂移，剩下
   4 处 E402 + 2 文件 format 漂移。
2. ADR-460 遗留：“测试文件里 5 处裸 `httpx.Client()`（不随产品启动，
   全量仍走 clean-env 口径，不动）”。ADR-460 的根因是 httpx 0.28.1
   在 `Client` 构造期解析环境代理，`no_proxy` 含 `[::1]` 等方括号
   IPv6 条目即抛 `InvalidURL`；生产侧 6 处自建 Client 已全部传
   `trust_env=False`，测试侧 5 处仍裸着——同一畸形代理环境进测试
   进程一样会杀死构造。
3. ADR-469 遗留：“分组行多占约 40px 纵向高度；后续若嫌窄另开 ADR”。
   ADR-469 把分组切换移出标题行、单独成行（方案 A），代价写明是
   “卡片多一行高（约 32px + 8px 间距）”。

两个前置事实：

- 三处 E402 的中段导入都不是误放：`main.py` 的导入必须在
  `sys.path.insert(0, REPO_ROOT)` 之后（否则 `src.backend...` 找不到）；
  两个 integration 模块的中段导入是 Phase 3b 抽取后留下的薄转发
  （`ott_federation_provider.py:470` 的 `declared_*`、`ott_rule_interpreter.py:64-65`
  的 `ott_dsl` / `regex_worker`），注释写明了来历。修法须按“能不能上移”
  分开处理，不能一律挪位置。
- 趋势图分组行的 40px 是“标题行已满、五组必须全可见”两个约束共同
  逼出来的：ADR-468 量过分组切换占标题行约 294px、指标条视口被压到
  约 276px；ADR-469 否决了下拉方案（五组藏进下拉、多一次点击、
  布局不再自己说明分组，违背 R1）。本轮先实测再决议，不凭感觉改。

## 决定

### 1. E402：两处上移顶层，一处加 noqa，不静默吞规则

- `ott_federation_provider.py`：`from ..ott_sdk.federation import
  (declared_refresh_policy, declared_script_api_level,
  declared_script_network, declared_script_secrets)` 从文件尾部薄转发
  区移到顶层导入块（与 `..config` / `..utils.logger` 的父包导入并列）；
  尾部只留注释（注明“导入见文件顶部”）+ 四行赋值。循环检查：
  `ott_sdk/federation.py` 不导入 integration（纯计算段，原样迁移），
  无环；`ruff check` 与相关套件复核通过。
- `ott_rule_interpreter.py`：`from .ott_dsl import ...` 与
  `from .regex_worker import (...)` 从 `_json_depth_exceeds` 兼容别名
  赋值之后移到顶层导入块（`..utils.logger` 之后、兼容别名注释之前）；
  赋值行本身不动。循环检查：`ott_dsl.py` 只引 stdlib 与
  `..ott_sdk.dsl_collection`，`regex_worker.py` 只引 stdlib，无环。
- `docs/examples/ott-sdk-mini-client/main.py`：hub_client 导入行加
  `# noqa: E402`（附理由：sys.path 须先插 REPO_ROOT，无法上移）。
  这是唯一正确的修法——上移会破坏示例脚本的启动顺序。仓内已有
  `noqa: E402` 惯例（`tests/ui_probe/` 的延迟导入同款）。
- 不把 E402 规则整体关掉：规则仍在，4 处各有交代；以后再出现中段
  导入，`ruff check` 会继续报出来。

### 2. format 漂移：只归一两文件，不碰其他

- `ruff format` 两文件：`score_gateway.py`（一处列表推导折行并回单行）、
  `tests/test_ott_sdk_pinning.py`（一处 `assert (...) is None` 并回单行）。
  diff 共 11 行（+/-），纯格式，无语义改动；相关测试复核通过。
- 修后全仓 `ruff check .` 与 `ruff format --check .` 全部通过
  （729 文件已格式化，0 处待改）——ADR-458 注明的 hygiene 缺口至此清零。

### 3. 测试 5 处裸 `httpx.Client()` 加 `trust_env=False`

- `tests/test_builtin_default_source.py` ×3（`RepoManifestCache`
  的 `http_client=httpx.Client(timeout=10.0, ...)`）与
  `tests/test_ott_rule_interpreter.py` ×2（`OttRuleInterpreter(httpx.Client())`）。
- 口径与生产侧一致（ADR-460：`UpdateChecker` / 共享 client / 探针
  client 三处已传 `trust_env=False`）；复核全仓：生产侧三处多行构造
  均已带该参数，测试侧改后全仓不再有裸 `httpx.Client()`。
- 只改构造参数，不改测试意图：`timeout=10.0` 与解释器行为一字不动；
  `trust_env=False` 只关环境代理读取，不影响 file:// 与本地 fixture。

### 4. 趋势图分组行 40px：实测后决议保留，不改布局

探针实测（`hidden_files/screenshots/adr472/capture_adr472.py`，真机离屏，
不播种历史——指标条与卡片几何为静态 UI）：

| 读数 | 1280×1200 | 1024×900 |
|:---|---:|---:|
| 卡片 Frame 高 | 292 | 292 |
| 标题行高 | 32 | 32 |
| 分组行高（Segmented 高） | 32（32） | 32（32） |
| ColumnLayout 间距 | 8 | 8 |
| 指标条 Flickable 宽 | 575 | 444 |
| QML 消息 | 0 | 0 |

算式对得上：16×2 padding + 标题行 32 + 间距 8 + 分组行 32 +
间距 8 + 图表 180 = 292；分组行成本确为 32 + 8 = 40px。
1024px 截图目视复核：标题行（标题 + 指标条 + 范围切换四项全可见）、
分组行（五组全可见，「总量」带下划线选中态）、图表顶沿与 y 轴刻度
「10」完整，无裁剪、无重叠（Frame `clip: true` 下若塌高会裁掉图表，
本轮无此现象；QML 消息 0 条）。

决议：**保留分组行，40px 为已接受代价，ADR-469 遗留项关闭**。否决的两个
替代方案与理由：

- 缩图表 180 → 140 抵 40px：图表是内容本身，缩 22% 是拿内容换
  chrome，纵向分辨率直接受损，违背 R3（UX 不升反降）；且卡片总高
  回到分组前没有用户价值——用户从没嫌卡片高，嫌的是指标条窄，
  而 ADR-469 已把视口从 276 放宽到 575/444。
- 把范围切换下移与分组同行：标题行已满是事实，但范围切换与标题同行
  是 ADR-469 刚定下的布局，一轮之后无新证据就翻，属 churn；且该
  改法不回收纵向空间（行数不变），只换横向视口，收益不成立。

锁死：`tests/test_adr472_closeout.py` 断言图表 `Layout.preferredHeight: 180`
与 ColumnLayout `spacing: __sm`——改任一数值即改卡片总高，须另开 ADR
重新决议，不得静默漂移。分组行结构本身仍由 `test_adr469` 锁死。

### 5. 不做的事（已决议，写死）

- `_resolve_cache` 不引入 TTL：ADR-471 已决议“与今天一致，不引入
  TTL”（by-id 符号链接本身稳定，解析失败不写缓存）。本轮不推翻；
  ADR-471 遗留的该项记为已决议不做，不再列入后续遗留。
- 失败错误行不给「重试」按钮：ADR-471 已决议（重试即再点「刷新」），
  本轮不动。

## 验证

- 目标测试：新 `tests/test_adr472_closeout.py` 6 则全过（E402 落点 3 则
  + httpx 代理 2 则 + 趋势图已接受几何 1 则）；相关套件
  （builtin / rule interpreter / pinning / federation / bridge federation /
  趋势图 QML 与 ADR-467/468/469）191 passed；改前红 1 则
  （新测试初版误断 federation 导入只出现一次——该模块顶层本就有第二处
  `from ..ott_sdk.federation import`（CLIENT_FEATURES 等），已改断言为
  “全部导入都在首个 class 之前 + declared_* 组在顶层”）。
- ruff：改动的 8 个 Python 文件 `ruff check` 全过；`ruff format --check`
  全过；全仓 `ruff check .` 与 `ruff format --check .` 全部通过
  （此前 4 处 E402 + 2 文件漂移，全部清零）。
- ui_probe 全套：23 passed（`tests/ui_probe/`）。
- docs 校验：`scripts/verify-framework.sh` 13 通过 / 14 警告 / 0 错误
  （与基线数一致）。
- 全量测试：6553 passed / 1 failed（clean env，344.96s；上轮 6548/0；
  总数 6554 = 上轮 6548 + 本轮新增 6 则，6 则新测试全部通过）。
  唯一失败是既有间歇抖动 `test_every_scenario_passes`
 （`app-load-text-chain`「打词必备单字」未找到节点，ADR-458/469
  全量同款失败过）；单跑 `tests/ui_probe/test_scenario.py` 6 passed。
  `compare_full_run.py` 比对空基线报 1 个新增节点，即该抖动节点——
  与本轮改动无关（本轮无 QML 改动；Python 改动只涉及导入位置、
  格式与测试 client 构造参数，不碰载文链路）。按 ADR-469 同款判定：
  既有环境性抖动，不带红提交。
- 截图：`hidden_files/screenshots/adr472/` 现状取证 3 张（1024px 全窗 +
  1280px 全窗 + 1024px 标题行/分组行/图表顶沿裁剪），无 before/after——
  本轮不改 QML，截图只证明“保留”决议的现状渲染正确。

## 已知局限与遗留

- 本阶段无界面变化（QML 一字未动；截图为现状取证，非改动对照）。
- 方向提问 09:00 已发，用户截至本轮未回复，未重问。
- 新认领仍走 hub 仓 PR，客户端不接受认领写入；带签名注册表正式发布
  仍需维护者私钥；52dazi 仍为 backlog（需用户 4 个决定）。
- ADR-458/460/469 的遗留至此全部收口（`_resolve_cache` TTL 与错误行
  重试按钮两项为已决议不做，不再列入遗留）。
