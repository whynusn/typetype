# ADR-920: 视频内嵌字幕抽文本导入

<!-- 状态: accepted | 决策日期: 2026-12-22 | 最后验证: 2026-12-22 -->

> 日期：2026-12-22 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增视
> 频展开单点 + cli_args/bridge 承接面。无新
> 界面文字（R2）：覆盖层角标/预览队列/对话
> 框全部复用既有口径，文本对话框过滤器加视
> 频后缀。

## 盘点结论

导入线已认文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页·rtf/pdf/外挂字幕/歌
词/表格/邮件/fb2/网页存档/笔记本/大纲/
gettext/文献库/日历名片/标记文本/剧本/
MIDI/OFD/MOBI/XLIFF·TMX/RSS·Atom·RDF
订阅源/.enex 笔记导出/XPS/Anki 卡组/旧版
Office/.msg/.webarchive/Visio 绘图/draw.io·
Excalidraw·SVG 图表/.dxf CAD 图纸/.kml·
.kmz·.gpx 地理标注/.m3u·.m3u8·.pls·.cue·
.xspf·.asx 播放列表/.musicxml·.mxl·.mscz·
.mscx 乐谱/.resx·.strings·.arb·.ftl·.mo
本地化翻译/.ps·.eps·.epsf PostScript 与音
频内嵌歌词，唯独视频文件本身全路不认——
本轮探针实证 .mp4/.m4v/.mov/.mkv/.webm/
.avi/.wmv/.asf/.flv/.f4v/.3gp/.ogv/.mpg/
.mpeg/.vob/.m2ts/.rm/.rmvb 合法文件顶层分
类均回 []。电影台词大量内嵌在视频容器的
文本字幕轨里（MP4 tx3g、MKV S_TEXT），片
在手边却只能在播放器里逐句复制。各容器结
构都是有界的（原子/EBML 元素/块表/标签
头），stdlib 手写 seek 解析零依赖即可抽，
不新增依赖。只读本地文件、不联网抓字幕
（零服务器铁律）；音视频数据从不读入。

## 决策

- **新增视频展开单点**：VIDEO_SUFFIXES
  十四后缀（.mp4/.m4v/.mov/.qt/.mkv/
  .webm/.avi/.divx/.wmv/.asf/.flv/.f4v/
  .3gp/.3g2）走 _expand_video，字幕抽
  成单个纯文本 .txt 落缓存
  typetype-import-video（7 天自清），
  kind 恒为 text 进同一分组封顶（20）
  与预览队列，下游零改动。
- **只 seek 走容器结构**：与音频同口径，
  视频常数 GiB——整文件大小不设限，单
  个结构区封顶 16/32MiB、单条字幕
  256KiB、抽出文字 1600 万字、条目
  10 万、扫描块/标签 100 万。MP4 mdat、
  MKV 非字幕块、AVI 音视频块、FLV 音
  视频标签一律按尺寸 seek 跳过不读入。
- **各容器口径**：MP4/MOV 家族（seek
  走顶层原子只读 moov，字幕轨样本表由
  stsc/stco/co64/stsz 拼出逐样本 seek
  读；tx3g/text/sbtl/subt 长度前缀文本
  UTF-8/UTF-16、stpp TTML、wvtt 的
  vttc/payl；碎片 MP4 认 moof/tfhd/trun
  带 data-offset 的样本；ilst 片名与
  Nero chpl 章节、©lyr/desc 兜底；
  c608/c708 闭路字幕二进制不抽）；
  MKV/WebM（EBML 两趟：先收 Tracks/
  Info/Chapters/Tags 与 Cluster 位置，
  再扫 Cluster 字幕块；S_TEXT/UTF8、
  ASCII、ASS/SSA 按 CodecPrivate 的
  Format 定 Text 列、WEBVTT；Xiph/
  fixed/EBML 三形 lacing；按
  Cluster 时间戳+块时间码排序；章节
  ChapString、Tags TITLE/DESCRIPTION
  兜底；PGS/VobSub 位图轨不抽）；
  AVI/DivX（RIFF/LIST 块表 seek，txts
  文本流的 ##tx/##st 块、rec 嵌套、
  GBK 解码，LIST INFO 的 INAM/ICMT）；
  FLV（标签头 seek，脚本标签 AMF0 的
  onTextData/onCaption 字幕、
  onMetaData 片名简介、onCuePoint 章
  节）；WMV/ASF（头对象脚本命令的
  CAPTION 按时间排序，内容描述与
  WM/Lyrics 兜底；顺带给音频口径补上
  内容描述 Description 字段作简介）。
- **正文口径**：字幕优先，章节标题、简
  介兜底；片名作首行。多条字幕轨只选
  一条不拼凑（非强制默认轨优先，其次
  台词字数最多——强制轨多是招牌字幕，
  双语轨拼凑会逐句重复）；相邻重复 cue
  只留一条，ASS 特效码/HTML 标签同外
  挂字幕口径剥净。只有片名、没有字幕/
  章节/简介时回空不冒充，坏文件/不存在
  同走空包承接。
- **承接面同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件夹内
  成员都认；命令行至多 20 个、坏文件明
  说退出 2、usage 同步；压缩包内视频同
  嵌套容器先例不递归。
- **不认的**：位图字幕（PGS/VobSub/DVB/
  XSUB）、.mpg/.mpeg/.vob/.m2ts/.mts
  （DVB/图文电视字幕无文本轨）、.rm/
  .rmvb 专有容器、.ogv 的 Kate 字幕、
  .ts（与 Qt Linguist/TypeScript 撞后
  缀，ADR-917 既定）；不联网抓字幕、
  不写标签回视频文件。

## 验证

新增 17 则守卫（MP4 tx3g 片名首行/空样
本/重复 cue、stpp 与 wvtt 样本、碎片
trun、只有片名与 c608 回空、MKV ASS 排
序与强制轨让位、WebM lacing 与 PGS 章节
兜底、AVI txts GBK 与 INFO、FLV 脚本字
幕、WMV CAPTION 排序、ASF 简介兜底与只
有片名回空、大写后缀、文件夹位置与去重、
包内不递归、命令行接受/坏文件/封顶、对话
框过滤器与展开、桥接转发），目标与相关回
归、ruff、ADR 索引/分层/动态执行、全量
分片与基线比对结果见提交信息。本阶段无可
见界面变化（过滤器后缀列表除外），无截图。
