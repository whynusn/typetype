# ADR-946: AbiWord 文档 .abw/.zabw 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand AbiWord
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加
> .abw/.zabw 后缀。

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
（ADR-944）/DocBook 文档（ADR-945）
等，唯 AbiWord 文档全路不认——AbiWord
是开源字处理器，其原生格式 .abw 是
XML（abiword 根、metadata 元数据、
section 里的 p 段落与 c 字符运行），
.zabw 是同一 XML 的 gzip 压缩形，正
文正是跟打素材，却只能在编辑器里逐段
复制。本轮探针实证 .abw 顶层分类回
[]。.xml 已走结构化口径（ADR-926），
与其它 XML 导入冲突，故只认专用扩展
名 .abw/.zabw。GraphML/GEDCOM 同为未
认，本轮不选。格式是单个 XML 文件
（.zabw 先 gzip 解压），stdlib
ElementTree 有界解析即可展开，不新增
依赖。只读本地文件、不联网（零服务器
铁律）。

## 决策

- **认的形**：.abw/.zabw 单文件（后缀
  大小写两形，判定一律
  name.lower().endswith）。根元素是
  abiword，其余整份拒绝；带 ENTITY
  声明拒绝防实体膨胀（同大纲口径）；
  编码声明 expat 不认识（如 GBK）时
  回落网页解码单点（同大纲口径）。
  .zabw 先 gzip 有界解压，解出超扫描
  封顶整份拒绝防解压膨胀。.xml 仍走
  结构化口径，不在此列。
- **正文口径**：metadata 只取
  dc.title 作卷首行，dc.creator 等
  作者元数据不进正文；styles/lists/
  pagesize/data（图片 base64）/
  history 不进正文。正文按文档序走
  section 里的 p 段落各成一行（c 字
  符运行与 a 链接只留文字不带 href，
  br 断行成多行），表格 table 的
  cell 按 props 的 top-attach 分
  行、行内格以制表符连、格内段落空格
  连，嵌套表同口径；footnote/
  endnote 脚注尾注、field 页码域、
  bookmark 书签、image/math 图与
  公式跳过；页眉页脚 section 不进正
  文；汉字间折行空格去掉，作者空格
  （汉字与英文间）保留（复用 DocBook
  清洗单点）。块序保真不去重。只有题
  名没有正文段落不认（同 DocBook）；
  空段落跳过不拖垮整份。
- **有界**：entered 同步判定只取封顶
  前部；行 10 万、字数 1600 万、扫描
  64MiB 全封顶（同 DocBook 口径）。
  XML 整份解析，超封顶整份拒绝不猜
  （截断的 XML 无从解析）；缓存
  typetype-import-abiword 同口径。
- **全路同口径**：顶层拖放/粘贴/命令行/
  转发、文本对话框过滤器、文件夹内成
  员都认；命令行至多 20 个、坏文件明
  说退出 2、usage 同步；压缩包内
  .abw 是嵌套容器不递归（同 .dbk 先
  例，不进包内成员口径）。
- **不认的**：GraphML .graphml、
  GEDCOM .ged 等同为未认的格式，本轮
  不选、不引入新依赖；不写文字回
  AbiWord 文件，不跟随 image 外链附
  件，不解析 DTD 外部实体。

## 验证

新增守卫覆盖题名/段落/字符运行/链接/
元数据与样式数据跳过、表格分行/嵌套
表/格内多段、脚注尾注/页码域/书签/图
跳过与页眉页脚、.zabw 压缩形与坏
gzip、大写后缀与 GBK 编码声明回落、
根不对/坏 XML/ENTITY 声明不认、只有
题名/只有元数据/空文件不认、空段落跳
过与 br 断行、文件夹位置与坏文件跳过
及去重、包内不递归、行数封顶保前部、
命令行接受/坏文件/封顶/usage、对话
框过滤器与展开、桥接转发、汉字折行空
格与直述段落；测试数据手写 AbiWord。
目标与相关回归、ruff、ADR 索引/分层/
动态执行结果见提交信息。本阶段无可见
界面变化（过滤器后缀列表除外），无截
图。
