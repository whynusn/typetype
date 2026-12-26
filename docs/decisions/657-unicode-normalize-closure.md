# ADR-657: Unicode 规范化收口——utils.text_normalize 单点（NFC）

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：`utils/text_normalize.py`（新）、
> presentation 载文发射面（bridge/coordinator/text/wenlai adapter）、
> typing_adapter 上屏入口、application 分片/缓存/乱序、domain 字符统计键
> 前置：平台假设预审计续面（ADR-648–656 后）；开轮查 CI：typetype
> PR #55 远端仍 75e2d28，三平台红为已知（ADR-648–656 修复未推）；
> Copilot 评审无实质内容（配额不足）；voyager SSH Connection closed，
> 待推积压不变（typetype 75e2d28..9622cfa + 本轮、hub c525c27..f2fb7b6）。

## 背景

同一视觉文本有多种码点表示：`é` 可为单码点 U+00E9（NFC），也可为
`e` + 组合重音符 U+0301（NFD）；韩文音节可拆成字母码点序列。
macOS 侧文本（剪贴板、文件名、部分编辑器导出）与跨平台贡献的
OTT 文本常带 NFD，而输入法上屏几乎恒为 NFC。此前载文与上屏都
不做规范化（全仓 `unicodedata` 仅出现在沙箱白名单），实测：

1. **NFD 载文 + NFC 上屏**：`café`（NFD 5 码点）载入后按 NFC
   打完，`é` 处判错、字数 4/5、完成判定永远不可达——视觉完全
   相同却打不对、打不完。韩文 NFD 更甚（6 码点对 2 音节，全错）。
2. **NFC 载文 + NFD 上屏**（个别输入法/粘贴）：同样判错且字数溢出。
3. **乱序拆组合符**：分片乱序/全文乱序按码点 shuffle，NFD 的组合
   符与基字被拆到不同位置，生成无法输入的孤立组合符。
4. **分片切分拆组合符**：按码点切段，段界可落在基字与组合符之间。
5. **字符统计键分叉**：同一视觉字因码点表示不同落成两行统计
   （如 U+212B Å 与 U+00C5 Å）。

## 决定

1. **单点模块** `utils/text_normalize.py`（叶子，任何层可导入）：
   `normalize_text` 统一 NFC，已 NFC 时 `is_normalized` 快路原样
   返回（中文文本恒 NFC，零拷贝零行为变化）。只做 NFC 不做
   NFKC——NFKC 折叠全角标点、①、Ａ 等兼容字符等于偷换打字
   目标；不剥零宽字符/BOM（ZWJ 参与 emoji 组合，是内容决策）。
2. **载文面全量收口**：全仓 16 处 `textLoaded.emit` 首参一律经
   `normalize_text` 或协调器 `_prepare_typing_text`（原
   `_strip_newlines` 改名，内部去换行 + NFC）；`loadFullText`
   在发文格式拼装前先规范化，保证剪贴板字数与打字文本一致。
   AST 盘点测试锁死发射点数量与形态，防新入口漏过。
3. **上屏面**：`TypingAdapter.handleCommittedText` 先 NFC 再比对；
   规范化改变码点数时增量按规范化后段长计（`grow_length` 是下
   pane 的 UTF-16 增量，与计分口径不再对应），未改变时走原
   UTF-16→码点映射（代理对语义不变）。
4. **分片/缓存/乱序**：`setup_slice_mode` 入口与
   `current_slice_content` setter 规范化（切分与乱序都在 NFC 上
   进行）；`TextSessionUseCase._shuffle_full` 乱序前规范化。
5. **字符统计键**：`CharStatsService.accumulate` 入口规范化，
   同一视觉字只落一行。

## 已知局限

- 大文本 Feistel 虚拟乱序按码点置换且不全量读入，NFD 组合符仍
  会被拆散；文件分段 provider 按字节索引切段，段界落在基字与
  组合符之间时两段各自规范化无法重组。两者都要改索引口径，
  留作后续；常见路径（全文/分片/剪贴板/OTT 段）已收口。
- NFD 上屏后退格删组合字：下 pane 的 UTF-16 删除增量与 NFC
  计分口径的映射仍按原逻辑，极端情况下可能多删一字计分；
  此前该路径是全错，现为打对、仅退格边缘不精确。

## 影响

- NFD 来源文本（macOS 剪贴板/文件、跨平台 OTT）可正常打完；
  中文等 NFC 文本行为零变化（快路原样返回）。
- 旧钉子更新：`_strip_newlines` 改名 `_prepare_typing_text`；
  协调器测试 mock 文本改真 str（MagicMock 被规范化拒绝）。
- 无界面变化，不附截图。
