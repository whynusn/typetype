# ADR-906: .doc/.xls/.ppt 旧版 Office 抽正文导入

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增旧版
> Office 展开单点 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤
> 器加旧版后缀。

## 盘点结论

导入线已认文件夹/压缩包/单文件压缩/epub/
新版办公文档与变体/网页·rtf/pdf/字幕/歌
词/表格/邮件/fb2/网页存档/笔记本/大纲/
gettext/文献库/日历名片/标记文本/剧本/
MIDI/OFD/MOBI/XLIFF·TMX/RSS·Atom·RDF 订
阅源/.enex 笔记导出/XPS 版式文档/Anki 卡
组，唯独 Word/Excel/PowerPoint 97–2003 的
.doc/.xls/.ppt 全路不认（ADR-901 记为不认
边界）——本轮探针实证三后缀顶层分类回
[]。中文存量课文/词表/课件里这是最常见的
一类，改扩展名当 zip 也打不开（OLE 复合文
件不是 zip）。stdlib 手写有界解析零依赖即
可抽，不新增依赖；只读本地文件。

## 决策

- **新增展开单点**：LEGACY_OFFICE_SUFFIXES
  = .doc/.dot/.xls/.xlt/.ppt/.pps，正文抽
  成单个纯文本 .txt 落缓存
  typetype-import-legacy-office（同 64MiB
  封顶/7 天自清），kind 恒为 text 进同一
  分组封顶（20）与预览队列，下游零改动。
  .pot 已是 gettext 模板口径，不在此列。
- **手写有界 CFB 读取**：MS-CFB 扇区链/迷
  你扇区链都带已访集合防环，链长不超过文
  件实际扇区数；只按后缀对账打开对应流
  （WordDocument+0Table/1Table、Workbook/
  Book、PowerPoint Document），.doc 里装
  表格流不冒充，宏流（_VBA_PROJECT 等）
  从不打开、不执行。
- **.doc 只抽主故事**：FIB 定位表流 CLX 的
  piece table，压缩片按文档语言代码页解
  8 位字（中文旧稿多 GBK）、未压缩片
  UTF-16LE；段落/换行/分页断行，单元格
  标记作制表符、行尾双标记断行（词表两列
  同 .xlsx 对齐）；域指令（HYPERLINK 地址
  等）不进、域结果进；页眉/页脚/脚注/文
  本框是别的故事，不进正文。加密/混淆文
  档与 Word 6/95 的旧 FIB 回空不猜。
- **.xls 按表抽单元格**：表序/表名/隐藏取
  BOUNDSHEET（按其字节偏移认子流，嵌入
  图表不串表），隐藏表跳过、多表表名作段
  首单表不标，行内制表符连、列对齐同
  .xlsx 口径；共享字符串查 SST（跨
  CONTINUE 的 grbit 与 UTF-16 半字拼接、
  富文本/扩展段跳过），8 位字按 CODEPAGE
  记录解（936=GBK 等）；公式只取缓存值、
  错误值不进、数字格式不解读按原值（同
  .xlsx 已知局限）。FILEPASS 加密回空。
- **.ppt 只抽幻灯片**：只抽顶层
  SlideContainer 内的 TextCharsAtom/
  TextBytesAtom（播放序即流内序，8 位字
  按本地文本单点解），大纲
  SlideListWithText 的同文副本、母版占
  位、演讲者备注不进（同 .pptx 口径）；
  无 SlideContainer 的异形文件回落全流文
  本原子。
- **封顶与拒绝**：抽出文字 1600 万字符、
  单元格 100 万、行数同 .xlsx 口径封顶；
  假 CFB/坏结构/无正文回 []；孤立代理与
  NUL 剥掉，落缓存编码不炸。
- **全路同口径**：顶层拖放/剪贴板粘贴/命
  令行/单实例转发、文本对话框过滤器、文
  件夹内成员都认；命令行至多 20 个、坏文
  件/无正文明说退出 2、usage 同步；压缩
  包内成员不递归（同其余展开类口径）。

## 不认的边界

- 加密文档（.doc fEncrypted、.xls
  FILEPASS、.ppt 加密流）：回空不破解。
- Word 6/95 与 Excel 5/95（BIFF5）的旧布
  局：FIB/BIFF 版本对不上回空不猜。
- .doc 的页眉页脚/脚注/尾注/文本框、.xls
  的图表与批注、.ppt 的备注与母版：不是
  正文，不进。
- 数字/日期格式不解读（同 .xlsx）：日期
  单元格按序列号原值进。
- 二进制 .xlsb、.pages/.numbers/.key、
  .chm、.hwp 仍不认（无 stdlib 解码或容
  器未盘点），后续轮次再议。

## 验证

- 新增 tests/test_adr906_legacy_office_
  import.py 14 则：.doc 片拼接与域/表格、
  页眉故事排除与 0Table、加密/假文件/串
  名拒绝、.xls 多表隐藏与单元格类型（含
  SST 跨段/富文本/扩展、RK/MULRK、公式
  缓存）、.xls 加密拒绝、.ppt 只抽幻灯片
  与无容器回落、大写与变体后缀、文件夹位
  置与坏文件跳过、文件夹与同文件去重、包
  内不递归、命令行接受/坏文件/封顶、对话
  框过滤器与展开、转发入口。
- ruff check/format、ADR 索引、分层与动
  态执行门禁、全量测试与基线比对结果见
  提交信息。
