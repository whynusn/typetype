# ADR-841: 导入文本页拖放 .txt 导入

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，导入文本页（UploadTextPage）与桥接
> 文本文件预览回流。

## 盘点结论

导入本地文本此前只有「从文件导入」按钮打开系统对话框
一条路：全仓无一处 DropArea，把 .txt 从文件管理器拖到
窗口上毫无反应。桌面应用拖放导入是惯例路径，键盘/按钮
路径已完整，缺的是指针的第二条路。

## 决策

- **UploadDropArea**（src/qml/upload/，qmldir 登记）：
  DropArea 覆盖整个导入页（挂回页面本体，FluentPage
  默认内容进 ColumnLayout，锚定容器盖不住页眉且与布局
  打架），不吃鼠标点击、按钮/输入框不受影响。拖入
  .txt 时整页描边 + 半透明填充 + 居中文档图标——布局
  自己会说话，不加提示文字（R2）。非 .txt 在 onEntered
  就拒绝，拖放光标显示禁止，不进 onDropped、不弹错误
  通知；多文件取第一个 .txt（与对话框单选同口径）。
  取 uri-list 编码原文而非 drag.urls 的 toString()
  （后者解码 %20 等转义），空格/# 等字符由桥接
  unquote 还原。
- **桥接 loadDroppedTextFile(url)**：只认 file:// 的
  .txt（大小写不敏感，与对话框过滤器同口径）；非 .txt/
  非 file:// 返回 False 且不发信号，页面已有表单内容
  不被误拖清掉。Windows 盘符与 UNC 主机名拼回本地
  路径。认下的文件走抽出的 _emit_text_file_preview，
  与对话框共用同一条 textFileLoaded/
  textFilePathLoaded 预览回流（前 20 行/4096 字节预览、
  上传传完整文件、读失败发空串对弹导入失败），行为
  逐字不变。

## 验证

- 离屏探针（合成 QDragEnterEvent/QDropEvent，须
  QML_DISABLE_DISK_CACHE=1 + qtlibs LD_LIBRARY_PATH）：
  .txt（含 %20/%23 编码名）entered 接受、containsDrag
  覆盖层可见、dropped 发编码原文；.md 与 https URL
  entered 拒绝；混合多文件取第一个 .txt（大写扩展名
  认）；DropArea 下按钮点击不回归。截图
  hidden_files/screenshots/adr841-after/。
- `tests/test_adr841_upload_drop.py` 静态契约 + 桥接
  槽单元（接受/拒绝/预览共用）。
