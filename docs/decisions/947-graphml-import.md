# ADR-947: GraphML 图 .graphml 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand GraphML
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加
> .graphml 后缀。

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
（ADR-944）/DocBook 文档（ADR-945）/
AbiWord 文档（ADR-946）等，唯 GraphML
图全路不认——GraphML 是图交换标准格
式（graphml 根、key 声明属性、graph
里 node/edge 以 data 载标签，yEd、
Gephi、NetworkX 都读写），知识图谱/
概念图的节点与边标签正是跟打素材，却
只能在图编辑器里逐个复制。本轮探针实
证 .graphml 顶层分类回 []。.xml 已走
结构化口径（ADR-926），与其它 XML 导
入冲突，故只认专用扩展名 .graphml。
GEDCOM 同为未认，本轮不选。格式是单
个 XML 文件，stdlib ElementTree 有界
解析即可展开，不新增依赖。只读本地文
件、不联网（零服务器铁律）。

## 决策

- **认的形**：.graphml 单文件（后缀大
  小写两形，判定一律
  name.lower().endswith）。根元素是
  graphml，其余整份拒绝；带 ENTITY
  声明拒绝防实体膨胀（同大纲口径）；
  编码声明 expat 不认识（如 GBK）时
  回落网页解码单点（同大纲口径）。
  .xml 仍走结构化口径，不在此列。
- **正文口径**：key 声明把 data 的
  key 映射到 attr.name——图级
  title/name/label/text 作卷首行，
  节点 label/name/title/text 各成一
  行、description/comment/note/desc
  随节点行之后，边拼两端节点标签的
  关系行（源 → 目标：边标签；无边标
  签只拼两端，端点无标签时只留边标
  签），hyperedge 端点标签顿号连；
  yEd 的 y:NodeLabel/y:EdgeLabel 同
  认（图形 key 无 attr.name 也认，
  坐标/尺寸不进正文）；嵌套图（node
  里的 graph）按文档序走。数值/布尔
  类型属性、颜色等非文本属性、未声
  明 key 的 data、locator 外链不进
  正文；key 的 default 值在元素缺该
  类 data 时作回落，有现值时不叠加。
  汉字间折行空格去掉，作者空格（汉
  字与英文间）保留（复用 DocBook 清
  洗单点）。文档序保真不去重。只有图
  题没有节点/边标签不认（同
  AbiWord）；无标签节点跳过不拖垮整
  份。
- **有界**：entered 同步判定只取封顶
  前部；行 10 万、字数 1600 万、扫描
  64MiB 全封顶（同 AbiWord 口径）。
  XML 整份解析，超封顶整份拒绝不猜
  （截断的 XML 无从解析）；缓存
  typetype-import-graphml 同口径。
- **全路同口径**：顶层拖放/粘贴/命令行/
  转发、文本对话框过滤器、文件夹内成
  员都认；命令行至多 20 个、坏文件明
  说退出 2、usage 同步；压缩包内
  .graphml 是嵌套容器不递归（同 .abw
  先例，不进包内成员口径）。
- **不认的**：GEDCOM .ged 等同为未认
  的格式，本轮不选、不引入新依赖；不
  写标签回 GraphML 文件，不跟随
  locator 外链，不解析 DTD 外部实体。

## 验证

新增守卫覆盖图题/节点/边关系行/非文
本属性跳过、yEd 标签与几何跳过、节点
与边备注、嵌套图与 hyperedge、
default 回落与现值优先、大写后缀与
GBK 编码声明回落、根不对/坏
XML/ENTITY 声明不认、只有图题/无标
签/空文件不认、边变体与同名标签保
留、文件夹位置与坏文件跳过及去重、包
内不递归、行数封顶保前部、命令行接
受/坏文件/封顶/usage、对话框过滤器
与展开、桥接转发、汉字折行空格与未声
明 key 跳过；测试数据手写 GraphML。
目标与相关回归、ruff、ADR 索引/分层/
动态执行结果见提交信息。本阶段无可见
界面变化（过滤器后缀列表除外），无截
图。
