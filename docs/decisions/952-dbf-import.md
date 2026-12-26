# ADR-952: DBF 属性表 .dbf 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand DBF
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加
> .dbf 后缀。

## 盘点结论

导入线已认压缩包/电子书/办公/字
幕/邮件/数据库/结构化/平台条目/安装包/
ISO/Cabinet/XAR/7z/ar·cpio/.Z·LZMA/
MDict/StarDict/DSL/dictd/XDXF/TBX/
TEI/DITA/JATS/DocBook/AbiWord/
GraphML/GEDCOM/GeoJSON/OSM/GML 等，
地理线认了 KML/KMZ/GPX（ADR-914）、
GeoJSON/TopoJSON（ADR-949）、OSM
（ADR-950）与 GML（ADR-951），唯 DBF
属性表全路不认——.dbf 是 dBASE 表格、
也是 Shapefile 的属性表（同名 .shp
几何旁的 .dbf 以定宽字段记录载地名
说明，QGIS/GDAL/开放数据门户都导
出），地名与说明正是跟打素材，却只
能在 GIS 软件里逐个复制。本轮探针实
证 .dbf 顶层分类回 []、命令行退出
2。格式是定宽记录二进制表，标准库
解析抽取即可展开，不新增依赖。只读
本地文件、不联网（零服务器铁律）。

## 决策

- **认的形**：.dbf 单文件（后缀大小
  写两形，判定一律
  name.lower().endswith）。表头版本
  字节须在已知 dBASE/FoxPro 集合
  （III/IV/V、Visual FoxPro 与带备
  注形），字段描述逐项校验（字段名
  ASCII 标识符形、类型字母在已知集
  合、长度非零）、0x0D 终止符在
  位、记录长度不小于字段总宽，任一
  不合整份拒绝（改扩展名的普通二进
  制不冒充）；字符字段长度扩展形
  （小数位字节作长度高字节）靠记录
  长度精确匹配区分；Visual FoxPro
  的 263 字节 backlink 填充照常跳
  过。已删记录（0x2A 标记）与标记
  不明的坏记录不进，截断的尾记录不
  读。
- **正文口径**：记录按表内序；同一
  记录内 NAME 先行、其余名称字段
  （title/label/official_n 与
  official_name/alt_name/
  short_name/loc_name/old_name/
  int_name/nat_name/reg_name 及
  name_*/*_name 各形，含 10 字符截
  断形）随后、说明字段
  （description/descriptio/
  descript/descr/desc/comment/
  notes/note/remark/remarks/
  inscription/inscriptio）再后
  （HTML 说明走网页抽取器、链接地
  址与图片不进，纯文本说明按行保
  留），其余人读字段按字段序写
  「名：值」行——含汉字/假名/谚文
  的值、人读字段（operator/brand/
  cuisine/religion/denomination/
  artist_name/architect/
  manufacturer/network/from/to/
  via/destination 与 city/province/
  district/county/town/village/
  country/address/street/road/
  building/owner/manager）的值、含
  空格的字母值进；同一记录内同名不
  重复，跨记录同名保留。非字符字段
  （数值/浮点/日期/逻辑/备注指
  针/整数/双精度/货币/日期时间与
  FoxPro 变长/二进制/通用/图片
  形）整字段不进，机器 id 与编码字
  段（fid/gid/oid/uid/id/objectid/
  featureid/code/typecode/
  classcode/adcode/gbcode 等）、分
  类代码值（type=park 一类单英文
  词）、样式字段（同 GeoJSON）、机
  器/编辑元数据字段（source*/
  created_by/import*/ref*/wikidata/
  wikipedia*/website/url/phone/
  email/image/mapillary/
  check_date*/survey*/fixme*/
  todo*/opening_hours）、敏感字段、
  纯 URL/UUID/纯数值/纯日期值不进
  正文。汉字间折行空格去掉，作者空
  格（汉字与英文间）保留（复用
  DocBook 清洗单点）。只有数值/分
  类字段没有名称说明不认（同
  GML）。
- **编码**：同名 .cpg/.CPG 声明优先
  （Shapefile 标准伴随文件，代码页
  号 936/65001 等与编码名 UTF-8/
  GBK 等只认白名单，不把文件内容当
  任意 codec 名透传）；无声明时全部
  字符字段能按 UTF-8 严格解且含多
  字节就按 UTF-8（QGIS 导出的
  UTF-8 表常带 ANSI 语言号，不让它
  把中文解成乱码）；再认表头语言驱
  动号（LDID，只登记确知映射：GBK/
  Big5/韩文/日文/泰文与常用西文代
  码页）；都没有时 GB18030 严格解、
  失败回落 cp1252。
- **有界**：entered 同步判定只取封顶
  前部；行 10 万、字数 1600 万、扫
  描 64MiB、记录扫描 40 万全封顶
  （同 GML 口径）。缓存
  typetype-import-dbf 同口径。
- **全路同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件夹
  内成员都认；命令行至多 20 个、坏
  文件明说退出 2、usage 同步；压缩
  包内 .dbf 是嵌套容器不递归（同
  .gml 先例，不进包内成员口径）。
- **不认的**：不写回 DBF 文件，不跟
  随字段里的外链，不读备注伴随文件
  （.dbt/.fpt 的备注正文不抽，备注
  字段只是指针）、不读同名 .shp 几
  何（几何不是文字），.dbf.gz 等压
  缩形不认，不引入新依赖。

## 验证

新增守卫覆盖记录顺序与字段分桶、已
删记录与数值/日期/逻辑/备注指针/机
器 id/编码/敏感字段跳过及 HTML 说
明、名称变体与截断形及说明备注和人
读字段保留与分类代码/URL/数值/日期
跳过、.cpg GBK 与大写后缀、语言驱
动号 GBK 与 UTF-8 优先于 ANSI 语言
号、无标记 GBK 回落、Visual
FoxPro backlink 与字符字段长度扩展
形、垃圾文本与错版本及坏表头不认、
只有数值分类不认、截断尾记录忽略、
文件夹位置与坏文件跳过及去重、包内
不递归、行数封顶保前部、命令行接
受/坏文件/封顶/usage、对话框过滤
器与展开、桥接转发、汉字折行空格与
同名保留；测试数据手写 DBF。目标与
相关回归、ruff、ADR 索引/分层/动态
执行结果见提交信息。本阶段无可见界
面变化（过滤器后缀列表除外），无截
图。
