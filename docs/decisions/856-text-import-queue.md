# ADR-856: 多文本文件导入队列（逐个预览确认）

<!-- 状态: accepted | 决策日期: 2026-12-19 | 最后验证: 2026-12-19 -->

> 日期：2026-12-19 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，cli_args、instance_inbox、桥接、
> MainDropImport 队列、拖放/粘贴分类。
> 无新界面文字（R2），角标数字即内容。

## 盘点结论

导入入口逐路打通后（拖放 ADR-841–848、粘贴
ADR-852、仓库链接 ADR-853、命令行 ADR-854、单
实例转发 ADR-855），多文本文件仍是断头路：拖放/
粘贴多选 .txt 只取第一个、其余静默丢弃（字体
ADR-844 早已批量），命令行给两个文件直接退出 2
（文件管理器多选 %F/%U 打不开），转发也只带一
个。用户批量导入一批练习文本只能一个一个拖。

## 决策

- **队列逐个预览，不批量直入**：每个文本都要
  标题与确认（既有单文档预览流），批量直入要
  猜标题、部分失败无处承接。多文件进
  MainDropImport 的导入队列，第一个立即进导入
  页预览，其余排队；导入成功、取消（跳过）、
  读失败（空预览）自动载入下一个，导入失败留
  在当前预览重试不推进。取消经桥接新槽
  `notifyImportPreviewCancelled` + 信号
  `importPreviewCancelled` 通知队列（页面只清
  自己的表单，队列状态单点在 MainDropImport）。
- **离开导入页整队作废**：导入页 onActiveChanged
  会清表单，离开再回来当前预览已没了；队列若
  留着会悬空堵住下一次导入。currentPage 离开
  导入页即清队列，下一次导入重新开始。
- **四路同口径至多 20 个**：拖放（UploadDropArea
  同批文本全收、角标显个数，读屏名「将逐个预
  览 N 个文本文件」）、粘贴分类（clipboard_
  import_files 同收）、命令行（cli_args 位置参
  数至多 20 个、任一坏文件退出 2 不播种，
  open_files 元组 + open_file 首个兼容旧调用）、
  单实例信箱（协议 v2 open_files 列表，drain
  仍认 v1 单文件，升级期间旧第二进程不丢）。
  队列总长封顶 40（在走时新文件排队尾）。
- **桥接信号改列表形**：openTextFileRequested
  (str) 改名 openTextFilesRequested(list)，
  request_open_text_files 逐个再认扩展名、不认
  跳过、全不认不发信号；单文件
  request_open_text_file 保留为薄封装。
  bootstrap/main 新增 open_files 参数，open_file
  旧调用合并同路；argv 逐个剥离（同名文件给两
  次是两个队列项）。

## 验证

- 目标测试 `tests/test_adr856_text_import_queue.py`
  18 例：命令行多文件序/超 20 退出 2/一坏全拒/
  同名两次、信箱 v2 往返/超限与坏形拒绝/空表
  activate/v1 兼容、粘贴分类全收与封顶、桥接
  列表发射跳坏/全坏不发/取消通知、QML 队列契约。
  ADR-841–844/852/854/855/614 旧断言同步新形状。
- 离屏真机探针（隔离 HOME，bootstrap 带两个文
  本文件）：第一个落导入页预览，取消后第二个
  预览自动载入，截图
  `screenshots/adr856-after/queue-second-preview.png`。
- ruff check/format、分层/动态执行、ADR 索引过；
  全量分片与基线比对见提交信息。
