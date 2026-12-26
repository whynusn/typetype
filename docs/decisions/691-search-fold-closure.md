# ADR-691: 搜索折叠收口——全角/NFD/多词查询归折叠单点

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `src/backend/utils/text_normalize.py`（搜索折叠单点）、
> `src/backend/models/dto/catalog_entry.py`、
> `src/backend/presentation/models/open_library_model.py`、
> `src/qml/helpers/SearchText.js`（新建 QML 同口径单点）、
> `src/qml/typing/TextSourceListPanel.qml`、
> `src/qml/hub/HubRegistryDiscoveryDialog.qml`
> 前置：ADR-657 文本规范化（打字目标只做 NFC）、ADR-690
> QML 码点单点。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内），无新评审（Copilot 评审
> 2026-12-08 一条）；voyager SSH 连接关闭，待推积压不变
> （typetype 75e2d28..4a50984 + 本轮、hub c525c27..f2fb7b6）。

## 背景

三处搜索面（开源文库条目、本地文章/词库列表、注册表发现
页）旧口径都只做 `lower`/`toLowerCase` 后整串子串匹配。
探针按旧口径实测，以下查询全部搜不到：

1. **全角查询**：中文输入法全角模式打出的 `ＴＡＮＧ` 搜
   不到半角标题 `Tang Poetry`；反之全角标题搜不到半角
   查询。这是中文用户最容易撞上的一类。
2. **NFD 标题**：macOS 侧文本/文件名常带 NFD（`Cafe` +
   U+0301），输入法上屏恒 NFC（`café`），视觉相同却不
   命中——ADR-657 已为打字目标收过此口径，搜索面漏了。
3. **多词换序/跨字段**：`李白 唐诗` 整串不是
   `唐诗三百首 李白` 的子串；词落在标题与标签不同字段
   时同样不命中。全角空格分隔（`唐诗　三百`）亦然。
4. **casefold 与兼容字**：`strasse` 搜不到 `Straße`、
   `file` 搜不到 `ﬁle`、`1` 搜不到 `第①篇`（lower 不是
   casefold，兼容字不折叠）。

## 决定

1. **折叠单点（双实现同口径）**：Python
   `utils.text_normalize.fold_for_search` 与 QML
   `helpers/SearchText.js` 的 `foldForSearch` 均为
   NFKC + casefold，零宽空格/BOM 视作词界空格。JS 无
   casefold，`toLowerCase` 后补 `ß→ss`、`ς→σ` 两处已知
   差异；收口测试以样本表（全角/NFD/ẞ/词尾 sigma/连字/
   不可见空格/İ）锁死双实现输出逐字一致。
2. **多词 AND**：`search_tokens`/`searchTokens` 折叠后按
   任意空白（半角/全角/NBSP）切词，每词都是折叠后
   haystack 的子串才命中；空查询恒命中。单字/单词查询
   行为与旧口径一致（只是多了折叠命中）。
3. **三处接线**：`CatalogEntry.matches` 走
   `matches_search`；开源文库模型 `setSearch` 存折叠规范
   形（全角/大小写/多余空白同查同值，早退不重建）；
   本地列表面板与发现页改走 `SearchText.matchesSearch`。
4. **与打字目标口径刻意不同**：`normalize_text` 只做 NFC
   不做 NFKC（折叠全角等于偷换打字题目，ADR-657）；搜索
   是查找不是题目，折叠只扩大命中、不改任何展示与载文
   文本。

## 已知局限

- 不做拼音/简繁转换搜索（`tangshi` 搜「唐诗」、简体搜
  繁体标题仍不命中）：需词典数据，属新功能而非口径收口，
  不在本轮范围。
- JS `normalize` 与 Python `unicodedata` 的 Unicode 版本
  可能差一两版，新码点兼容分解理论上可不一致；样本表锁
  住的常用面一致，差异只影响极生僻兼容字是否命中。
- 折叠扩大命中面：搜 `1` 会命中含 `①` 的标题——这是
  NFKC 的预期语义，条目量级下噪声可接受。

## 影响

- 全角/NFD/多词/兼容字查询三处搜索面同口径命中；常态
  中文单词搜索结果不变（折叠对中文恒等）。
- 8 则收口测试（`tests/test_adr691_search_fold_closure.py`，
  QJSEngine 实跑 JS 单点 + 双实现样本一致 + 接线静态
  锁死）。
- 无界面变化（布局与文案不变），不附截图。
