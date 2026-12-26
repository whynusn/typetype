# ADR-659: 字素簇段界收口——切段吸附与簇级乱序

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：`utils/text_normalize.py`
> （字素簇口径）、`application/session_context.py`（分片切片/片内
> 乱序）、`application/usecases/text_session_usecase.py`（取段/全文
> 乱序）、`ott_sdk/federation.py` + `integration/ott_federation_provider.py`
> （OTT 本地分段切片）
> 前置：ADR-657 已知局限（Feistel 虚拟乱序与文件分段的组合符
> 段界）；开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台红
> 为已知（ADR-648 已修、ADR-640–658 未推）；texts PR #2 远端
> 52f9bb3 与本地一致，hub PR #2 远端 c525c27、本地领先 1 提交；
> Copilot 三仓均因配额未能评审，无可处理意见；voyager SSH
> Connection closed，待推积压不变（typetype 75e2d28..9554b55 +
> 本轮、hub c525c27..f2fb7b6）。

## 背景

ADR-657 把载文/上屏收敛到 NFC，但两处按码点工作的面仍会拆散
组合序列，且 NFC 本身救不了不可组合的序列：

1. **切段拆簇**：分片模式、文件/内存 provider 取段、OTT 本地
   分段都按码点网格硬切。段界落在基字与组合符之间时，下一段
   以孤立组合符开头——逐段 NFC 无法与上一段的基字重组，用户
   面对一个无法正常输入的字；ZWJ emoji、国旗、肤色修饰符、
   键帽序列同理在段界解体。`q` + U+0301 这类无预组合形的
   序列即使全文 NFC 也仍是 2 码点，同样被切。
2. **乱序拆簇**：片内乱序与小文本全文乱序按码点 shuffle，
   组合符与基字被拆到不同位置（ADR-657 只靠乱序前 NFC 救了
   可组合序列）；大文本 Feistel 虚拟乱序按码点置换且不读
   全文，NFD 文本（macOS 导出的大文件正是此形态）组合符
   全面拆散。

## 决定

1. **字素簇口径单点**（`utils/text_normalize.py`，UAX #29 子集）：
   `grapheme_clusters` / `cluster_offsets` / `has_cluster_forming` /
   `snap_boundary`。断界判定只看相邻两字符（GB9 Extend、GB9a
   SpacingMark、GB9b Prepend、GB6–GB8 韩文字母、CR/LF、控制符），
   两处有意简化：区域指示符整串算一簇（UAX #29 按对切分需要
   串首奇偶，段界判定将依赖远距离上下文；整串一簇使判定局部
   化，国旗仍完整）；ZWJ 之后一律不断（省略 GB11 的 emoji
   前置条件）。印度系连字 GB9c 未实现：virama 是组合符留在
   前一簇，后随辅音另起一簇。中文/ASCII 快路使常态扫描近乎
   零成本，无成簇字符时切分退化为逐码点。
2. **切段吸附**：段界向后吸附到最近簇界，上限 `slice_size - 1`
   ——吸附后的段恒非空，段 k 终点与段 k+1 起点是同一吸附
   函数，各段恰好拼回全文（无丢失、无重复）。簇长超过上限
   （Zalgo 式组合符堆叠、或 `slice_size=1`）时回退旧口径硬切。
   落点三处：`TypingSessionContext.get_current_slice_text`、
   `TextSessionUseCase.get_segment`（一次窗口读覆盖吸附所需
   邻字，文件 provider 稀疏索引路径同口径）、OTT
   `slice_local_segment`（ott_sdk 零依赖，吸附函数由
   integration 调用方注入，不注入时与旧口径逐字一致；
   `start_char`/`end_char`/`char_count` 随实际切片如实报告，
   `segment_size` 本就是 hint，协议兼容）。
3. **簇级乱序**：片内乱序与小文本全文乱序改以簇为单位
   shuffle。Feistel 路径先分块扫描成簇字符：无（中文常态）
   则码点置换即簇安全，维持 O(1) 内存虚拟乱序；有且总量
   ≤ 8,388,608 码点时改走物化簇乱序（NFC + `array('i')`
   偏移/索引双数组，约 64MB 瞬态上限，不建簇字符串列表）；
   无工厂（物化无处安放）或超上限时维持 Feistel 码点置换。

## 已知局限

- 超过物化上限的巨型 NFD 文件全文乱序仍按码点置换，组合符
  会被拆散；改簇级虚拟置换需要簇索引与码点偏移双向映射，
  与段寻址口径冲突，留作后续。
- 远端静态分段（instance 源的预切分段文件）由服务端切分，
  客户端拿到时段界已定，无法吸附；`segment_size_hint` 只是
  提示，源作者切分时避开组合序列即可。
- 簇乱序后相邻国旗串会并成一串、ZWJ 结尾簇与后随簇在
  重新切分时合并：码点多重集不变、仍可逐字输入，仅簇的
  重新识别口径变化，不影响打字判定。
- 簇长超过 `slice_size - 1` 的极端堆叠文本段界仍硬切
  （见决定 2），段首可能出现孤立组合符，与旧行为一致。

## 影响

- NFD 大文件与含 emoji/组合符的文本：分片、取段、OTT 分段
  不再切散字素簇，段首不再出现无法输入的孤立组合符；全文
  乱序（物化上限内）簇完整。无成簇字符的中文等常态文本
  吸附恒为恒等、Feistel 路径不变，行为零变化。
- 20 则收口测试（`tests/test_adr659_grapheme_boundary.py`）
  锁死簇口径与五处切段/乱序面的拼回/非空/完整性。
- 无界面变化，不附截图。
