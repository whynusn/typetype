# ADR-944: JATS 期刊论文 .nxml 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand JATS
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加
> .nxml 后缀。

## 盘点结论

导入线已认压缩包/电子书/办公/字幕/邮
件/数据库/结构化/平台条目/安装包/ISO/
Cabinet/XAR/7z/ar·cpio/.Z·LZMA/MDict
词典（ADR-936）/StarDict 词典
（ADR-937）/DSL 词典（ADR-938）/
dictd 词典（ADR-939）/XDXF 词典
（ADR-940）/TBX 术语库（ADR-941）/
TEI 学术文本（ADR-942）/DITA 技术文
档（ADR-943）等，唯 JATS 期刊论文全
路不认——NISO JATS 是期刊论文交换标
准（PubMed Central 全文库通用，
article 前置元数据/正文/后置三段，
BITS 书形 book 同构），正文正是跟打
素材，却只能在编辑器里逐段复制。本轮
探针实证 .nxml 顶层分类回 []。
DocBook .dbk/AbiWord .abw/GraphML/
GEDCOM 同为未认，本轮不选。格式是单
个 XML 文件，stdlib ElementTree 有
界解析即可展开，不新增依赖。只读本地
文件、不联网（零服务器铁律）。

## 决策

- **认的形**：.nxml 单文件（后缀大小
  写两形，判定一律
  name.lower().endswith）。根元素是
  article 或 book（BITS），其余整份
  拒绝；带 ENTITY 声明拒绝防实体膨
  胀（同大纲口径）；编码声明 expat
  不认识（如 GBK）时回落网页解码单
  点（同大纲口径）。命名空间形同认，
  标签一律取 local 名。.xml 仍走结
  构化口径，不在此列。
- **正文口径**：front 只取
  article-title/book-title（及
  book-part 的 title）作卷首行与
  abstract/trans-abstract 摘要块，
  journal-meta、contrib-group、
  aff、history、permissions、
  kwd-group 等期刊作者元数据不进正
  文。正文按 body/back 文档序走块
  元素（sec title/p/list-item/
  label/term/def/mixed-citation
  等各成一行，表格 tr 的 td/th 以
  制表符连、格内段落空格连，
  preformat/code 保行），
  sub-article/response 附属篇同
  口径续走、其题名作行。fn 脚注、
  graphic/media 图与媒体、tex-
  math/MathML 公式源、inline-
  formula/disp-formula、
  supplementary-material 附件说
  明、related-article 跳过；
  xref/ext-link 只留链文不带
  href；汉字间折行空格去掉，作者空
  格（汉字与英文间）保留。块序保真
  不去重。只有题名/标题没有正文段
  落不认（同 DITA）；空块跳过不拖垮
  整份，嵌套块不重复计数。
- **有界**：entered 同步判定只取封顶
  前部；行 10 万、字数 1600 万、扫描
  64MiB 全封顶（同 DITA 口径）。XML
  整份解析，超封顶整份拒绝不猜（同
  DITA 口径，截断的 XML 无从解析）；
  缓存 typetype-import-jats 同口径。
- **全路同口径**：顶层拖放/粘贴/命令行/
  转发、文本对话框过滤器、文件夹内成
  员都认；命令行至多 20 个、坏文件明
  说退出 2、usage 同步；压缩包内
  .nxml 是嵌套容器不递归（同 .dita
  先例，不进包内成员口径）。
- **不认的**：DocBook .dbk、AbiWord
  .abw、GraphML .graphml、GEDCOM
  .ged 等同为未认的 XML/文本格式，
  本轮不选、不引入新依赖；不写文字回
  JATS 文件，不跟随 graphic/media
  外链附件，不解析 DTD 外部实体。

## 验证

新增守卫覆盖 article 题名/摘要/块序/
元数据与脚注公式跳过、表格/fig 图注/
引用/术语表/preformat/附件跳过、
book 书形与 sub-article 附属篇、大
写后缀与 GBK 编码声明回落、根不对/
坏 XML/ENTITY 声明不认、只有题名/
只有元数据/只有标题/空文件不认、空
块跳过与嵌套块不重复、文件夹位置与
坏文件跳过及去重、包内不递归、行数封
顶保前部、命令行接受/坏文件/封顶/
usage、对话框过滤器与展开、桥接转
发、摘要变体与 element-citation、
命名空间链接与 MathML 跳过；测试数
据手写 JATS。目标与相关回归、ruff、
ADR 索引/分层/动态执行结果见提交信
息。本阶段无可见界面变化（过滤器后缀
列表除外），无截图。
