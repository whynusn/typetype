# ADR-900: .xliff/.xlf/.sdlxliff/.tmx 翻译文件抽句对导入

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 分类单点
> 新增 XLIFF/TMX 展开 + cli_args/bridge 承
> 接面。无新界面文字（R2）：覆盖层角标/预
> 览队列/对话框全部复用既有口径，文本对话
> 框过滤器加 *.xliff/*.xlf/*.sdlxliff/*.tmx。

## 盘点结论

导入线已认文件夹/压缩包/单文件压缩/epub/
办公文档/网页/RTF/PDF/字幕/歌词/表格/邮件/
FictionBook/网页存档/笔记本/大纲/gettext 翻
译文件（.po/.pot，ADR-883）/文献库/日历名
片/标记文本/剧本/MIDI/OFD/MOBI，唯独
XLIFF/TMX 句对容器全路不认——本轮探针实证
合法 .xliff/.tmx 顶层分类回 []。XLIFF 是本
地化行业交换格式（Trados 的 .sdlxliff、MemoQ、
OmegaT、Crowdin/Transifex 导出同族），TMX 是
翻译记忆交换格式，两者装的都是现成原文/译文
句对，与 .po 同为跟打材料；改扩展名当 txt 会
把 XML 标签、属性与注释一起打。两者都是
XML，stdlib ElementTree 零依赖即可抽句子，
不新增依赖。

## 决策

- **同分类单点**：XLIFF_SUFFIXES =
  (.xliff, .xlf, .sdlxliff, .tmx)，原文与
  译文句子抽成单个纯文本 .txt（文件名取
  原文件主干）落缓存 typetype-import-xliff
  （路径+mtime+大小作键、7 天自清、
  64MiB 封顶），kind 恒为 text 进同一分
  组封顶（20）与预览队列，下游零改动。
  条目封顶 100000、抽出文字封顶 1600 万
  字符，超限只取前部。
- **只抽句对**：XLIFF 1.2 取 trans-unit、
  2.0 取 segment 的直接子项 source/target
  （无 source 时 seg-source 分段原文顶
  上）；TMX 取 tu 下每个 tuv 的 seg，多语
  言轨逐条进。文件头工具信息、note 注释、
  context-group 上下文、prop 属性、
  alt-trans 备选译文、2.0 的 ignorable 与
  notes 不进。未译（target 空）只进原文；
  原文与译文相同或全文重复的句子逐行去
  重保首现（同 gettext 口径）。
- **行内代码标签整段跳过**：x/bx/ex/ph/it
  （1.2）、ph/sc/ec/cp（2.0）、bpt/ept/ph/it
  （TMX）装的是原生格式代码与占位符、不
  是句子文字，跳过其内容、tail 照进；
  g/mrk/pc/hi/sub 是包文字容器，文字照
  进。排版空白折叠成单个空格，一句一行
  （同 FB2 行内口径）。
- **根元素与后缀对账**：.xliff/.xlf/
  .sdlxliff 只认 xliff 根、.tmx 只认 tmx
  根，改扩展名的 XML 与互改的两种容器回
  [] 不冒充。带 ENTITY 声明的拒绝防实体
  膨胀；编码声明 expat 不认识（如 gbk）
  时回落网页解码单点按声明解、剥 XML 声
  明再解析（同 FB2 口径）。
- **全路同口径**：顶层拖放/剪贴板粘贴/命
  令行/单实例转发、文本对话框过滤器、文
  件夹内成员都认；命令行至多 20 个、坏文
  件/无句子明说退出 2、usage 同步；压缩
  包内成员不递归（同其余展开类口径）。

## 不认的边界

- .ttx（Trados TagEditor 旧格式）、.mqxliff
  等工具私有变体不认：非标准根/结构，
  等有真实需求再评估。
- bin-unit 二进制单元、skeleton 骨架文件
  不进：不是句子文字。
- translate="no" 的单元照进（同 gettext
  fuzzy 照进口径）：用户点名给的文件，文
  字照收、去重兜底。

## 验证

- 新增 tests/test_adr900_xliff_import.py
  15 则：1.2 句对/未译/去重/注释备选不
  进、seg-source+mrk、2.0 segment/
  ignorable、SDLXLIFF 命名空间与 ph 代
  码、TMX 多语言轨与 bpt/hi、根错配与假
  文件、只有文件头、ENTITY 拒绝、GBK
  编码声明回落、大写后缀与句内换行、文
  件夹位置与去重、包内不递归、命令行接
  受/坏文件/封顶、对话框过滤器与展开、
  转发入口。
- ruff check/format、ADR 索引、分层与动
  态执行门禁、全量测试与基线比对结果见
  提交信息。
