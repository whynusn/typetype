# ADR-025: OTT SDK 抽取第四批——执行管线纯核心（Phase 3b-part4）

<!-- 状态: accepted | 决策日期: 2026-10-27 | 最后验证: 2026-10-27 -->

## 背景

ADR-024 抽出 L1 规则纯核心后，3b 剩余批次是统一执行管线
（校验 → 确认 → 受限执行）与快照/目录读取模型。整条管线
一次串成单一对象风险大：`OttRuleInterpreter.list_entries`
混了形态校验、DNS 校验、分页规划、抓取循环、响应解析与
entry 拼装，且循环内逐页 URL 仍须重校验（DNS），循环本身
无法纯化。本批只抽其中可纯化的四段，作为统一管线的输入
构件；“校验 → 确认（TOFU）→ 受限执行”串成单一序列对象
是下一批的事。

## 决策

- 新增 `src/backend/ott_sdk/pipeline.py`，边界与 rule 相同：
  仅标准库，无 Qt、无应用配置、无网络（含 DNS）、无日志、
  无 httpx、无 bs4、无子进程、无 DSL 求值。原实现逐字迁移、
  语义零改动：
  - 规则形态校验：`check_rule_shape`（返回原因码，调用方
    任一原因均返回 `[]`）：rule 非 dict、request/extract 非
    dict、`steps` 与 `transform`/`replace` 并存、
    `rights.min_api_level` 非 int 或高于客户端 API level；
    校验顺序即原实现顺序，`rights` 非 dict 时跳过该项检查；
  - 请求归一化：`normalize_request_method`（缺省 GET，归一
    后非 GET/POST → GET；非字符串 method 与原实现一样抛
    AttributeError，不在此吞掉）、`normalize_request_headers`
    （缺失或非 dict → `{}`）、`normalize_request_body`
    （str/bytes 直传、dict/list → JSON、int/float/bool →
    字符串化、其余 → None）；
  - 分页规划：`plan_pagination` 返回冻结 `PaginationPlan`
    （param/start/step/effective_max_pages），任一分页整数
    非法 → None（调用方拒绝整条规则）；有效页数 =
    `min(调用方 max_pages, 规则 max_pages, 20)`；
    `step <= 0` 归一为 1；非 dict pagination 一律取缺省；
  - 响应解析：`parse_response_items`（深度超限 → `[]`、数组
    直返、entries/items/data/results/list 键取首个列表、单条
    对象包装、非 JSON → `[]`）；
  - entry 纯构件：`entry_title`（空标题回退 content 前 60
    字）、`entry_identity`（entry_id = sha256(content) 前 16
    hex 不掺 page，revision_id = sha256(f"{url}:{page}") 前
    12 hex 掺 page）、`resolve_entry_authority`（空回退
    `rule:{rule_id}`）、`entry_source_label`、`entry_tags`
    （非列表 → `[]`）。
- 调用方收敛为薄壳，语义零改动（以原集成测试为凭）：
  `integration/ott_rule_interpreter.py` 的形态校验、方法/
  请求头归一化、分页规划、请求体归一化、响应解析与 entry
  拼装改用 pipeline 公共名；仅保留两个兼容点：
  `_json_depth_exceeds` 别名（旧测试导入）与
  `_normalize_body = staticmethod(normalize_request_body)`
  （旧调用方名）；`MAX_JSON_DEPTH` 继续从本模块重导出
  （旧测试导入）。
- 新增 `tests/test_ott_sdk_pipeline.py`（27 条纯函数测试，
  覆盖全部不变式与两处薄壳同一性断言）；
  `tests/test_ott_rule_interpreter.py` 等原集成测试零改动，
  目标测试 180 条中 178 passed，失败 2 条与
  `hidden_files/fail_after.txt` 基线逐项相同（既有环境性失败，
  原代码同样失败，已实地复核）。

## 不做

- `validate_url` / `_resolve_host` / `_url_dns_failed` /
  `_pin_url` 未动：DNS 与请求时重解析，属网络层。
- `_build_request_body` 的 DSL 求值分支未动：`run_steps`
  属执行层；本机只提供它调用的请求体归一化。
- `_fetch` 未动：httpx 抓取与流式截断，属执行层。
- `list_entries` 抓取循环未动：分页 URL 模板替换后仍须逐页
  `validate_url`（DNS），循环留在解释器；本机只提供循环
  消费的 `PaginationPlan`。
- `_build_entry` 的时间戳与 `normalize_summary` 拼装未动：
  时间与 integration 归一化，属宿主集成；本机只提供它
  调用的纯构件。
- “校验 → 确认（TOFU）→ 受限执行”串成单一管线对象未做：
  是 3b 下一批；本机函数即那一步的输入构件。
- 快照/目录读取模型未动：在更后批次。
- 本轮 ruff 告警中 4 条为 HEAD 已有旧代码（bs4 裸
  `except Exception`、Content-Type 嵌套 if、
  `timezone.utc`、导入别名后的导入块），与本批改动无关，
  未顺手改动。
