# ADR-703: ApiClient 返回形状 / 晴发文远端形状收口——信封归一与有界清洗

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `src/backend/infrastructure/api_client.py`（request 返回契约）、
> `src/backend/integration/wenlai_provider.py`（信封/字段/列表清洗）。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内），Copilot 评审无新增；
> voyager SSH 连接关闭，待推积压不变，下轮先补推。

## 背景

ADR-702 已知局限留下的候选：晴发文远端形状、
ApiClient.request 返回形状。探针实测单字段毒化：

- `ApiClient.request` 标注返回 `dict | None`，但远端
  返回 JSON 数组/字符串/数字/布尔时原样返回，晴发文
  `_data` 的 `.get` 抛 AttributeError 直达上层（非
  WenlaiServiceError，错误面分类失效）。
- 信封 `code` 为字符串 `"401"` 时不认鉴权错误、只报
  通用失败；`msg` 为容器时 `str()` 成垃圾文本、10 万字
  错误消息直达 QML。
- `levelStats` 的 count 走裸 `int(count or 0)`：
  字符串/容器/NaN/inf 分别抛 ValueError/TypeError/
  OverflowError，难度面整体崩；巨数/负数原样入列。
- 分类/难度列表无界（10 万条全入列）、不去重；
  `isActive` 为 0 / `"false"` 的停用分类照样入列；
  名称 10 万字直达 QML。
- 正文 300 万字、标题/mark/锚点 10 万字、bookId 巨数、
  difficultyScore 1e308 全部原样进 DTO 与 QML；
  登录 token 100 万字、username 10 万字原样落盘。

## 决策

1. **ApiClient 返回契约单点**：非 JSON 对象一律按解码
   失败吸收（返回 None + `NetworkDecodeError`），与
   超限/坏 JSON 同口径；合法对象逐字不变。晴发文
   `_data` 另设第二道非 dict 防御（替身/直调）。
2. **信封 code 归一** `_parse_code`：int / 整值 float /
   ≤10 位数字串认值（`"401"` 认鉴权、`"200"` 认成功）；
   bool/容器/超长数字串为「有 code 不可解析」，按服务
   错误处理，不与缺 code 混同。错误消息只认 str、截
   512 字，msg 空再看 message。
3. **数值清洗单点**：`_safe_int` 统一 `clamp_count`
   钳 [0, 10^15]（id/片号/计数，0 = 未知既有口径）；
   `_safe_float` 走 `clamp_metric`；levelStats count
   同走 `clamp_count`（字符串数字仍解析）。
4. **列表有界**：分类/难度只扫前 1000 条、按 code/id
   去重（先到为准）、名称截 256 字；`isActive` 的
   False / 0 / `"false"` / `"0"` 同为停用。
5. **正文与登录有界**：正文超 100 万字拒绝（截断会
   静默改写跟打文本与发文字数）；token 超 16384 字
   拒绝（截断必致鉴权失败）；标题/mark/锚点等短字段
   截 4096 字，username/displayName 截 256 字。

## 验证

- 收口测试 28 则（`tests/test_adr703_wenlai_shape_closure.py`）：
  非对象 JSON 五形态、信封 code 六形态、消息有界、
  levelStats 毒化 count、列表有界去重停用形态、
  正文/token 拒绝与短字段截断。
- ruff / 分层 / 动态执行 / ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- 正文 100 万字、列表 1000 条为防毒化封顶而非业务
  配额；服务端若真有超限合法数据会被拒绝/截尾，
  届时按真实体量上调常量即可。
- `isActive` 其余真值形态（如 `"yes"`）仍按启用；
  data 为 null 与缺失仍同口径（分类/难度回空列表、
  正文/登录报格式错误）。
