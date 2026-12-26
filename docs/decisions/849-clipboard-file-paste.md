# ADR-849: Ctrl+V 粘贴本地文本文件载文（与拖放同口径）

<!-- 状态: accepted | 决策日期: 2026-12-19 | 最后验证: 2026-12-19 -->

> 日期：2026-12-19 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，剪贴板端口、Wayland 剪贴板 reader、
> 载文用例。无界面变化（入口/布局不变）。

## 盘点结论

拖放线（ADR-841–848）把 .txt/.md/.markdown 文件拖进窗口
已全通，但对称的另一条路断着：在文件管理器里复制一个
.txt、切回 typetype 按 Ctrl+V，载文只读剪贴板
text/plain——文件复制时 text/plain 往往是路径串，于是
路径本身被当正文载入打字区（实测
`load_from_clipboard` 返回 success 且正文为
`/home/user/文章.txt`），或在只提供 uri-list 的来源下
报「当前剪贴板无文本内容」。剪贴板端口只有 `text()`，
uri-list 从未被读过。

## 决策

- **端口扩 `urls()`**：`ClipboardReader` 新增
  `urls() -> list[str]`。Wayland reader 先
  `wl-paste --type text/uri-list`（有界 1 MiB、剥注释
  行，失败/超时/超限回退 Qt，与 `text()` 的 ADR-647
  回退口径一致），Qt 侧读 `mimeData().urls()`；毒化/
  异常一律回空列表不抛。
- **用例按文件优先分发**：`load_from_clipboard` 先看
  urls——含 file:// 时第一个可认文本文件
  （.txt/.md/.markdown，与导入对话框/拖放同口径
  ADR-847）读内容载入：有界读
  （`read_bytes_limited` 32 MiB，ADR-664）+ 本地编码
  口径（`decode_local_text` BOM→utf-8→gb18030，
  ADR-688），发文标记/段号解析与纯文本粘贴共用
  `_load_from_raw_text`，来源标签记文件名（内容本身，
  不加提示文字，R2），不参与排行榜不变。
- **只有不可认文件时明说拒绝**：复制字体/图片/快照后
  Ctrl+V 报「剪贴板中的文件不是可载入的文本文件」，
  绝不把路径串当正文（与 ADR-846 拖链接不回落纯文本
  同理）。字体/快照的粘贴导入不在本轮——Ctrl+V 在跟打
  页触发，成败承接面在设置页，硬塞会静默。
- **无 file:// 不变**：纯文本、http 链接复制走原文本
  路逐字不变；旧 reader 无 `urls`、毒化回包（非列表/
  非 str 条目）回落文本路。

## 验证

- `tests/test_adr849_clipboard_file_paste.py`：粘贴
  .txt 载内容不载路径、.MD 大写认、混合取第一个可认、
  只有 .ttc 明说拒绝、缺失/空文件干净失败、gb18030
  解码、纯文本/链接不变、旧 reader 与毒化回包回落、
  wl-paste uri-list 解析与 Qt mime 回退、三处扩展名
  口径一致断言。
- 离屏探针（真 Qt 剪贴板 setMimeData urls+路径文本）：
  文件粘贴载正文且标签为文件名、字体粘贴拒绝、纯文本
  不变；全量分片结果见提交信息。
