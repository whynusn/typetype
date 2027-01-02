# ADR-945: DocBook 文档 .dbk 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand DocBook
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加
> .dbk 后缀。

## 盘点结论

导入线已认压缩包/电子书/办公/字幕/邮
件/数据库/结构化/平台条目/安装包/ISO/
Cabinet/XAR/7z/ar·cpio/.Z·LZMA/MDict
词典（ADR-936）/StarDict 词典
（ADR-937）/DSL 词典（ADR-938）/
dictd 词典（ADR-939）/XDXF 词典
（ADR-940）/TBX 术语库（ADR-941）/
TEI 学术文本（ADR-942）/DITA 技术文
档（ADR-943）/JATS 期刊论文
（ADR-944）等，唯 DocBook 文档全路不
认——DocBook 是 OASIS 技术文档/书籍标
记标准（DocBook 5 命名空间形与
DocBook 4 无命名空间形并存，
book/article/chapter/section 等根，
info 元数据 + 章节正文），正文正是跟
打素材，却只能在编辑器里逐段复制。本
轮探针实证 .dbk 顶层分类回 []。.xml
已走结构化口径（ADR-926，探针实证
DocBook 根的 .xml 进文本组走结构化抽
取），与其它 XML 导入冲突，故只认专
用扩展名 .dbk，不在此列抢 .xml。
AbiWord .abw/GraphML/GEDCOM 同为未
认，本轮不选。格式是单个 XML 文件，
stdlib ElementTree 有界解析即可展开，
不新增依赖。只读本地文件、不联网（零
服务器铁律）。

## 决策

- **认的形**：.dbk 单文件（后缀大小
  写两形，判定一律
  name.lower().endswith）。根元素是
  book/set/article/chapter/part/
  preface/appendix/section/sect1–5/
  simplesect/refentry/bibliography/
  glossary/index/dedication/
  colophon/acknowledgements 之一，
  其余整份拒绝；带 ENTITY 声明拒绝
  防实体膨胀（同大纲口径）；编码声明
  expat 不认识（如 GBK）时回落网页
  解码单点（同大纲口径）。DocBook 5
  命名空间（http://docbook.org/ns/
  docbook）与 DocBook 4 无命名空间
  同认，标签一律取 local 名。.xml
  仍走结构化口径，不在此列。
- **正文口径**：info（及 DocBook 4
  的 bookinfo/articleinfo 等 *info）
  只取 title/subtitle 作卷首行与
  abstract 摘要块，authorgroup/
  author/editor/copyright/
  keywordset/revhistory 等作者出版
  元数据不进正文。正文按文档序走块
  元素（title/para/simpara/
  listitem/term/member/bridgehead
  等各成一行，表格 row 的 entry
  （及 HTML 形 tr 的 td/th）以制表
  符连、格内段落空格连，
  programlisting/screen/
  literallayout/synopsis 保行，
  note/warning/caution/important/
  tip 提示框题名与段落同口径走），
  emphasis/literal/code 等内联只留
  文字；footnote 脚注、indexterm 索
  引词、remark 编者注、graphic/
  mediaobject 图与媒体、equation
  公式源、toc 目录跳过；link/ulink/
  xref 只留链文不带 href；汉字间折
  行空格去掉，作者空格（汉字与英文
  间）保留。块序保真不去重。只有题
  名/标题没有正文段落不认（同
  JATS）；空块跳过不拖垮整份，嵌套
  块不重复计数。
- **有界**：entered 同步判定只取封顶
  前部；行 10 万、字数 1600 万、扫描
  64MiB 全封顶（同 JATS 口径）。XML
  整份解析，超封顶整份拒绝不猜（同
  JATS 口径，截断的 XML 无从解析）；
  缓存 typetype-import-docbook 同口
  径。
- **全路同口径**：顶层拖放/粘贴/命令行/
  转发、文本对话框过滤器、文件夹内成
  员都认；命令行至多 20 个、坏文件明
  说退出 2、usage 同步；压缩包内
  .dbk 是嵌套容器不递归（同 .nxml
  先例，不进包内成员口径）。
- **不认的**：AbiWord .abw、GraphML
  .graphml、GEDCOM .ged 等同为未认
  的 XML/文本格式，本轮不选、不引入
  新依赖；不写文字回 DocBook 文件，
  不跟随 graphic/mediaobject 外链附
  件，不解析 DTD 外部实体，不展开
  xi:include 包含。

## 验证

新增守卫覆盖 book 题名/副题名/摘要/
块序/元数据与脚注索引跳过、表格/图
注/引用/术语表/保行块/公式跳过、
DocBook 4 无命名空间 article 与
procedure/qandaset、大写后缀与 GBK
编码声明回落、根不对/坏 XML/ENTITY
声明不认、只有题名/只有元数据/只有
标题/空文件不认、空块跳过与嵌套块不
重复、文件夹位置与坏文件跳过及去重、
包内不递归、行数封顶保前部、命令行接
受/坏文件/封顶/usage、对话框过滤器
与展开、桥接转发、refentry/术语表/
参考文献、section 根与提示框直述/
literal 内联/汉字折行空格；测试数据
手写 DocBook。目标与相关回归、ruff、
ADR 索引/分层/动态执行结果见提交信
息。本阶段无可见界面变化（过滤器后缀
列表除外），无截图。
