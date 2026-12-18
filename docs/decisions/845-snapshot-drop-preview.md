# ADR-845: 快照 .json 拖放预览（只预览不写盘，预览记住文件供合并）

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，拖放区、桥接与字符统计同步区块。

## 盘点结论

ADR-841–844 让 .txt 与字体都能拖到窗口导入，但字符统计
快照（.json）仍只有对话框三条路：预览导入、导入合并、
预览恢复，.json 拖到窗口被 entered 拒绝。三条路里合并与
恢复都是写操作（恢复整表替换），拖放不能替用户决定走
哪条；预览是干跑零写盘，与文本拖放落预览确认流同口径。
另一处断点：预览回包本就带 path，但设置页不记，预览完
点「导入合并」还要开对话框重选同一文件。

## 决策

- **UploadDropArea 扩认 .json**：kind 新增 snapshot，
  类型仍由第一个可认文件决定，只取第一个 .json（单
  文件预览，批量角标仍只属字体）；覆盖层图标换导入卡
  同款下载图标，无提示文字（R2）。
- **MainDropImport 快照路**：先 push 设置页、核对
  currentPage 后调桥接 loadDroppedSnapshotFile，顺序与
  文本/字体路一致，状态行与错误行都在设置页承接。
- **桥接只做干跑预览**：loadDroppedSnapshotFile 只认
  file:// 的 .json（与快照对话框过滤器同口径），不认
  返回 False 不发信号；认下发
  charStatsSyncDropPreviewStarted 置导入卡 busy（拖放
  无按钮点击，ADR-459 的 busy 契约补上置位端），再走
  importCharStatsSnapshotFrom(path, True) 干跑。导入卡
  已有操作在飞时直接返回 False 不派发——适配层同名
  守卫会发失败信号，误清在飞操作的 busy。槽计数
  180→181、信号 153→154。
- **预览记住文件**：CharStatsSyncSection 记
  pendingSnapshotImportPath，干跑回包写入、合并成功
  清、失败保留可重试；「导入合并」有记住文件时直达
  importCharStatsSnapshotFrom 合并，不再重选，无预览
  时仍走对话框。预览状态行带文件名，合并的是哪份
  一眼看清（内容本身，非提示文字）；要换文件先预览
  另一份即覆盖记住的文件。

## 验证

- 离屏探针（合成 QDragEnterEvent/QDropEvent，须
  QML_DISABLE_DISK_CACHE=1 + qtlibs LD_LIBRARY_PATH）：
  .json 拖入 accepted、kind snapshot、松手先 push
  设置页后桥接收到编码原文（截图
  hidden_files/screenshots/adr845-after/）；双 .json
  只取第一个；.json 先行混合胜出；.txt/.ttf 先行
  不回归；push 失败桥接零调用；.xml 拒绝；按钮点击
  不回归。
- `tests/test_adr845_snapshot_drop_preview.py` 静态契约
  + 桥接干跑/拒绝/在飞跳过 + 适配层在飞判定；
  ADR-614 槽/信号计数、pass3 字符统计 busy 计数同步
  更新。
