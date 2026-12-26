# ADR-741: 文本写盘行尾预检——Windows CRLF 漂移面收口

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739/740）。PR #55 远端
> head `8d1a345` 未变、voyager 不在线，ADR-726–740
> 修复全在本地待推。本轮补 ADR-740 未覆盖的一面：
> 文本写盘的行尾翻译。

## 背景（逐面实测）

- ADR-740 钉死了文本 IO 的显式 `encoding=`，但行尾是
  另一条轴：`Path.write_text` / `open("w")` 默认
  `newline=None`，写入时 `\n` 按 `os.linesep` 翻译——
  Windows 上落盘成 CRLF，Linux/macOS 是 LF。同一份
  内容在三平台写出不同字节，本地全绿测不出。
- 产品主写盘路径早已收口：`atomic_write_text` 统一
  UTF-8 + LF 字节写（ADR-656），配置/历史/快照/缓存
  全部走它。但 AST 扫 src/scripts/tools 仍有 11 处
  绕过它的直写未钉 `newline=`：
  - `ott_script_client` 沙箱临时脚本源码——Windows 上
    源码字节被改（CRLF），与下载/缓存的 LF 口径不一致；
  - `ui_probe` 场景 seed 文件——seed 的字符串 payload
    在 Windows 上落盘变 CRLF，被测应用读到的内容与
    场景声明不一致，验收口径随平台漂移；
  - `ui_probe` 报告/mock bridge QML/自检探针/快照与
    suite 输出——跨平台 diff 全是行尾噪声；
  - `file_lock` 旁路锁文件 `open("a+")`——从不写内容，
    但口径一并钉死，免得日后往里写 pid 时踩坑。
- 测试侧 571 处 fixture `write_text` 不在此列：CRLF
  fixture 反而覆盖 Windows 用户文件的真实面，钉死
  反而丢覆盖。

## 决策

- 11 处直写全部补 `newline="\n"`（`Path.write_text`
  的 newline 参数 Python 3.10+ 可用，项目要求
  ≥3.12），与 `atomic_write_text` 同口径：产品/脚本/
  工具写出的文本文件三平台字节一致。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （12 → 14 则）：
  1. AST 扫 src/scripts/tools/main.py：`write_text`
     须带 `newline=`；`open` 字面量模式含 w/a/x/+
     且非二进制时须带 `newline=`（builtin
     `open(path, mode)` 与 `Path.open(mode)` 两形态
     都认）；扫描为空也红。
  2. 行为锁：`SmokeReport.write` 落盘字节无 `\r`
     且以 `\n` 结尾。
- 无界面变化；产品行为仅沙箱临时脚本与锁文件行尾
  钉死，语义不变。

## 影响

- 任一处新直写回潮本地即红，不等远端三平台。CI
  转绿仍须 voyager 在线推送后远端重跑确证；三仓
  积压待推不变（typetype 本轮提交、texts
  `4d58bff`、hub `e6e7c38`）；hub verify 无签名
  维持治理例外。
