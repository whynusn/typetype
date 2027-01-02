# ADR-842: 全窗口拖放 .txt 导入

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，主壳（Main.qml / shell/）与导入文本页。

## 盘点结论

ADR-841 的拖放区只覆盖导入文本页。应用默认停在跟打页，
导入页藏在载文页的自定义来源里——把 .txt 从文件管理器
拖到刚打开的窗口上仍毫无反应，用户得先自己找到导入页
才拖得进去，拖放的便利被入口位置抵消。桌面惯例是拖到
窗口任意处即导入。

## 决策

- **MainDropImport**（src/qml/shell/，qmldir 登记）：
  把 ADR-841 的 UploadDropArea 提升到窗口级，Main 只
  注入 navigationView。任意页拖入 .txt 整窗描边 + 半
  透明填充 + 居中文档图标，无提示文字（R2）；非 .txt
  entered 拒绝、多文件取第一个 .txt、编码原文等口径
  逐字不变。DropArea 不吃点击，全窗覆盖不挡按钮/输入。
- **落点顺序**：松手先 push 导入文本页、再调桥接
  loadDroppedTextFile 走既有预览回流。导入页
  onActiveChanged 会清表单，先激活清完、后回流填预览；
  已在导入页时 push 是 NavigationView 同页早退（不触
  发 active 切换），表单不被清、预览直接填。push 的
  URL 以 "../pages/UploadTextPage.qml" 解析，与载文页
  「导入」入口同一绝对 URL、共用页面缓存实例。push
  后核对 currentPage 真到了导入页才调桥接：页面创建
  失败时预览信号无人接收，不白读文件、不把 filePath
  写进隐藏的缓存页。桥接缺失或无此槽时静默。
- **页级 DropArea 移除**：窗口级是全仓唯一拖放区，
  不存在嵌套双触发；UploadTextPage 只留注释指向窗口
  级入口，预览回流仍走 UploadBridgeSync。Main.qml
  49 → 55 行（实例化 + 注释），Phase 4 行数预算同步
  50 → 55，本体在 shell/ 组件内、主壳仍只做接线。

## 验证

- 离屏探针（合成 QDragEnterEvent/QDropEvent，须
  QML_DISABLE_DISK_CACHE=1 + qtlibs LD_LIBRARY_PATH）：
  跟打页替身拖入 .txt（%20 编码名）entered 接受、覆盖
  层整窗可见、松手先 push 导入页后桥接收到编码原文、
  currentPage 落到导入页；已在导入页再拖照常回流；
  push 失败（currentPage 不变）时桥接零调用；.md
  entered 拒绝且零 push 零回流；覆盖层下按钮点击不
  回归。截图 hidden_files/screenshots/adr842-after/。
- `tests/test_adr842_window_drop_import.py` 静态契约
  （Main 接线、push 先于 load、currentPage 核对、全仓
  唯一拖放区）；ADR-841 测试接线断言同步改为窗口级。
