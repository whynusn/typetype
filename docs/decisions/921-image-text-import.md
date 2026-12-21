# ADR-921: 图片内嵌文字抽文本导入

<!-- 状态: accepted | 决策日期: 2026-12-22 | 最后验证: 2026-12-22 -->

> 日期：2026-12-22 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增图
> 片展开单点 + cli_args/bridge 承接面。无新
> 界面文字（R2）：覆盖层角标/预览队列/对话
> 框全部复用既有口径，文本对话框过滤器加图
> 片后缀。

## 盘点结论

导入线已认文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页·rtf/pdf/外挂字幕/歌
词/表格/邮件/fb2/网页存档/笔记本/大纲/
gettext/文献库/日历名片/标记文本/剧本/
MIDI/OFD/MOBI/XLIFF·TMX/RSS·Atom·RDF
订阅源/.enex 笔记导出/XPS/Anki 卡组/旧
版 Office/.msg/.webarchive/Visio 绘图/
draw.io·Excalidraw·SVG 图表/.dxf CAD 图
纸/.kml·.kmz·.gpx 地理标注/.m3u·.m3u8·
.pls·.cue·.xspf·.asx 播放列表/.musicxml·
.mxl·.mscz·.mscx 乐谱/.resx·.strings·
.arb·.ftl·.mo 本地化翻译/.ps·.eps·.epsf
PostScript/音频内嵌歌词与视频内嵌字幕，
唯独图片文件本身全路不认——本轮探针实证
.jpg/.png/.gif/.webp/.tif/.bmp/.heic/.avif/
.jxl/.jp2/.ico/.psd 与 RAW 各后缀合法文件
顶层分类均回 []。照片的标题/说明/注释/
关键词大量写在 EXIF、XMP、IPTC 与 PNG
文本块里，图在手边却只能在看图软件里逐条
复制。各容器结构都是有界的（段/块/IFD/
资源段/项表），stdlib 手写 seek 解析零依
赖即可抽，不新增依赖。只读本地文件、不联
网识图（零服务器铁律）；像素数据从不读
入，不做 OCR。

## 决策

- **新增图片展开单点**：IMAGE_SUFFIXES
  三十后缀（.jpg/.jpeg/.jpe/.jfif/.png/
  .gif/.webp/.tif/.tiff/.heic/.heif/.hif/
  .avif/.jxl/.jp2/.j2k/.psd/.psb 与 RAW
  .dng/.cr2/.nef/.nrw/.arw/.srf/.sr2/
  .pef/.srw/.orf/.rw2/.raf）走
  _expand_image，文字抽成单个纯文本
  .txt 落缓存 typetype-import-image
  （7 天自清），kind 恒为 text 进同一
  分组封顶（20）与预览队列，下游零改
  动。
- **只 seek 走容器结构**：与音频/视频同
  口径，图片可达数百 MiB（RAW/PSD）—
  —整文件大小不设限，单个元数据区封顶
  32MiB、抽出文字 1600 万字、条目
  10 万、扫描块/条目 100 万。JPEG 扫描
  数据、PNG IDAT、GIF 图像子块、WebP
  像素块、PSD 图层、ISOBMFF mdat 一律
  按尺寸 seek 跳过不读入。
- **各容器口径**：JPEG（APP1 EXIF 与
  XMP、扩展 XMP 按偏移重组、APP13
  Photoshop IRB 的 IPTC/XMP、COM 注
  释；ICC 配置不读）；PNG（tEXt/zTXt/
  iTXt 文本块的 Title/Description/
  Comment/Author/Copyright/Keywords、
  eXIf）；GIF（注释扩展、纯文本扩展、
  XMP DataXMP 应用扩展）；WebP（EXIF/
  XMP 块）；TIFF 与 TIFF 形 RAW（IFD
  链与 SubIFD/ExifIFD：DocumentName/
  ImageDescription/Artist/Copyright、
  XMP 700、IPTC 33723、XP 标题/注释/
  作者/关键词/主题、UserComment 字符
  集前缀；ORF/RW2 变体魔数同认）；
  PSD/PSB（Image Resources 的 IPTC/
  XMP）；HEIC/HEIF/AVIF（meta 的
  iinf/iloc 项表，Exif 与 rdf+xml mime
  项，含 idat 构造法）；JXL（顶层
  Exif/xml 盒）；JP2（XMP uuid 盒）；
  RAF（内嵌 JPEG 预览的 EXIF）。
- **正文口径**：标题作首行，其次头条、
  说明、注释、关键词，作者/来源/版权作
  尾行；多处元数据合并去重（同一说明写
  在 EXIF/XMP/IPTC 三处只留一条）。只
  有标题、没有说明/注释/头条/关键词时
  回空不冒充，坏文件/不存在同走空包承
  接。相机型号、软件、拍摄日期与 GPS
  位置从不进正文（GPS IFD 故意不跟，
  位置隐私不外泄到练习文本）；EXIF
  ASCII 按 UTF-8 优先、GBK 兜底解码，
  XP 字段 UTF-16LE，IPTC 认 1:90 字符
  集声明。
- **承接面同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件夹内
  成员都认；命令行至多 20 个、坏文件明
  说退出 2、usage 同步；压缩包内图片同
  嵌套容器先例不递归。
- **不认的**：.bmp/.dib/.ico/.cur（无文
  字元数据口径）、.x3f/.mrw 等专有 RAW
  头、裸码流 JXL（无盒表）、像素里的文
  字（不做 OCR）、人脸/物体识别结果、
  ICC 配置描述；不联网识图、不写标签回
  图片文件。

## 验证

新增 19 则守卫（JPEG EXIF GBK 说明/XP
关键词/UserComment/GPS 与机型不进正文、
XMP+IPTC+COM 合并去重、扩展 XMP 重组、
只有标题与坏文件回空、PNG 三形文本块与
eXIf 去重、GIF 注释与 XMP 应用扩展、
WebP EXIF/XMP、TIFF XMP/IPTC 与
ORF/RW2 魔数、PSD 资源段、HEIC iloc
项表、JXL 盒与 JP2 uuid、RAF 内嵌预
览、大写后缀与只有关键词、文件夹位置与
去重、包内不递归、命令行接受/坏文件/封
顶、对话框过滤器与展开、桥接转发），目
标与相关回归、ruff、ADR 索引/分层/动态
执行、全量分片与基线比对结果见提交信
息。本阶段无可见界面变化（过滤器后缀列
表除外），无截图。
