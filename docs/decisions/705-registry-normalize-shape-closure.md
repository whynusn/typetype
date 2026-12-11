# ADR-705: 注册表索引与条目归一远端形状收口——unhashable 崩点与有界清洗

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `src/backend/ott_sdk/registry.py`（parse_registry_index 归一单点）+
> `src/backend/ott_sdk/normalize.py`（safe_int / normalize_summary /
> normalize_source）。承接 ADR-704 已知局限两项。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内），Copilot 评审无新增；
> voyager SSH 连接关闭，待推积压不变，下轮先补推。

## 背景

探针实测（远端 JSON 毒化形态）：

- hub `status: ["active"]` 对 frozenset 做 `in` 判定抛
  TypeError（unhashable），穿透 `fetch_registry_index` 只捕
  RegistryError 的兜底，发现页拉取整体崩；`RegistryIndex`
  直构的 signature_status 容器同病，`list_hubs` 对未知
  status 查 rank 抛 KeyError。
- `repo_id` / `registry_id` 容器被 `str()` 垃圾化成
  `"['hub-1']"` 照常入列（身份进分组键/认领匹配），
  十万字身份/URL 无界；hub/top `name`、`description`、
  `maintainer.name`、`updated_at` 容器同款垃圾化直达 QML。
- `trust.required: "false"` / `"0"` 经 `bool()` 为 True
  反转（且缺签名检查只认 `is True`，口径自相矛盾）；
  `signature_status` 把容器 pubkey/sig `str()` 后验签。
- claims `source_id` 无长度界（严格解析口径下漏项）。
- normalize 摘要/源同族：entry_id/title/preview/source_key/
  license/source 等容器垃圾化、身份十万字无界；
  `char_count: 10**400` / 负数 / segment 巨数透传 QML；
  `content_mode` 任意容器/字符串透传；authority 容器
  垃圾化冒充来源；`safe_int` 巨数不钳、5000 位数字串
  回 default 让字数归零。

## 决策

1. **枚举判定先认 str**：status / signature_status 非 str
   即 RegistryError（fetch 回 None 不崩）；`list_hubs`
   未知 status 排最后不 KeyError。
2. **身份长度门** `_identity`（两模块同口径，≤4096）：
   注册表 repo_id / registry_id 非法整份拒绝（严格口径
   不变），claims source_id 超界拒绝，manifest_url /
   mirrors ≤4096；摘要 entry_id / source_key /
   current_revision_id / authority 与源 source_key
   超界回空不截断（防碰撞，ADR-670 口径），authority
   非法回调用方 authority。
3. **展示文本只认 str** `_text`：容器回缺省（hub name
   回 repo_id、注册表 name 回 registry_id、源 label
   回 source_key），license/source/rights_summary/
   fetched_at/updated_at 补界截断。
4. **trust.required 明确形态** `_bool_flag`：只认
   bool、0/1、"true"/"1"（"false"/"0"/容器为 False），
   为真且缺 pubkey/sig 整份拒绝；signature_status
   容器 key 记 signed-invalid。
5. **计数钳制**：safe_int 结果钳 ±10^15、超长数字串
   贴界不进 int()；摘要/源计数钳 [0, 10^15]；
   content_mode 只认 inline/segmented 其余回 inline。
   合法注册表/摘要/源逐字不变，输入不被改动。

## 验证

- 收口测试 43 则
  （`tests/test_adr705_registry_normalize_shape_closure.py`）：
  status 五形态拒绝且 fetch 不崩、身份拒绝、展示回退、
  URL 界、trust.required 双向形态、claims 界、
  signature_status 容器、list_hubs 未知状态、safe_int
  八形态、摘要/源容器与计数界、合法输入不变。
- ruff / 分层 / 动态执行 / ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- 各封顶为防毒化口径而非业务配额；服务端若真有超限
  合法数据会被拒绝/丢弃，届时上调常量即可。
- 背书 endorser_repo_id 容器/超长仍按既有哲学只计
  无效不拒整份（problems 文案内嵌 repr 未有界，内部
  计数面不直达 QML）；条目详情（detail）归一为后续候选。
