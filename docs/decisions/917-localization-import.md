# ADR-917: .resx/.strings/.arb/.ftl/.mo 本地化翻译抽文案导入

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增本地化
> 翻译展开单点 + cli_args/bridge 承接面。无新
> 界面文字（R2）：覆盖层角标/预览队列/对话
> 框全部复用既有口径，文本对话框过滤器加本
> 地化翻译后缀。

## 盘点结论

导入线已认文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页·rtf/pdf/字幕/歌词/表
格/邮件/fb2/网页存档/笔记本/大纲/gettext
（.po/.pot）/文献库/日历名片/标记文本/剧
本/MIDI/OFD/MOBI/XLIFF·TMX/RSS·Atom·RDF
订阅源/.enex 笔记导出/XPS/Anki 卡组/旧版
Office/.msg/.webarchive/Visio 绘图/draw.io·
Excalidraw·SVG 图表/.dxf CAD 图纸/.kml·
.kmz·.gpx 地理标注/.m3u·.m3u8·.pls·.cue·
.xspf·.asx 播放列表/.musicxml·.mxl·.mscz·
.mscx 乐谱，唯独其余本地化翻译格式全路不
认——本轮探针实证 .resx/.strings/.arb/.ftl/
.mo 合法五类文件顶层分类均回 []。.resx 是
.NET 资源表、.strings 是 Apple 本地化、
.arb 是 Flutter 本地化、.ftl 是 Mozilla
Fluent、.mo 是 gettext 编译目录，界面文案
与译文只能在原工具里逐条复制，改扩展名当
txt 又会把键名、元数据与二进制表一起打。
五者都是 XML/plist/JSON/纯文本/定长表容
器，stdlib ElementTree/plistlib/有界 JSON/
手写有界解析零依赖即可抽，不新增依赖。只
读本地文件；Qt Linguist .ts 与 MPEG-TS/
TypeScript 撞后缀、.qm 编译目录无公开稳定
口径，均不认。

## 决策

- **新增本地化翻译展开单点**：
  LOCALIZATION_SUFFIXES 五后缀走
  _expand_localization，文案抽成单个纯文
  本 .txt 落缓存 typetype-import-
  localization（同 64MiB 封顶/7 天自
  清），kind 恒为 text 进同一分组封顶
  （20）与预览队列，下游零改动。
- **键名口径**：标识符形键名（hello_
  world/app.title）是代码标识不进正文；
  键本身是原文句（.strings 常见）才与译
  文成对进、原文在前，同 gettext 口径；
  键值相同只进一份。全文逐行去重保首
  现，句内换行逐行出。
- **.resx 只认 root**：只取直属 data 的
  value；带 type/mimetype 的二进制/序列
  化资源（base64）、resheader、metadata、
  comment 与 >> 设计器元数据不进。
  ENTITY 声明拒绝同大纲 XML 单点。
- **.strings 两形**：二进制/XML plist 走
  plistlib 只认顶层 dict 字符串值；旧式
  文本走 "键" = "值"; 扫描（注释跳过、
  转义与 \Uxxxx 还原、裸词键值同认）。
  编码走 decode_local_text（常见 UTF-16
  带 BOM）。无键值对不冒充。
- **.arb 只认带 @ 元数据**：@@locale 或
  @键描述在场才认（普通 JSON 不冒充）；
  不带 @ 的字符串值是文案，@ 描述/占位
  符元数据不进，ICU 占位符 {name} 照
  留。JSON 走 bounded_json_loads 有界单
  点。
- **.ftl 消息与属性**：消息、属性
  （.attr）、术语（-term）的值照进，#
  注释不进、缩进续行并回当前值；
  placeable（变量/术语/消息引用/函数调
  用）不进正文、字符串字面量 placeable
  留字面文字，select 表达式逐变体展开
  并与前后文拼成完整句（收尾 } 在第 0
  列按花括号平衡续行）。无消息条目不冒
  充。
- **.mo 只认魔数**：大小端两形都认，表
  偏移逐项校验、越界条目跳过；文件头条
  目不进、msgctxt 上下文剥掉、复数形逐
  形进、未译只进原文，同 .po 口径。编
  码按文件头 charset 声明解（gbk 按
  gb18030），缺失/解不动回落 utf-8 替换
  解。
- **封顶与承接面**：带文案条目 10 万/抽
  出文字 1600 万字符封顶（同 gettext 口
  径，超限只取前部）；只有键名/元数据/
  二进制资源的回 []。顶层四路（拖放/粘
  贴/命令行/转发）+ 文本对话框过滤器 +
  文件夹成员全认，命令行至多 20 个、坏
  文件明说退出 2、usage 同步；包内嵌套
  不递归（zip 里的 .resx 不展开，同其余
  格式）。

## 验证

- 新增守卫（.resx 文案与二进制/元数据
  跳过、.strings 原文译文成对与标识符键
  跳过/转义/plist 两形、.arb 文案与 @ 元
  数据跳过/普通 JSON 不冒充、.ftl 消息
  属性/select 变体/placeable、.mo 原文译
  文/上下文/复数/大端、条目数封顶、只有
  键名/根不对账/纯文本/坏魔数回空与不
  存在回空、大写后缀、文件夹成员位置与
  坏文件跳过、文件夹+同文件去重、包内
  不递归、命令行接受/坏文件/封顶、对话
  框过滤器与展开、桥接转发）。
- 目标+相关回归、ruff check/format 全仓、
  ADR 索引/分层/动态执行、全量分片与
  ui_probe 结果见提交信息。本阶段无可见
  界面变化，无截图。
