# ADR-661: JSON 深度收口——外部 JSON 解析单点

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：`utils/safe_json.py`
> （新单点）、config / integration stores / fetchers / bridge /
> char_stats 导入 / scripts 全量迁移、`ott_sdk` 零依赖内联同
> 口径（`ott_sdk/json_guard.py`：registry / hub_client /
> script_output / dsl_encode / pipeline，rule 重导出）、两个
> standalone worker 的 except 补 `RecursionError`
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台红为已知
> （ADR-648 已修、ADR-640–660 未推）；Copilot 评审因配额未能
> 评审，无可处理意见；voyager SSH Connection closed，待推
> 积压不变（typetype 75e2d28..14e8932 + 本轮、hub
> c525c27..f2fb7b6）。

## 背景

Python 的 `json` C 扫描器对深嵌套（实测约 2 万层）抛
`RecursionError` 而非 `JSONDecodeError`。此前只有 OTT 规则
响应解析（pipeline）有深度预扫，其余 40 余处解析点——配置、
历史/总量/进度/源状态等 store、远端注册表与 manifest、
HTTP `response.json()`、字符统计导入、LLM 流式响应、子进程
stdout、scripts——既有 `except (JSONDecodeError, OSError)` /
`except ValueError` 全部捕不住：探针实证配置含
`{"a":`×20000 时 `RuntimeConfig.load_from_file` 启动即崩、
历史 store `load()` 同崩；一份深嵌套远端注册表即可打崩
发现页。深度 1000–5000 层时解析虽成功，下游
`copy.deepcopy`（manifest 缓存）与递归校验同样爆栈。
`RuntimeConfig.reload()` 更裸：普通损坏 JSON 也直抛调用方。

## 决定

1. **单点**（`utils/safe_json.py`，叶子模块任何层可导入）：
   `bounded_json_loads` / `bounded_json_load` 预扫括号深度
   （字符串内括号不计、转义引号不结束字符串；括号总数不
   超限走 C 计数快路，大文件不逐字扫），超过
   `MAX_JSON_DEPTH = 256`（与 ott_sdk 规则响应既有上限同值）
   抛 `json.JSONDecodeError`——既有损坏文件/解析失败处理
   原样生效，不新增异常类型；解析期残余 `RecursionError`
   同样转换；`bytes` 按 `json.detect_encoding` 解码与
   `json.loads(bytes)` 同口径，非法类型仍抛 `TypeError`，
   parse 钩子透传。
2. **迁移**：src + scripts 全部裸 `json.load/loads` 与五处
   httpx `response.json()`（改 `bounded_json_loads(
   response.content)`，测试 mock 同步给真实 `content` 字节）
   改走单点；`RuntimeConfig.reload()`
   损坏（含深嵌套）时保留现值并记日志，不再裸抛。
3. **ott_sdk 零依赖内联同口径**（`ott_sdk/json_guard.py`）：
   registry / hub_client / script_output / dsl_encode /
   pipeline 改走 `bounded_json_loads`（pipeline 删手工预扫）；
   rule 的 `MAX_JSON_DEPTH` / `json_depth_exceeds` 改为从
   json_guard 重导出，旧导入路径不变。两个 standalone
   worker（regex_worker / ott_script_runner，不 import 包内
   模块）的 except 补 `RecursionError` 吸收。
4. **AST 盘点锁死**：src + scripts 裸 `json.load/loads` /
   `*.json()` 只允许两个单点实现与两个 worker，worker 须含
   `RecursionError` 捕获，新代码回潮即红。

## 已知局限

- QML 侧 `JSON.parse` 输入均为内部生成的 JSON（深度由构造
  有界），不在本轮口径内。
- 深度上限只防嵌套炸弹；超大平坦 JSON 的体积上限仍由各
  抓取面的字节上限与文件本身负责。
- 未闭合字符串内的括号会被预扫计数（畸形 JSON 本就会被
  解析拒绝，异常类型不变）。

## 影响

- 配置/历史/状态文件或远端响应含深嵌套 JSON 时按既有
  损坏/解析失败路径回默认/回空/拒绝，不再崩启动、不再
  打崩发现页；正常深度（≤256）行为零变化。
- 17 则收口测试（`tests/test_adr661_json_depth.py`）锁死
  单点口径、sdk 同口径、各迁移面与 AST 盘点。
- 无界面变化，不附截图。
