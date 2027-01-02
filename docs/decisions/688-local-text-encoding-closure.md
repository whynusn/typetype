# ADR-688: 本地文本编码口径收口

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `utils/file_read.py`（decode_local_text / sniff_bom_encoding）、
> `integration/file_trainer_repository.py`、
> `integration/file_ziti_repository.py`、
> `integration/file_local_article_repository.py`、
> `integration/qt_local_text_loader.py`、
> `presentation/adapters/upload_text_adapter.py`
> 前置：ADR-664 本地文件有界读取单点、ADR-676 外部输入收口、
> ADR-686 本地文件身份收口。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内），无新评审（Copilot 评审
> 2026-12-08 一条、review comments 0）；texts/hub 公开 API
> 本轮 403 rate limit 未查到，不假装查过；voyager SSH
> Connection closed，待推积压不变（typetype
> 75e2d28..4716df1 + 本轮、hub c525c27..f2fb7b6）。

## 背景

探针实测：Windows 记事本另存的 UTF-16（「Unicode」）/
UTF-16BE / UTF-32 文本文件，在旧口径（五面各写
utf-8(-sig)→gb18030）下全面不可用——

- **练单器**：UTF-16 词表列表里直接隐形（list 跳过解码
  失败文件），载入抛原始 `UnicodeDecodeError`。
- **字提示**：UTF-16 方案列表为空，导入抛原始
  `UnicodeDecodeError`（不是「无有效提示」的友好拒绝）。
- **本地文章**：UTF-16/32 文章列表隐形；UTF-8 BOM 文章
  把 U+FEFF 计进正文与字数——首字是不可见、打不出来的
  字，字数多 1。
- **上传**：预览走 charset_normalizer 能正确显示
  UTF-16，上传校验却按 utf-8/gb18030 拒绝——预览能看、
  上传失败，同一文件两种真相。
- **本地文本加载器**（QtLocalTextLoader）：同旧口径，
  UTF-16 载文抛错。

分段 provider（文件分片会话）早已用 charset_normalizer
全文探测，UTF-16 在那条路是通的——五面与它口径不一致。

## 决策

- **编码口径单点** `utils/file_read.decode_local_text`：
  BOM 嗅探（UTF-32 先于 UTF-16，前缀重叠）→ utf-8 →
  gb18030。BOM 是无歧义信号，解码时消费、不进正文；
  无 BOM 时与旧口径逐字一致；全失败抛 gb18030 的
  `UnicodeDecodeError`，调用方既有损坏处理原样吸收。
- **不引入统计探测**：charset_normalizer 对短样本会把
  GBK 词表误判 Big5（探针实测 `苹果/香蕉` GBK → big5
  乱码），练单器/字提示正是短行文本面；确定性回落保
  既有 GBK 用户零回归。分段 provider 的全文探测不变。
- **流式面** `sniff_bom_encoding(prefix)`：本地文章
  `_detect_encoding` 先读文件头 4 字节嗅探 BOM 定编码
  （utf-32/utf-16/utf-8-sig，流解码消费 BOM），无 BOM
  维持 utf-8 全文试探 → gb18030。字数/分段/全文同口径。
- 五面接线：练单器 `_read_text`、字提示 `_decode`
  （列表/载入/导入同路）、本地文章探测、QtLocalTextLoader、
  上传校验（校验即落盘原字节不变，下游同单点解码）。

## 验证

- 新增 `tests/test_adr688_local_text_encoding_closure.py`
  8 则：BOM 五形态解码与不进正文、无 BOM 口径不变
  （utf-8/gbk/截断报错）、BOM 优先级、练单器 UTF-16
  可见可载、字提示列表/载入/导入、本地文章 UTF-16/32
  与 UTF-8 BOM 字数/分段、加载器、上传接受且下游读回。
- 相关套件与全量见提交信息；ruff check/format 过。
  无界面变化（文件可读性修正，走既有展示面）。

## 已知局限

- 无 BOM 的 UTF-16/32 仍按旧口径（可能乱码或报错）：
  无歧义信号可判，统计探测短样本误判风险大于收益；
  记事本等主流工具另存 UTF-16 恒带 BOM。分段会话路
  径经 charset_normalizer 仍可读无 BOM 形态。
- Big5 文本仍被 gb18030 回落解成乱码（与旧口径一致）：
  GBK/Big5 无确定性区分法，短样本统计探测会误伤 GBK
  词表；长文分段路径经 charset_normalizer 可正确识别。
- JSON 面（配置/历史/字统计导入）维持 utf-8 机器格式
  口径，未纳入本次收口。
- 两处乱序仍按码点切分（typing_adapter
  shuffle_and_prepare、bridge 分片全文乱序）是
  ADR-659 字素簇口径的漏口，下一轮候选。
