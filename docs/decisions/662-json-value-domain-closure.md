# ADR-662: JSON 值域收口——超大整数与孤立代理

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：`utils/safe_json.py`
> 与 `ott_sdk/json_guard.py` 同口径扩展（ADR-661 单点续）、
> `utils/text_normalize.py` 孤立代理替换
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台红为已知
> （ADR-648 已修、ADR-640–661 未推）；voyager SSH Connection
> closed，待推积压不变（typetype 75e2d28..6e4d09d + 本轮、
> hub c525c27..f2fb7b6）。texts/hub PR 未查（PAT 无权限）。

## 背景

ADR-661 收了嵌套深度，外部 JSON 的值域还有两类毒值，探针
实证：

1. **超大整数**：超过 Python 整数位数上限（4300 位）的整数
   使 `int()` 抛裸 `ValueError` 而非 `JSONDecodeError`。
   配置含 `{"typing_history_max_records": 111…}`（10000 位）
   时 `RuntimeConfig.load_from_file` 启动即崩——既有
   `except (JSONDecodeError, OSError)` 捕不住。远端注册表 /
   manifest / 脚本 stdout 同形态。
2. **孤立代理**：JSON `"\ud800"` 转义与 CESU-8 字节解出的
   孤立代理（U+D800–U+DFFF）不是合法 Unicode 标量，UTF-8
   编码必抛 `UnicodeEncodeError`。配置含之时迁移写回与持久化
   全部失败、配置永不落盘；远端条目标题/正文含之时下游
   哈希（entry_id / content_hash）、落盘、导出逐个崩；载文
   含之时无法用输入法打出，完成判定不可达（ADR-657 同类）。
   另：bytes 输入非法编码（远端回 GBK 错误页等）抛
   `UnicodeDecodeError`，只捕 `JSONDecodeError` 的调用方
   同样捕不住。

## 决定

1. **单点扩展**（`bounded_json_loads`，两处同口径）：
   - 默认 `parse_int` 把超位数上限的裸 `ValueError` 转
     `JSONDecodeError`——既有损坏文件 / 解析失败处理原样
     生效；4300 位以内行为零变化。调用方自带 `parse_int`
     时不干预，其语义自负。
   - 字符串（键与值、嵌套容器、顶层）里的孤立代理一律换
     U+FFFD。原文先经提示正则预扫（`\uD800`–`\uDFFF`
     转义或已含代理码点），无提示零遍历，正常 JSON 零额外
     成本；成对转义解析时已合并为星平面字符、字面
     `\ud800` 文本都不动；无变化时结果对象原样返回。
     替换后键碰撞时后者胜（与 JSON 重复键口径一致）。
   - bytes 按 `json.detect_encoding` + `surrogatepass`
     解码（CESU-8 解出孤立代理后同上替换，与
     `json.loads(bytes)` 能解 CESU 的既有口径一致，只是
     结果不再带毒）；非法字节转 `JSONDecodeError`。
2. **打字文本同口径**（`text_normalize`）：新增
   `replace_lone_surrogates`，`normalize_text` 先换孤立
   代理再 NFC，覆盖非 JSON 入口（剪贴板 / QML / 文件载文）。
3. **standalone worker 不改**：regex_worker /
   ott_script_runner 的 except 已含 `ValueError`，超大
   整数本就被吸收（测试锁死）；其输入为内部构造，孤立
   代理已在上游单点替换。

## 已知局限

- 非 JSON、非载文入口的字符串（文件名 surrogateescape、
  QML 字段直写配置）仍可带孤立代理进入下游 encode 点；
  本轮只收 JSON 解析单点与载文规范化单点两条主干。
- 4300 位以内的超大整数仍原样进入下游，由 ADR-660 的
  有限性单点（`finite_int` / clamp / `is_finite_number`）
  在消费面收口，不在解析面另设更严上限。

## 影响

- 配置 / 历史 / 状态文件或远端响应含超大整数、孤立代理、
  非法字节时按既有损坏 / 解析失败路径回默认 / 回空 / 拒绝，
  或以 U+FFFD 保留文档可用性，不再崩启动、不再毒化落盘；
  正常 JSON 行为零变化。
- 15 则收口测试（`tests/test_adr662_json_value_domain.py`）
  锁死单点口径、sdk 同口径、载文规范化与各迁移面。
- 无界面变化，不附截图。
