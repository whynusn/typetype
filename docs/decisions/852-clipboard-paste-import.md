# ADR-852: 全窗口 Ctrl+V 粘贴文件导入（字体/快照/文本与拖放同路）

<!-- 状态: accepted | 决策日期: 2026-12-19 | 最后验证: 2026-12-19 -->

> 日期：2026-12-19 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，剪贴板分类用例、桥接分流、shell 粘贴路由。
> 无界面布局变化（无新文字，R2）。

## 盘点结论

拖放线 ADR-841–848 把文本/字体/快照/纯文本拖入做全，
ADR-849 又让 Ctrl+V 粘贴文本文件载文，但明确留下一句：
「字体/快照的粘贴导入不在本轮——Ctrl+V 在跟打页触发，
成败承接面在设置页，硬塞会静默。」现状：在文件管理器
复制字体/快照后 Ctrl+V，跟打页只明说拒绝，其他页毫无
反应，用户得改用拖放或文件对话框——同一文件两种拿法
（拖/复制）待遇不对称。

探针实证两个焦点事实（离屏真 QML）：窗口级 Shortcut
Ctrl+V 在可编辑项（TextField）聚焦时会劫持原生粘贴，
须以焦点守卫禁用；跟打输入区 TextArea 的 Paste
shortcut-override 先于 Shortcut，Ctrl+V 由 LowerPane
接管、窗口级快捷键在打字区根本不触发——两条入口都得
收口，不能只加一个 Shortcut。

## 决策

- **后端只分类**：`LoadTextUseCase.clipboard_import_files`
  与拖放 `UploadDropArea._droppableFiles` 同口径——只认
  file: URL，第一个可认文件决定 kind（text/font/
  snapshot），字体同批全收、文本/快照只取第一个；无可认
  文件回空分类。只分类不读文件，导入成败仍走既有拖放路。
- **桥接分流**：`clipboardImportFiles()` 槽供 QML peek；
  `loadTextFromClipboard`（跟打输入区/跟打页 Ctrl+V 入口）
  先 peek，字体/快照不载文、不动会话，改发
  `clipboardImportRequested(kind, urls)` 信号。适配器
  缺失/回包毒化一律回落原载文路，行为逐字不变。
- **QML 路由复用拖放分发**：`MainDropImport` 分发抽
  `routeFiles(urls, kind)`（先 push 承接页、核对
  currentPage、再调桥接，顺序不变）；新
  `shell/MainPasteImport` 持 Ctrl+V/Meta+V 窗口级
  Shortcut + 信号 Connections，任意页粘贴可认文件按
  拖放同路：字体批量进设置页汇总回报、快照进设置页
  干跑预览（零写盘，ADR-845 口径）、文本文件在非跟打
  页进导入页预览；跟打页粘贴文本/纯文本仍直接载文
  （ADR-849 不变）。纯文本/不可认文件在非跟打页不动作，
  不弹错误惊动用户。
- **焦点守卫**：可编辑文本项（有 paste/cursorPosition
  且非 readOnly）聚焦时 Shortcut 禁用，原生粘贴归输入
  框（探针实证 TextField 粘贴不被劫持）；readOnly 文本
  区粘贴本就无事发生，快捷键照常导入。
- Main.qml 只加实例化接线（+9 行，本体在 shell/），
  行数预算 55 → 64（ADR-842 同先例）。

## 验证

- `tests/test_adr852_clipboard_paste_import.py`：分类
  （字体全收、首个可认定 kind、不可认/非 file 回空、
  三处扩展名口径一致）、桥接槽与分流（字体/快照发信号
  不载文、文本/纯文本不变、毒化回包回落）、QML 接线与
  焦点守卫静态契约。
- 离屏探针（真 QML MainPasteImport+MainDropImport+
  假桥接/导航）：设置页按钮聚焦粘贴双字体路由设置页、
  TextField 聚焦原生粘贴零路由、非跟打页粘贴文本进
  导入页、跟打页粘贴文本走载文、纯文本非跟打页无动作、
  快照信号分流进设置页，全过。
