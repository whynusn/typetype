# ADR-730: scripts 门禁层假成功收口——没验收到不许绿灯

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：`scripts/` 全部
> 门禁/工具脚本（`check_layering.py`、`check_dynamic_exec.py`、
> `layering_runtime_guard.py`、`packaging_inventory.py`、
> `regen_adr_index.py`、`gen_version_manifest.py`、
> `debug_rule.py`、`verify-framework.sh`）。起因：PR #55 CI
> 三平台测试仍红（远端 head `8d1a345` 未变，本地 ADR-726–729
> 修复待 voyager 推送后远端重跑，voyager 本轮仍不在线）；
> Copilot 评审仍为 2026-12-08 一条 COMMENTED，无新意见。
> 本轮把假成功审计从 ui_probe 判定层（ADR-729）延续到
> scripts 门禁层：门禁假绿等于 CI 在说谎。

## 背景

探针实测（改前）假绿成组存在：

- 分层/动态执行/运行时三门禁对空根、不存在根、文件当根
  全部 exit 0 报「通过」；语法错误/读不了的 `.py` 静默跳过，
  含违规的文件只要写坏语法就躲过门禁。
- `packaging_inventory` 零打包任务报「三任务数据包含项一致」
  exit 0；单任务、空包含、缺 `--noinclude-qt-translations`
  （文档写明必须带）都不查；任务名带数字（`build-plan9`）
  不被正则认，未知任务静默漏检；重名任务后者覆盖前者；
  包含项源/目标路径逃逸（`../`）不查；根不存在裸抛
  FileNotFoundError。
- `regen_adr_index` 无参数、拼错 `--chek` 都 exit 0 什么都
  不做（CI 门禁拼错即假绿）；`--check --apply` 同给只跑
  check；`--repo` 缺值、零 ADR、索引表缺失裸崩
  IndexError/StopIteration；文件名编号与 H1 不一致
  （`999-foo.md` 写 ADR-001）、日期 `2026-99-99`、标题含
  链接括号照收进索引。
- `gen_version_manifest` 空白版本 + `--assets ,` 解析出零
  资产，签出 `assets: []` 的空清单 exit 0；资产名可带路径
  逃逸；URL 带 userinfo/fragment/非法端口照收；私钥任意
  `xxx:` 前缀都接受（拿错钥匙类型不自知）。
- `debug_rule` 两来源同给静默以文件为准；`--max-pages -1`
  照跑；一条没抓到 exit 0；坏 JSON 裸抛；`rule_id` 非字符串
  照收；目录当规则文件走 exists 分支后裸崩。
- `verify-framework.sh` 根不存在继续跑出一堆误导结果；
  断链检查用 `grep -oP`，BSD grep（macOS）无此选项会
  静默漏检全部断链还报「链接有效」。

## 决策

- **零扫描 = 未验收**：三门禁扫不到 backend 文件/枚举不到
  模块一律记违规/失败非零退出；解析不了的文件记违规行
  （含行号），不静默跳过。合法树行为不变。
- **打包清单 problems 进报告与退出码**：缺/未知/重名任务、
  无包含项、展开零文件、缺 Qt 翻译排除、包含路径逃逸，
  逐条记 `problems`；「三任务一致」只在三任务齐全且无
  problems 时才说；根/workflow 不存在 exit 2。
- **ADR 索引严格参数**：恰一 `--check`/`--apply`，未知参数/
  缺值 exit 2；零 ADR、索引表头不恰一干净断言；文件名编号
  须与 H1 一致、日期须真实存在、标题不含链接括号。
- **签名清单拒绝空与逃逸**：版本去空白后非空且不含空白/
  控制字符；资产与 sha256 解析出零个拒绝；资产名须裸
  文件名；URL 拒 userinfo/fragment/非法端口/空白；私钥
  前缀只认 `ed25519:`。
- **调试工具失败要出声**：两来源互斥、坏 JSON/rule_id
  干净 exit 1、上限须正整数、未抓到 exit 1。
- **verify-framework**：根不存在/多余参数 exit 2；断链
  提取改 ERE+sed，不依赖 GNU grep -P。

## 后果

- 产品代码零改动，无界面变化、无截图。旧测试 20 处钉的
  正是假绿口径（零任务自称三任务一致、未抓到 exit 0、
  语法错误跳过、无参数返回 None 等），按新口径修正并
  注明 ADR-730；打包 fixture 补齐第三任务。
- 新增守卫 `tests/test_adr730_scripts_gate_false_success.py`
  45 则：三门禁零扫描/语法错误、打包 problems 全形态、
  regen 严格参数与形状拒绝、签名清单拒绝与合法签名、
  debug 互斥/上限/坏输入、verify-framework 坏根。
- `char_stats_sync.py` 本轮未动（子命令必填已 exit 2，
  数据面形状此前 ADR-680/721 已收口）。
- CI 是否转绿仍要等积压推送（voyager 不在线，本地待推
  积压含本轮）后远端重跑验证；Windows 红因 annotation
  无节点信息仍未确证同源，不预先猜修。
