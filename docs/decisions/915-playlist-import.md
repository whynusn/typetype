# ADR-915: .m3u/.m3u8/.pls/.cue/.xspf/.asx 播放列表抽曲目文字导入

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增播放
> 列表展开单点 + cli_args/bridge 承接面。无
> 新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器
> 加播放列表后缀。

## 盘点结论

导入线已认文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页·rtf/pdf/字幕/歌词/表
格/邮件/fb2/网页存档/笔记本/大纲/gettext/
文献库/日历名片/标记文本/剧本/MIDI/OFD/
MOBI/XLIFF·TMX/RSS·Atom·RDF 订阅源/.enex
笔记导出/XPS/Anki 卡组/旧版 Office/.msg/
.webarchive/Visio 绘图/draw.io·Excalidraw·
SVG 图表/.dxf CAD 图纸/.kml·.kmz·.gpx 地
理标注，唯独播放列表 .m3u/.m3u8/.pls/
.cue/.xspf/.asx 全路不认——本轮探针实证合
法六类文件顶层分类均回 []。歌单（播放器
导出）、整轨分轨表（.cue 配 .flac）与电台
/IPTV 清单里的曲名/艺人/专辑只能在播放器
里逐条复制，改扩展名当 txt 又会把路径、
链接与时长一起打。六者都是文本/XML 容器，
stdlib 手写有界解析/ElementTree 零依赖即
可抽，不新增依赖。只读本地文件、清单里的
远程地址从不抓取（零服务器铁律）；.kpl/
.fpl 等播放器私有二进制歌单不认、不引入
新依赖。

## 决策

- **新增播放列表展开单点**：PLAYLIST_
  SUFFIXES 九后缀（.asx 含 .wax/.wvx/
  .wmx 变体）走 _expand_playlist，曲目
  文字抽成单个纯文本 .txt 落缓存
  typetype-import-playlist（同 64MiB 封
  顶/7 天自清），kind 恒为 text 进同一
  分组封顶（20）与预览队列，下游零改
  动。文本形编码走 decode_local_text 本
  地文本单点（中文 .m3u/.cue 常见 GBK）。
- **M3U/M3U8 按文件序**：#PLAYLIST 作段
  首、#EXTGRP 与 group-title 作分组段
  首（分组下无曲目不留孤标题、同组只出
  一次）；#EXTINF 标题取引号外首个逗号
  之后（标题内逗号照留），无标题取 tvg-
  name；#EXTART/#EXTALB 作补充行，标题
  已按「艺人 - 曲名」写明的一段不重复；
  无标题条目以媒体文件主干顶替（播放器
  同口径，只留主干、百分号编码还原、目
  录与链接地址不进）。HLS 流清单（带
  #EXT-X- 指令）只取 EXTINF 章节标题与
  EXT-X-MEDIA 音轨名，分片文件名不冒充
  曲目、no desc 占位标题跳过；嵌套播放
  列表条目不递归。
- **PLS/CUE**：.pls 只认 [playlist] 段
  （改扩展名的 INI 不冒充），FileN/
  TitleN 按编号序、无标题以媒体主干顶
  替，时长/版本不进。.cue 首个 TRACK 之
  前的 TITLE/PERFORMER/SONGWRITER 与
  REM GENRE/DATE/COMMENT 作段首，每轨
  取同名字段与 REM COMMENT（与段首相
  同的艺人/词曲不重复）；FILE 文件名、
  INDEX 时间、ISRC/CATALOG 不进，非
  AUDIO 轨与无标题轨不进。
- **XSPF/ASX 只认根**：.xspf 只认
  playlist 根与 trackList/track，段首取
  title/creator/annotation、曲目取
  title/creator/album/annotation，
  location/identifier/image/meta/
  extension 不进；.asx 只认 ASX 根，段
  首与条目取 TITLE/AUTHOR/ABSTRACT
  （REPEAT 内的 ENTRY 照进），REF/
  ENTRYREF 链接与版权行不进。ENTITY 声
  明拒绝、GBK 编码声明回落同大纲 XML
  单点。
- **封顶与承接面**：带文字曲目 10 万/抽
  出文字 1600 万字符封顶（同地理标注口
  径，超限只取前部）；只有列表名/专辑
  名、只有路径链接的回 []。顶层四路
  （拖放/粘贴/命令行/转发）+ 文本对话
  框过滤器 + 文件夹成员全认，命令行至多
  20 个、坏文件明说退出 2、usage 同步；
  包内嵌套不递归（zip 里的 .m3u 不展
  开，同其余格式）。

## 验证

- 新增 19 则守卫（M3U 段首/分组/EXTINF/
  专辑补充/主干回落、IPTV 属性与标题逗
  号与 tvg-name 顶替、HLS 分片不冒充、
  GBK 编码与 Windows 路径、嵌套歌单不
  递归、PLS 编号序与主干回落、CUE 段首
  与曲目与艺人去重、CUE GBK、XSPF 段
  首曲目与链接跳过、ASX REPEAT 条目与
  链接跳过、曲目数封顶、只有段首/纯文
  本/只有链接/非 PLS 的 INI/无轨 CUE/
  无标题轨/根不对账/只有标题回空与不存
  在回空、大写后缀、文件夹成员位置与坏
  文件跳过、文件夹+同文件去重、包内不
  递归、命令行接受/坏文件/封顶、对话框
  过滤器与展开、桥接转发）。
- 目标+相关回归、ruff check/format 全仓、
  ADR 索引/分层/动态执行、全量分片与
  ui_probe 结果见提交信息。本阶段无可见
  界面变化，无截图。
