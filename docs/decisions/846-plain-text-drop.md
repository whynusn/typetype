# ADR-846: 拖入纯文本载文（与 Ctrl+V 剪贴板载文同路）

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，拖放区、桥接、文本适配层与载文用例。

## 盘点结论

ADR-841–845 让 .txt、字体、快照 .json 都能拖到窗口，但
从浏览器/编辑器选中一段文字拖进来仍被 entered 拒绝
（DropArea 只认 text/uri-list），只能先复制再 Ctrl+V。
剪贴板载文已有完整链路：发文标记解析、段号提取、不可
打字符剥离、不参与排行榜。拖入的选中文字与剪贴板内容
是同一类输入，不该有第二条清洗口径。

## 决策

- **UploadDropArea 扩认 text/plain**：kind 新增 plain，
  覆盖层图标换剪贴板图标（与 Ctrl+V 同路，一眼看清），
  无提示文字（R2）；松手发 textDropped(text)，与文件路
  filesDropped 分开。判定序：文件优先；带 uri-list 的
  拖拽（链接/图片/不可认文件，其 text/plain 是地址）
  不回落纯文本，地址不当正文；空白纯文本 entered 拒绝。
- **MainDropImport 纯文本路**：先 push 跟打页、核对
  currentPage 后调桥接 loadDroppedText，载文结果由跟打
  页承接；已在跟打页 push 同页早退、直接载入替换当前
  文本，与 Ctrl+V 同口径。
- **后端同路复用**：桥接 loadDroppedText 非 str/空白
  返回 False 不发信号、不动当前会话（误拖不惊动）；
  认下走与剪贴板共用的会话切换序
  （_load_clipboard_like_text）；适配层
  loadTextFromDroppedText 与剪贴板共用 _load_text_sync；
  用例 load_from_dropped_text 与剪贴板共用
  _load_from_raw_text（发文标记/段号/剥离全同），来源
  标签记「拖放」与「剪贴板」区分，text_id 为 None 不
  参与排行榜。槽计数 181→182。

## 验证

- `tests/test_adr846_plain_text_drop.py`：拖放区判定序
  （文件优先、链接不回落、空白拒绝）、分发序、用例
  发文标记解析与空文本拒绝、桥接会话序与空白零调用；
  ADR-614 槽计数同步 182。
- 离屏探针（合成拖放事件）与全量分片结果见提交信息。
