# ADR-843: 全窗口拖放字体导入

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，主壳拖放区与桥接字体槽。

## 盘点结论

ADR-841/842 让 .txt 能拖到窗口任意处导入，但字体导入
仍只有设置页字体管理对话框「添加字体」一条路：把
.ttf/.otf 从文件管理器拖到窗口上，entered 阶段就被
拒绝、光标显示禁止——同一窗口对一种文件敞开、对另一
种文件关门，用户无从预期。字体扩展名与文本不重叠，
不存在落点歧义（.json 快照类多义文件不在本轮口径）。

## 决策

- **UploadDropArea 扩认字体**：可认文件 = .txt/.ttf/.otf
  （与两个对话框过滤器同口径）；多文件取列表里第一个
  可认的（混合拖入按用户排列顺序，单选口径不变）；
  非可认文件 entered 拒绝口径不变。覆盖层图标随类型
  切换（.txt 文档图标、字体 ic_fluent_text_font），
  仍无提示文字（R2）——拖进来的是什么由图标说明。
  fileDropped 信号带 kind（"text"/"font"）。
- **MainDropImport 按 kind 分发**：文本路径逐字不变
  （先 push 导入页再 loadDroppedTextFile）；字体先
  push 设置页再 loadDroppedFontFile——fontAdded 的
  成败只由设置页外观区承接（错误行 + 字体列表，
  ADR-630），先到设置页再添加，成功看见新字体、
  失败看见错误行，不静默。push 后核对 currentPage
  才调桥接、桥接缺失静默，两条路同款。
- **桥接 loadDroppedFontFile**（槽计数 179 → 180）：
  只认 file:// 的 .ttf/.otf，不认返回 False 不发
  信号；认下走 addFont 同一条路（适配器校验路径、
  入库、fontAdded 回报 + loadFonts 刷新）。URL →
  本地路径解析抽为 _dropped_file_path 与文本槽共用
  （编码还原、Windows 盘符/UNC 口径一处维护）。

## 验证

- 离屏探针（合成 QDragEnterEvent/QDropEvent，须
  QML_DISABLE_DISK_CACHE=1 + qtlibs LD_LIBRARY_PATH）：
  跟打页替身拖入 .ttf（%20 编码名）entered 接受、
  kind=font、覆盖层字体图标可见（截图
  hidden_files/screenshots/adr843-after/）、松手先
  push 设置页后桥接收到编码原文；.txt 仍跳导入页；
  混合拖入取第一个可认（字体先/文本先两例）；字体
  push 失败桥接零调用；.woff2 entered 拒绝零 push
  零调用；覆盖层下按钮点击不回归。
- `tests/test_adr843_font_drop_import.py` 静态契约 +
  桥接行为（接受/拒绝/共用解析）；ADR-841 信号断言
  与 ADR-614 槽计数同步更新。
