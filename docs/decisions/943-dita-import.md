# ADR-943: DITA 技术文档 .dita/.ditamap 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand DITA
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加
> .dita/.ditamap 后缀。

## 盘点结论

导入线已认压缩包/电子书/办公/字幕/邮
件/数据库/结构化/平台条目/安装包/ISO/
Cabinet/XAR/7z/ar·cpio/.Z·LZMA/MDict
词典（ADR-936）/StarDict 词典
（ADR-937）/DSL 词典（ADR-938）/
dictd 词典（ADR-939）/XDXF 词典
（ADR-940）/TBX 术语库（ADR-941）/
TEI 学术文本（ADR-942）等，唯 DITA
技术文档全路不认——OASIS DITA 是技术
写作与产品文档的主题化标准（topic/
concept/task/reference/glossentry
主题 + map/bookmap 地图组织），正文
正是跟打素材，却只能在编辑器里逐段复
制。本轮探针实证 .dita/.ditamap 顶层
分类回 []。格式是单个 XML 文件，
stdlib ElementTree 有界解析即可展
开，不新增依赖。只读本地文件、不联网
（零服务器铁律）。

## 决策

- **认的形**：.dita/.ditamap 单文件
  （后缀大小写两形，判定一律
  name.lower().endswith）。根元素是
  DITA 主题（topic/concept/task/
  reference/glossentry/glossgroup/
  troubleshooting 等）或地图（map/
  bookmap 等），或 class 带
  topic/topic、map/map 的特化根，
  其余整份拒绝；带 ENTITY 声明拒绝
  防实体膨胀（同大纲口径）；编码声明
  expat 不认识（如 GBK）时回落网页
  解码单点（同大纲口径）。命名空间形
  同认，标签一律取 local 名。
- **正文口径**：主题根 title 作卷首
  行，shortdesc/abstract 与 body 各
  块（p/li/note/cmd/info/choice/
  dt/dd/glossdef/desc 等各成一行，
  表格 row 的 entry 以制表符连、格内
  段落空格连，codeblock/pre/lines
  保行）按文档序出，嵌套主题同口径续
  走、其题名作行。元数据与导航不进正
  文：prolog、titlealts 备选题名、
  related-links、indexterm 索引词、
  draft-comment/required-cleanup
  编辑标记、fn 脚注、glossAlt 变体、
  foreign/unknown 外来内容、图片与
  alt 跳过；xref/link 只留链文不带
  href，menucascade 菜单链以
  「 > 」连；汉字间折行空格去掉，作者
  空格（navtitle、汉字与英文间）保留。地图根 title/booktitle 作卷
  首，topicref/topichead/chapter/
  appendix/part 等引用只出 navtitle
  与 topicmeta 的 shortdesc（外链主
  题文件不跟随、不递归，同包内不递归
  口径），keydef 键定义、reltable
  关系表、bookmeta 与书单不进正文。
  块序保真不去重。只有卷首题名没有正
  文/引用题名不认（同 TEI）；空块跳
  过不拖垮整份，嵌套块不重复计数。
- **有界**：entered 同步判定只取封顶
  前部；行 10 万、字数 1600 万、扫描
  64MiB 全封顶（同 TEI 口径）。XML
  整份解析，超封顶整份拒绝不猜（同
  TEI 口径，截断的 XML 无从解析）；
  缓存 typetype-import-dita 同口径。
- **全路同口径**：顶层拖放/粘贴/命令行/
  转发、文本对话框过滤器、文件夹内成
  员都认；命令行至多 20 个、坏文件明
  说退出 2、usage 同步；压缩包内
  .dita 是嵌套容器不递归（同 .tei 先
  例，不进包内成员口径）。
- **不认的**：JATS .nxml 学术期刊文
  章、DocBook .dbk、AbiWord .abw、
  GraphML .graphml、GEDCOM .ged
  等同为未认的 XML/文本格式，本轮不
  选、不引入新依赖；不写文字回 DITA
  文件，不跟随 conref/keyref 内容引
  用与 topicref 外链主题，不解析
  DTD 外部实体。

## 验证

新增守卫覆盖 concept 题名/shortdesc/
块序/菜单链/元数据与导航跳过、task
步骤与 choices、reference 表格/
codeblock/fig/dl、glossgroup 术语
与嵌套主题、bookmap 引用题名/
shortdesc/不跟随外链/keydef 与
reltable 跳过、特化 class 根与大写
后缀、GBK 编码声明回落、根不对/坏
XML/ENTITY 声明不认、只有题名/只有
元数据/空地图/只有术语/空文件不认、
空块跳过与嵌套块不重复、文件夹位置与
坏文件跳过及去重、包内不递归、行数封
顶保前部、命令行接受/坏文件/封顶/
usage、对话框过滤器与展开、桥接转
发；测试数据手写 DITA。目标与相关回
归、ruff、ADR 索引/分层/动态执行结
果见提交信息。本阶段无可见界面变化
（过滤器后缀列表除外），无截图。
