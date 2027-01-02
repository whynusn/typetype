# ADR-935: compress .Z 与 LZMA-Alone 压缩导入

<!-- 状态: accepted | 决策日期: 2026-12-22 | 最后验证: 2026-12-22 -->

> 日期：2026-12-22 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 单文件/tar/
> cpio 压缩层 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框全部复
> 用既有口径，三对话框过滤器加 .Z/.lzma 后缀。

## 盘点结论

导入线已认文件夹/压缩包/同容器包变体/单文件压
缩（.gz/.bz2/.xz）/epub/办公文档与变体/网页·
rtf/pdf/外挂字幕/歌词/表格/邮件/fb2/网页存档/
笔记本/大纲/gettext/文献库/日历名片/标记文本/
剧本/MIDI/OFD/MOBI/XLIFF·TMX/RSS·Atom·RDF
订阅源/.enex 笔记导出/XPS/Anki 卡组/旧版
Office/.msg/.webarchive/Visio 绘图/draw.io·
Excalidraw·SVG 图表/.dxf CAD 图纸/.kml·.kmz·
.gpx 地理标注/播放列表/乐谱/本地化翻译/
PostScript/音频内嵌歌词/视频内嵌字幕/图片内嵌
文字/3D 模型内嵌文字/设计稿界面文字/白板文字/
数据库文字/结构化数据文字/平台条目文字/系统安
装包/ISO 镜像/Cabinet 包/XAR 包/7z 包/ar·cpio
归档（ADR-934），唯两种经典压缩层全路不认：
Unix compress .Z（老 .tar.Z/.taz 备份与老文本
归档常见）与 LZMA-Alone .lzma（.tar.lzma、旧
RPM 载荷同形，stdlib lzma 本就可解）。本轮探针
实证 .txt.Z/.txt.lzma/.tar.Z/.taz/.tar.lzma/
.cpio.Z 顶层分类均回 []。手写有界 LZW 解码 +
stdlib FORMAT_ALONE 即可展开，不新增依赖。只
读本地文件、不联网（零服务器铁律）。

## 决策

- **.Z 形**：`_CompressReader` 流式解码单点——
  头 `1f 9d` + 标志字节（0x80 块模式、低 5 位最
  大码宽 9–16，越界抛 OSError 按坏流承接）；码
  LSB 先行、9 位起步，词典满一档码宽 +1，码按
  8 个一组对齐（变宽/clear 后组内剩余填充丢
  弃）；块模式 clear 码（256）重置词典与码宽，
  非块模式同认。词典存（前缀码， 尾字节）链不
  存整串，crafted 流撑不爆内存；码越界抛
  OSError，截断流回已解部分。测试编码器按
  compress 格式手写，产出经 gzip -dc 外部核对
  （含 clear/非块/12 位三形）。
- **.lzma 形**：stdlib `lzma` FORMAT_ALONE
  （LZMA1 alone 头），与 .xz 的 FORMAT_XZ 分开
  判定，不猜格式。
- **三形同单点**：单文件压缩（.txt.Z/.md.lzma
  等，内层后缀定类、双层不递归同 ADR-868）、
  tar 家族（.tar.Z/.taz/.tar.lzma 先过解码单点
  再 tarfile 流式读，成员口径同压缩包）、cpio
  压缩形（.cpio.Z/.cpio.lzma 走 _cpio_members
  单点）全认；顶层拖放/粘贴/命令行/转发、文
  本/字体/快照三对话框过滤器、文件夹内成员都
  认；命令行至多 20 个、坏流明说退出 2、usage
  同步。
- **不认的**：zstd（.zst/.tar.zst，Python 3.12
  无 stdlib 解码）、brotli .br、lzip .lz、lz4、
  .rar/.msi/.dmg/.snap 专有容器（既有口径不
  变）；不写文字回原压缩文件。

## 验证

新增守卫覆盖单文件 .Z/.lzma 分组与中文内容逐
字、字体/快照定类、分类单点（双层/未知压缩不
认）、跨码宽大文件逐字、clear 码/非块模式/12
位码宽、坏头/坏码宽/坏 lzma/坏 tar 不冒充、
.tar.Z/.taz/.tar.lzma 与 .cpio.Z/.cpio.lzma 成
员分组、文件夹位置与坏文件跳过、不认清单保持
不认、命令行接受/坏流/封顶/usage、对话框过滤
器与展开、桥接转发；目标与相关回归、ruff、
ADR 索引/分层/动态执行、全量分片与基线比对结
果见提交信息。本阶段无可见界面变化（过滤器后
缀列表除外），无截图。
