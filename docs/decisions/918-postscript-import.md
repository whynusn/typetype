# ADR-918: .ps/.eps/.epsf PostScript 抽正文导入

<!-- 状态: accepted | 决策日期: 2026-12-22 | 最后验证: 2026-12-22 -->

> 日期：2026-12-22 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> PostScript 展开单点 + cli_args/bridge 承
> 接面。无新界面文字（R2）：覆盖层角标/预
> 览队列/对话框全部复用既有口径，文本对
> 话框过滤器加 PostScript 后缀。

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
.mscx 乐谱/.resx·.strings·.arb·.ftl·.mo
本地化翻译，唯独 PostScript 全路不认——
本轮探针实证 .ps/.eps/.epsf 合法三类文件
顶层分类均回 []。.ps 是学术论文与打印存
档的经典版式格式、.eps/.epsf 是矢量图形
交换格式（图内标签文字），只能在阅读器
里逐段复制，改扩展名当 txt 又会把字体程
序、图片数据与操作符一起打。PostScript
是纯文本分词容器，stdlib 手写有界分词零
依赖即可抽，不新增依赖。只读本地文件、
绝不执行（PostScript 是图灵完备语言，执
行等于跑任意代码）；文字已转曲线的文档
无 show 操作数，如实回空不猜。

## 决策

- **新增 PostScript 展开单点**：
  POSTSCRIPT_SUFFIXES 三后缀走
  _expand_postscript，正文抽成单个纯文
  本 .txt 落缓存 typetype-import-
  postscript（同 64MiB 封顶/7 天自
  清），kind 恒为 text 进同一分组封顶
  （20）与预览队列，下游零改动。
- **只认 %!PS 头**：改扩展名的纯文本不
  冒充；DOS EPS 二进制预览头（C5D0D3C6）
  按头内偏移/长度取 PostScript 段，TIFF/
  WMF 预览图从不读，偏移越界回空。
- **只抽 show 操作数**：show/Tj/TJ/'/"/
  ashow/widthshow/awidthshow/xshow/
  yshow/xyshow/kshow 的字符串（或 TJ 数
  组）操作数与 glyphshow 字形名进正文；
  未显示的字符串（字体名、字典键、过程
  定义内字面串）不进。/s {show} def 形
  别名过程与 /msg (文) def 字符串变量
  在调用处抽实参（dvips 形）。
- **行界与词距**：T*/'/"、Td/TD 纵移、
  Tm、BT/ET、moveto 纵移、showpage 给
  行界；TJ 调整 ≤ -250（千分之一 em 大
  间距）补空格，小调整是字距微调不补。
  正文逐行保序不去重（文档口径）。
- **串三形与解码**：字面串（嵌套括号、
  转义、八进制、续行）、十六进制串、
  ASCII85 串都认；解码顺序纯 ASCII →
  UTF-16 BOM → UTF-16BE 无 BOM（CID
  UniGB-UCS2 形）→ UTF-8 → GB18030
  （中文 PS 字面串）→ cp1252（WinAnsi）；
  控制字符占比过高视为子集字体字形码，
  不冒充正文。
- **标题作首行**：DSC %%Title 与 pdfmark
  DOCINFO 的 Title/Author 作首行；只有
  标题没有正文回 [] 不冒充。
- **绝不执行、二进制整段跳**：%%Begin
  Binary/Data/Font/Preview 段、eexec 加
  密段、内联图片 ID…EI、RD/-| 二进制
  段整段跳过，其中偶然的括号/Tj 不得冒
  充正文。
- **封顶与承接面**：show 10 万次/抽出
  文字 1600 万字符/token 400 万封顶（同
  本地化条目口径，超限只取前部）；无
  show 正文的回 []。顶层四路（拖放/粘
  贴/命令行/转发）+ 文本对话框过滤器 +
  文件夹成员全认，命令行至多 20 个、坏
  文件明说退出 2、usage 同步；包内嵌套
  不递归（zip 里的 .ps 不展开，同其余
  格式）。

## 验证

- 新增守卫（Tj/TJ 词距与行界、'/" 换行
  显示、字面串转义/嵌套括号/八进制、
  十六进制与 ASCII85 串、UTF-16BE 与
  GBK 中文、DSC 标题与 pdfmark 作者、
  别名过程与字符串变量、DOS EPS 预览
  头、字体/数据/eexec/内联图片段不进与
  未显示串不进、moveto 行界、glyphshow、
  show 次数封顶、纯文本冒充/只有标题/
  只有图形/不存在回空、大写后缀、文件
  夹成员位置与坏文件跳过、文件夹+同文
  件去重、包内不递归、命令行接受/坏文
  件/封顶、对话框过滤器与展开、桥接转
  发）。
- 目标+相关回归、ruff check/format 全仓、
  ADR 索引/分层/动态执行、全量分片与
  ui_probe 结果见提交信息。本阶段无可见
  界面变化，无截图。
