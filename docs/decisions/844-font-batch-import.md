# ADR-844: 多字体导入（拖放批量 + 对话框多选）

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，拖放区、字体对话框与字体适配层。

## 盘点结论

ADR-841–843 让 .txt 与字体都能拖到窗口导入，但一次只收
一个：拖入五个字体只导入第一个、其余静默丢弃，字体
对话框也只能单选。字体是库条目、彼此独立（入库、列表
展示、逐个删除），没有只收一个的理由；文本是单文档
预览确认流（标题 + 预览 + 提交），批量直存会绕过确认
且同名覆盖，故文本保持只取第一个。

## 决策

- **UploadDropArea 收集同批字体**：类型仍由第一个可认
  文件决定（混合拖入按用户排列顺序，口径不变）；kind
  为 font 时同批全部字体进 urls，kind 为 text 时只取
  第一个 .txt。信号 fileDropped(url, kind) 改为
  filesDropped(urls, kind)。覆盖层图标角标（InfoBadge）
  在个数 >1 时显示将导入个数——数字是内容本身，不是
  提示文字（R2）；单文件无角标，观感不变。
- **汇总回报，不逐个发信号**：逐个 addFont 时
  fontAdded 成功清错误行、失败写错误行，批量里先失败
  后成功会把失败抹掉。新增 FontAdapter.addFonts：
  逐个入库、收集全部结果后只发一条汇总 fontAdded
  （全成功 success=True「已添加 N 个字体」；有失败
  success=False，文案带成功/失败计数与每个失败文件
  名+原因，错误行承接、列表同时显示已添加的）。
  重复路径去重；非法路径计失败；单次上限 100 个，
  超出计失败并在文案注明（每个字体同步复制入库，
  无界批量会冻住界面）；任一成功后 loadFonts 一次。
  同主干 A.ttf + A.otf 同批：先到入库、后到按既有
  身份规则（ADR-686）计失败并在汇总中点名。
- **两条入口同口径**：桥接槽 loadDroppedFontFile 改
  批量形 loadDroppedFontFiles（槽计数仍 180，单槽并入
  不留孤儿槽）逐个解析 URL，不认的跳过，0 个返回 0
  不发信号，1 个走原 addFont 单加文案，多个走
  addFonts；openFontFileDialog 改
  ExistingFiles 多选，选 1 个走原 addFont、多个走
  addFonts。MainDropImport 字体路先 push 设置页再调
  批量槽，顺序与核对不变。

## 验证

- 离屏探针（合成 QDragEnterEvent/QDropEvent，须
  QML_DISABLE_DISK_CACHE=1 + qtlibs LD_LIBRARY_PATH）：
  三字体拖入 entered 接受、角标计数 3 可见（截图
  hidden_files/screenshots/adr844-after/）、松手先
  push 设置页后桥接收到三条编码原文；字体+文本混合
  只收字体；文本先行仍只取第一个 .txt 跳导入页；
  单字体无角标；push 失败桥接零调用；按钮点击不回归。
- `tests/test_adr844_font_batch_import.py` 静态契约 +
  适配层汇总（全成功/部分失败不被后成功抹掉/去重/
  非法计数/上限溢出）+ 桥接批量解析；ADR-841/843
  信号断言、ADR-585 对话框用例、ADR-614 槽计数同步
  更新。
