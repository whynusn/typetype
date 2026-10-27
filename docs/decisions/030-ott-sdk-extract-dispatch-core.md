# ADR-030: OTT SDK 抽取第九批——extract_spec 分派判定纯核心（Phase 3b-part9）

<!-- 状态: accepted | 决策日期: 2026-10-27 | 最后验证: 2026-10-27 -->

## 背景

ADR-029 抽出 DNS 结果校验与 pin 纯核心后，解释器
`integration/ott_rule_interpreter.py` 里剩下的纯部分还有一处：
`extract_field` 的分支判定（按 spec 字符串形态决定走 JSON
path / 正则 / CSS 哪条路）与 `_first_group_value` 的首值选取
（优先键顺序 + 第一个非空值回退）。两者全程不碰网络、
子进程与 bs4，是纯字符串判定；真正的正则执行（regex_worker
子进程）与 CSS 执行（bs4）仍非纯函数，不动。

## 决策

- 新增 `src/backend/ott_sdk/extract.py`（边界不变：仅标准库，
  无 Qt、无网络、无日志、无 httpx、无 bs4、无子进程）：
  - `classify_extract_spec(spec) -> str`：分派种类
    `json` / `regex` / `css` / `stringify`，顺序与原实现逐条
    一致——空 spec → stringify；strip 后 `$.` / `$[` 开头 →
    json；恰为 `$` → stringify；`/.../` → regex；含 `?P<` →
    regex；其余 → css。
  - `regex_pattern(spec) -> str`：正则分支的 pattern；
    `/.../` 形式去两端斜杠，其余（含 `?P<` 命名组）即 spec
    本身（strip 后）。
  - `first_group_value(result) -> str`：优先
    content / title / text / name， 否则第一个非空值，
    空或全空返回 `""`。
- 调用方收敛为薄壳，语义零改动：解释器的 `extract_field`
  改为“classify 分流 → JSON 分支调 `extract_json_path`、
  正则分支调 `_extract_regex(regex_pattern(spec))` 再取
  `first_group_value`、CSS 分支调 `_extract_css_selector`、
  stringify 分支调 `stringify_value`”；`_first_group_value`
  保留为 `first_group_value` 的兼容别名。
- 新增测试补进 `tests/test_ott_sdk_extract.py`（7 条纯函数
  测试，不引解释器、不做子进程/bs4/网络）：空 spec 与 `$`
  的 stringify、JSON 各分支、`$x` 落 CSS、正则两分支、
  单字符 `/` 属正则、仅空白落 CSS（见下）、去斜杠与命名组
  pattern、首值优先顺序与回退；
  `tests/test_ott_rule_interpreter.py` 等原集成测试零改动。

## 有意保留的边界口径（仅不可达/边缘输入，勿“修正”）

- 仅空白的 spec（如 `"   "`）不是 falsy，strip 后为空串，
  落入 CSS 分支；调用方 CSS 提取对空选择器返回 `""`，
  故结果是 `""` 而非 stringify——不要把空白“修正”为
  stringify，那会改语义。
- 单字符 `"/"` 同时满足开头与结尾，属正则分支，
  pattern 为空串，调用方正则提取对空 pattern 返回空结果。
- `$x` 既非 `$.` / `$[` 亦非 `$`，落入 CSS 分支。

## 不做

- 正则提取（regex_worker 子进程）与 CSS 提取（bs4）未动：
  非纯函数，见 ADR-029。
- `_url_dns_failed` 未动：其判定含调用点上下文（区分“配置
  非法 []”与“域名暂时解析失败 None”），见 ADR-028/029。
- 抓取循环、DSL 求值、entry 拼装未动：属执行层。

## 验证

- 目标测试：`test_ott_sdk_extract.py` 7 passed；
  SDK 相关目标测试（extract / rule / pipeline / execution /
  snapshot / trust / manifest / url / 解释器）共 204 条，
  202 passed，失败 2 条与 `hidden_files/fail_run_part8.txt`
  基线一致（既有环境性失败：`TestJsonDepthGuard` 两条）。
- 新增/改动文件 ruff check/format 干净；解释器文件的 3 条
  ruff 告警为 HEAD 已有旧代码（bs4 裸 `except Exception`、
  导入块排序、`timezone.utc`，对 HEAD 原文件复核同样 3 条）。
- 全量测试见提交信息（须与基线逐项比对，新增失败为零）。
