# ADR-951: GML 地理标记 .gml 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand GML
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加
> .gml 后缀。

## 盘点结论

导入线已认压缩包/电子书/办公/字
幕/邮件/数据库/结构化/平台条目/安装包/
ISO/Cabinet/XAR/7z/ar·cpio/.Z·LZMA/
MDict/StarDict/DSL/dictd/XDXF/TBX/
TEI/DITA/JATS/DocBook/AbiWord/
GraphML/GEDCOM/GeoJSON/OSM 等，地理
线认了 KML/KMZ/GPX（ADR-914）、
GeoJSON/TopoJSON（ADR-949）与 OSM
（ADR-950），唯 GML 地理标记全路不
认——.gml 是 OGC 地理标记交换格式
（gml/wfs/ogr FeatureCollection 以
featureMember/featureMembers/member
包要素，要素以 gml:name/
gml:description 与应用 schema 属性
元素载地名说明、几何元素载坐标，
QGIS/GDAL/开放数据门户都导出），地名
与说明正是跟打素材，却只能在 GIS 软
件里逐个复制。本轮探针实证 .gml 顶层
分类回 []。格式是单个 XML 文本文件，
XML 解析抽取即可展开，不新增依赖。只
读本地文件、不联网（零服务器铁律）。

## 决策

- **认的形**：.gml 单文件（后缀大小
  写两形，判定一律
  name.lower().endswith）。只认
  FeatureCollection/成员容器
  （featureMember/featureMembers/
  member）根与单个要素形根（根或直
  属子/孙元素在 GML/WFS/GDAL 命名
  空间，或根带 gml:id/fid 要素编号
  属性），改扩展名的普通 XML 整份
  拒绝（同 OSM 根判定）；坏 XML 整
  份拒绝，ENTITY 声明拒绝防实体膨
  胀。
- **正文口径**：集合 name/
  description 作集合题名先行，要素
  按文档序；同一要素内 name 先行、
  其余名称元素（title/label/
  official_name/alt_name/
  short_name/loc_name/old_name/
  int_name/nat_name/reg_name 与
  name_*/*_name 各形名称）随后、说
  明元素（description/desc/
  comment/notes/note/remark/
  remarks）再后（HTML 说明走网页
  抽取器、链接地址与图片不进，纯文
  本说明按行保留），其余人读属性元
  素按文档序写「名：值」行——含汉
  字/假名/谚文的值、人读键
  （operator/brand/cuisine/
  religion/denomination/
  artist_name/architect/
  manufacturer/network/from/to/
  via/destination 与 city/province/
  district/county/town/village/
  country/address/street/road/
  building/owner/manager）的值、含
  空格的字母值进，复合属性按
  「名.子名」有界展开；identifier
  为人读文字时写「identifier：值」，
  同一要素内同名不重复，跨要素同名
  保留。坐标/几何子树（pos/posList/
  coordinates/Point/LineString/
  Polygon/boundedBy 等几何形与任
  意命名的几何属性元素）、机器 id
  （gml:id/fid/gid/objectid 与机器
  码 identifier）、分类代码值
  （type=park 一类单英文词）、样式
  键（同 GeoJSON）、机器/编辑元数
  据键（source*/created_by/import*/
  ref*/wikidata/wikipedia*/
  website/url/contact:*/phone/
  email/image/mapillary/
  check_date*/survey*/fixme*/
  todo*/opening_hours）、敏感键、
  纯 URL/UUID/纯数值/纯日期值不进
  正文。汉字间折行空格去掉，作者空
  格（汉字与英文间）保留（复用
  DocBook 清洗单点）。只有几何或只
  有集合题名没有要素文字不认（同
  GeoJSON/OSM）。
- **编码**：XML 解析走大纲 XML 单点
  _parse_outline_xml（ENTITY 拒绝、
  GBK 编码声明回落按声明解）。
- **有界**：entered 同步判定只取封顶
  前部；行 10 万、字数 1600 万、扫
  描 64MiB、元素扫描 40 万全封顶
  （同 OSM 口径）。缓存
  typetype-import-gml 同口径。
- **全路同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件夹
  内成员都认；命令行至多 20 个、坏
  文件明说退出 2、usage 同步；压缩
  包内 .gml 是嵌套容器不递归（同
  .osm 先例，不进包内成员口径）。
- **不认的**：不写回 GML 文件，不跟
  随属性里的外链，不解析 .xml 改名
  冒充（.xml 已走结构化口径
  ADR-926），.gml.gz 等压缩形不
  认，不引入新依赖。

## 验证

新增守卫覆盖集合题名与要素顺序、
WFS member 几何/机器 id/HTML 说
明、名称变体与说明备注及人读属性
保留与分类代码/URL/数值跳过、
featureMembers 与直接挂要素、单个
要素根、嵌套属性与任意命名几何包
裹、大写后缀与 GBK 回落、根不符与
垃圾文本及 ENTITY 不认、只有几何/
只有集合题名不认、文件夹位置与坏
文件跳过及去重、包内不递归、行数
封顶保前部、命令行接受/坏文件/封
顶/usage、对话框过滤器与展开、桥
接转发、汉字折行空格与同名保留；
测试数据手写 GML。目标与相关回
归、ruff、ADR 索引/分层/动态执行
结果见提交信息。本阶段无可见界面
变化（过滤器后缀列表除外），无截
图。
