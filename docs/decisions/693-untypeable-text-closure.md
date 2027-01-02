# ADR-693: 载文不可打字符收口——清洗归 prepare_typing_text 单点

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `src/backend/utils/text_normalize.py`（载文单点
> `prepare_typing_text`）、
> `src/backend/presentation/text_load_coordinator.py`、
> `src/backend/presentation/bridge.py`、
> `src/backend/presentation/adapters/text_adapter.py`、
> `src/backend/presentation/adapters/wenlai_adapter.py`、
> `src/backend/application/session_context.py`（分片面）、
> `src/backend/application/usecases/load_text_usecase.py`（剪贴板面）
> 前置：ADR-657 Unicode 规范化、ADR-688 本地文本编码、
> ADR-689 乱序字素簇、ADR-690 QML 码元切字。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内），无新评审（Copilot 评审
> 2026-12-08 一条）；voyager SSH 连接关闭，待推积压不变
> （typetype 75e2d28..12c4a77 + 本轮、hub c525c27..f2fb7b6）。

## 背景

载文落地的清洗口径此前各面互不一致。探针按旧口径实测
同一文本经三条路径的结果：

1. **剪贴板**（`_extract_clipboard_text`）：剥 `\t\r\n` 与
   正则 `[\u200b-\u200f\ufeff\u2060\u00ad]` 一小撮不可见
   字符——却把 ZWJ（U+200D）/ZWNJ（U+200C）一起剥掉：
   emoji 家族 `👨‍👩‍👧` 被拆成三个独立 emoji、波斯文词内
   ZWNJ 被删改掉词形；发文格式正文路径还漏 tab（正文
   里的 `\t` 原样保留）。
2. **协调器**（`_prepare_typing_text`）：只剥 `\r\n`，
   tab、零宽空格、BOM、软连字符、U+2028 全部保留。
3. **bridge/文本/晴发文 adapter**：只做 NFC
   （`normalize_text`），连换行都保留——自定义文本、
   联邦全文、晴发文内容里的 `\n` 直接进打字目标。

后果：同一文本换个来源就多出打不出的字。tab 在下 pane
抢焦点、零宽空格/BOM/U+2028/U+2029/控制符输入法上不
了屏，总字数却把它们算进去，完成判定不可达，用户只
看到「还差几个字」却找不到字在哪。

## 决定

1. **载文单点 `prepare_typing_text`**（`text_normalize`）：
   剥离不可打字符后 NFC。不可打 = Cc（控制符，含
   `\t\n\r`、VT/FF、NEL 与 C1）、Zl/Zp（U+2028/U+2029
   行/段分隔符）、Cf（格式符：零宽空格、BOM、软连字符、
   双向控制、词连接符、标签符等），唯 ZWJ/ZWNJ 除外
   ——二者参与 emoji/波斯文成簇，是内容不是格式噪声
   （剪贴板旧正则误伤一并修复）。Cf 区间按 Unicode
   15.0 类别表列全为正则（大文本不逐字查类别），收口
   测试以当前 `unicodedata` 全表扫描锁死：新版 Unicode
   新增 Cf 时测试失败指出补区间，不静默漏剥。空格类
   （半角/全角/NBSP）是可见内容、变体选择符/肤色修饰
   符是成簇内容、全角标点是打字目标本身，均保留不折
   （与 `normalize_text` 只 NFC 不 NFKC 同口径）。无不
   可打字符且已 NFC 时原样返回同一对象，中文文本零
   拷贝。`normalize_text` 本身语义不变（输入上屏、字符
   统计键仍只 NFC）。
2. **全部载文面接线**：协调器 `_prepare_typing_text`
   改为委托单点；bridge 全部 7 处 `textLoaded.emit`
   （自定义文本含发文格式副本的正文与字数、联邦全文、
   分段/乱序）与文本/晴发文 adapter 的发射改走单点；
   分片面（`setup_slice_mode`、`current_slice_content`
   setter）在切分/计数前先过单点，总片数与字数不含不
   可见字；剪贴板提取删自有不可见正则、普通与发文正
   文两路统一过单点。ADR-657 的发射点盘点测试同步收
   紧：只做 NFC 的 `normalize_text` 不再算过关。

## 已知局限

- NBSP（U+00A0）等非常规空格保留：可见但输入法空格
  产出的是 U+0020/U+3000，含 NBSP 的目标仍可能卡住。
  空格等价（打半角空格算对 NBSP）是计分口径决策，
  不在本轮清洗口径内，留作候选。
- 本地文章/练单器的段落分页仍按原文字符计数（不可
  打字符占段长），发射时才剥——与此前换行占段长同
  口径，计分总字数以落地文本为准，不受影响。
- 未分配码点（Cn）与私用区（Co）保留：可能是字体
  内容，不在格式噪声口径内。

## 影响

- 任一来源载文的目标文本只含可打字符；含 ZWJ/ZWNJ
  的文本经剪贴板不再被拆簇/改词形；无不可打字符的
  文本逐字不变。
- 8 则收口测试（`tests/test_adr693_untypeable_text_closure.py`，
  含 Cf/Cc 全表扫描与剪贴板/协调器/分片三面接线实测）；
  ADR-657 发射点盘点测试同步收紧。
- 无界面变化（布局与文案不变），不附截图。
