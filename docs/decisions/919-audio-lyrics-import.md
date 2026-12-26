# ADR-919: 音频内嵌歌词抽文本导入

<!-- 状态: accepted | 决策日期: 2026-12-22 | 最后验证: 2026-12-22 -->

> 日期：2026-12-22 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增音
> 频展开单点 + cli_args/bridge 承接面。无新
> 界面文字（R2）：覆盖层角标/预览队列/对话
> 框全部复用既有口径，文本对话框过滤器加音
> 频后缀。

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
本地化翻译/.ps·.eps·.epsf PostScript，唯
独音频文件本身全路不认——本轮探针实证
.mp3/.flac/.ogg/.opus/.m4a/.wav/.wma/.ape/
.aiff/.mpc/.wv/.dsf/.aac/.oga/.m4b 合法文
件顶层分类均回 []。歌词大量内嵌在音频标签
里（播放器显示的滚动歌词多半来自 ID3 USLT/
SYLT、Vorbis comment 的 LYRICS、MP4 ©lyr），
歌在手边却只能在播放器里逐行复制。音频容器
的标签区都是有界结构（头/尾/moov/元数据
块），stdlib 手写 seek 解析零依赖即可抽，
不新增依赖。只读本地文件、不联网抓词（零服
务器铁律）；音频数据与封面图从不读入。

## 决策

- **新增音频展开单点**：AUDIO_SUFFIXES
  二十四后缀（.mp3/.flac/.ogg/.oga/.opus/
  .spx/.m4a/.m4b/.aac/.wav/.wave/.aif/
  .aiff/.aifc/.wma/.ape/.mpc/.wv/.tta/
  .ofr/.ofs/.tak/.dsf/.dff）走
  _expand_audio，歌词抽成单个纯文本
  .txt 落缓存 typetype-import-audio
  （7 天自清），kind 恒为 text 进同一分
  组封顶（20）与预览队列，下游零改动。
- **只 seek 读标签区**：与既有整文件
  64MiB 读入不同，FLAC/WAV 常超
  64MiB 且标签只在头/尾/moov/元数据
  块——整文件大小不设限，单个标签区封
  顶 32MiB、抽出文字 1600 万字、条目
  10 万。FLAC 图片块、MP4 mdat、WAV
  data 块一律 seek 跳过不读入。
- **各容器口径**：ID3v2.2/2.3/2.4
  （USLT 非同步歌词、SYLT 同步歌词按时
  间排序、CHAP 章节标题、TIT2/TPE1 作
  首行；unsync/扩展头/压缩帧处理，加密
  帧跳过，APIC 封面从不读；0 号编码槽
  按本地文本口径试 UTF-8/GB18030，中文
  标签 GBK 形不乱码）；Vorbis comment
  （原生 FLAC 元数据块、Ogg Vorbis/
  Opus/Speex/FLAC-in-Ogg 页组装，
  LYRICS 键、封面键跳过）；MP4/M4A/
  M4B（seek 走顶层原子只读 moov，
  ilst 的 ©nam/©ART/©lyr/desc，Nero
  chpl 章节）；WAV/AIFF（块表 seek，
  id3 块 + LIST INFO/NAME/AUTH/ANNO）；
  WMA/ASF（头对象内容描述 +
  WM/Lyrics/WM/Lyrics_Synchronised）；
  APEv2（.ape/.mpc/.wv/.tta/.ofr/.ofs/
  .tak 与 .mp3 尾标签，二进制条目跳
  过）；Lyrics3v2 + ID3v1（老 MP3 补
  位）；DSF 元数据偏移/DFF ID3 块指向
  ID3v2。多处标签按优先级合并补空缺，
  多份歌词取最长一份不拼凑。
- **正文口径**：歌词优先，章节标题、简
  介（MP4 desc/AIFF ANNO/Vorbis
  DESCRIPTION）兜底；歌名 - 歌手作首
  行。内嵌歌词是 LRC 时间戳形时同 .lrc
  口径排序展开、段落标记跳过。只有歌
  名歌手、没有歌词/章节/简介时回空不冒
  充（同 PostScript 只有标题口径），坏
  文件/不存在同走空包承接。
- **承接面同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件夹内
  成员都认；命令行至多 20 个、坏文件明
  说退出 2、usage 同步；压缩包内音频同
  嵌套容器先例不递归。
- **不认的**：.mka/.webm 的 EBML 标签、
  .ra/.rm 专有容器、.aa/.aax/.m4p DRM
  容器、.mp4/.m4v 视频容器（©lyr 同原
  子但后缀语义是视频，不冒认）；不联网
  抓词、不写标签回音频文件。

## 验证

新增 19 则守卫（MP3 USLT LRC 排序首行/
SYLT 同步/CHAP 章节/ID3v2.4 UTF-16/GBK
槽/只有歌名回空、FLAC 图片块跳过、Ogg
Vorbis/Opus/Speex、M4A ilst 与 chpl 兜
底、WAV id3+INFO、AIFF ID3、WMA ASF、
APEv2 与 Lyrics3+ID3v1、DSF 偏移、大写
后缀、文件夹位置与去重、包内不递归、命令
行接受/坏文件/封顶、对话框过滤器与展开、
桥接转发），目标与相关回归、ruff、ADR 索
引/分层/动态执行、全量分片与基线比对结果
见提交信息。本阶段无可见界面变化（过滤器
后缀列表除外），无截图。
