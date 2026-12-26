# ADR-916: .musicxml/.mxl/.mscz/.mscx 乐谱抽歌词与谱面文字导入

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增乐谱
> 展开单点 + cli_args/bridge 承接面。无新界
> 面文字（R2）：覆盖层角标/预览队列/对话
> 框全部复用既有口径，文本对话框过滤器加
> 乐谱后缀。

## 盘点结论

导入线已认文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页·rtf/pdf/字幕/歌词/表
格/邮件/fb2/网页存档/笔记本/大纲/gettext/
文献库/日历名片/标记文本/剧本/MIDI/OFD/
MOBI/XLIFF·TMX/RSS·Atom·RDF 订阅源/.enex
笔记导出/XPS/Anki 卡组/旧版 Office/.msg/
.webarchive/Visio 绘图/draw.io·Excalidraw·
SVG 图表/.dxf CAD 图纸/.kml·.kmz·.gpx 地
理标注/.m3u·.m3u8·.pls·.cue·.xspf·.asx
播放列表，唯独乐谱 .musicxml/.mxl/.mscz/
.mscx 全路不认——本轮探针实证合法四类文件
顶层分类均回 []。MusicXML 是打谱软件之间
的交换格式（Finale/Sibelius/MuseScore/
Dorico 均可导出），.mscz/.mscx 是
MuseScore 原生谱面，歌词、标题、演奏指示
只能在打谱软件里逐音节复制，改扩展名当
txt 又会把 XML 标签与排版参数一起打。四者
都是 XML/zip 容器，stdlib zipfile/
ElementTree 零依赖即可抽，不新增依赖。只
读本地文件；Sibelius .sib、Finale .musx、
Dorico .dorico 专有二进制不认、不引入新依
赖。

## 决策

- **新增乐谱展开单点**：SCORE_SUFFIXES 四
  后缀走 _expand_score，歌词与谱面文字抽
  成单个纯文本 .txt 落缓存 typetype-
  import-score（同 64MiB 封顶/7 天自
  清），kind 恒为 text 进同一分组封顶
  （20）与预览队列，下游零改动。.mxl/
  .mscz 按 META-INF/container.xml 的
  rootfile 认主乐谱成员，指认失败回落自
  然序首个乐谱成员；隐藏段/__MACOSX/加
  密/超限成员不读，图片音频成员从不打
  开。
- **MusicXML 只认根**：score-partwise 与
  score-timewise 两形都认（改扩展名的
  XML 不冒充）。段首取 work-title/
  movement-title/creator/credit-words
  （页码类纯数字不进、重复只出一次）；
  谱面文字取 direction 的 words/
  rehearsal（跨声部重复只出一次）；歌词
  按声部与段号（lyric number）分段、一
  小节一行，多声部有歌词时声部名作段
  首。和弦符号/力度/指法/排版不进。
- **MuseScore 只认主 Score**：museScore
  根下首个 Score 为准，Excerpt 分谱副本
  与 lastMeasure 整棵不进（免得歌词重
  复）。段首取 metaTag 曲名/乐章/作曲/
  编曲/作词/译配（版权与来源是文件元数
  据不进）；谱面文字取框架/谱表/系统文
  本与排练/速度/跳转/标记文字（带格式
  的 HTML 形剥标签按行保留，与段首重复
  的标题不进）；歌词按谱表与段号（Lyrics
  verse）分段、一小节一行，多谱表有歌
  词时声部名（Part longName）作段首。和
  弦符号/力度/指法/跳房子与 Spanner 副
  本不进。
- **歌词拼词口径**：音节按 syllabic 拼
  词，begin/middle 与下一音节连写不加连
  字符（打的是词本身），single/end 后是
  词界——两侧都是 ASCII 字母数字才补空
  格，中文逐字连写不插空格。MusicXML 省
  音形（text+elision+text）按文件序拼、
  连写看末个 syllabic；纯下划线/连字符
  的拖腔占位不冒充歌词。
- **封顶与承接面**：带文字条目（歌词音节
  +谱面文字）10 万/抽出文字 1600 万字符
  封顶（同播放列表口径，超限只取前
  部）；只有标题/作者、没有歌词也没有谱
  面文字的回 []。ENTITY 声明拒绝、编码
  声明回落同大纲 XML 单点，外部 DTD 从
  不抓取。顶层四路（拖放/粘贴/命令行/转
  发）+ 文本对话框过滤器 + 文件夹成员全
  认，命令行至多 20 个、坏文件明说退出
  2、usage 同步；包内嵌套不递归（zip 里
  的 .musicxml 不展开，同其余格式）。

## 验证

- 新增 19 则守卫（MusicXML 段首/谱面文
  字/多段歌词与拼词、省音与拖腔占位、
  timewise 与多声部段首、排练标记去重、
  .mxl container 指认与回落、MuseScore
  段首/谱面文字/多段歌词、HTML 形文本与
  谱表文本、MuseScore 多谱表段首、.mscz
  container 指认、条目数封顶、只有标题/
  根不对账/纯文本/ENTITY/坏 zip/无乐谱
  成员回空与不存在回空、大写后缀、文件
  夹成员位置与坏文件跳过、文件夹+同文件
  去重、包内不递归、命令行接受/坏文件/
  封顶、对话框过滤器与展开、桥接转发）。
- 目标+相关回归、ruff check/format 全仓、
  ADR 索引/分层/动态执行、全量分片与
  ui_probe 结果见提交信息。本阶段无可见
  界面变化，无截图。
