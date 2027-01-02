# ADR-927: 平台条目文字抽文本导入

<!-- 状态: accepted | 决策日期: 2026-12-22 | 最后验证: 2026-12-22 -->

> 日期：2026-12-22 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增平
> 台条目展开单点 + cli_args/bridge 承接
> 面。无新界面文字（R2）：覆盖层角标/预览
> 队列/对话框全部复用既有口径，文本对话
> 框过滤器加平台条目后缀。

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
PostScript/音频内嵌歌词/视频内嵌字幕/图
片内嵌文字/3D 模型内嵌文字/设计稿界面
文字/白板文字/数据库文字/结构化数据文
字，唯独各平台自家条目容器全路不认——
本轮探针实证 .plist/.properties/
.desktop/.directory/.reg/.inf/.service
合法文件顶层分类均回 []。应用名称、说
明、界面文案、服务描述多落这些条目容
器，文字在字段里却只能逐字段复制。
stdlib plistlib + 手写有界解析零依赖即
可抽，不新增依赖。只读本地文件、不联
网（零服务器铁律）。

## 决策

- **新增平台条目展开单点**：
  PLATFORM_SUFFIXES 七后缀走
  _expand_platform，字符串值抽成单个
  纯文本 .txt 落缓存
  typetype-import-platform（7 天自
  清），kind 恒为 text 进同一分组封顶
  （20）与预览队列，下游零改动。
- **只抽人写的字符串值**：键名/节名/注
  册表路径本身不进正文，数值/布尔/二
  进制数据（dword/hex/data 形）不进，
  多行值逐行、多处同文合并去重，只有
  键名没有字符串值时回空不冒充。
- **敏感与元数据整棵跳过**：口令/令牌/
  密钥类敏感键与 id/url/path 等元数据
  键连同其子树不进（同结构化数据口
  径，点分键逐段判，author 不误伤）；
  纯 URL/纯 UUID 值不是人写的句子，
  不进。注册表敏感路径整节跳过。
- **各格式口径**：.plist 走 stdlib
  plistlib（XML/二进制两形同认），XML
  形带 ENTITY 声明整份拒绝（防实体膨
  胀，同结构化数据口径），data/日期/
  数值不进；.properties 认 #/! 注释、
  =/:/空白分隔、奇数反斜杠续行与
  \uXXXX 等转义；.desktop/.directory
  只认 Name/GenericName/Comment/
  Keywords（含本地化变体，Keywords
  分号逐词），Exec/Icon/Categories 等
  机器键不进，名称类值不按数值形过滤
  （游戏名可以是 2048）；.service 只
  认 Description；.reg 须有注册表导
  出文件头（Version 5.00 或 REGEDIT4，
  无头不认、改后缀的普通文本不冒
  充），只认 "名"="字符串" 与 @ 默认
  值，删除键/删除值/dword/hex 不进；
  .inf 只认 [Strings] 与 [Strings.<语
  言>] 字符串表（其余节多是文件名与注
  册表路径），%变量% 占位剥掉、路径
  残片不进。整读 64MiB、行扫描 100
  万、抽出文字 1600 万/条目 10 万封顶
  （同结构化数据口径）。
- **承接面同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件夹内成
  员都认；命令行至多 20 个、坏文件明说
  退出 2、usage 同步；压缩包内平台条
  目同嵌套容器先例不递归。
- **不认的**：.lnk/.url/.webloc 快捷方
  式（只有路径/链接，没有人写的句
  子）、.env（凭据容器，不该抽）、二进
  制注册表 hive（无 stdlib 解码）；不
  写文字回原文件。

## 验证

新增守卫覆盖 plist XML/二进制字符串/
敏感·元数据跳过/ENTITY 拒绝、properties
注释/分隔/转义/续行/敏感与数值排除、
desktop/directory 白名单与本地化变体、
service 只认 Description、reg 字符串/
默认值/引号转义/dword·hex·删除·敏感路
径跳过/无头拒绝、inf 只认 Strings 节/
占位剥除/路径残片排除、只有键名与坏文
件不冒充、大写后缀、文件夹位置与去重、
包内不递归、命令行接受/坏文件/封顶、对
话框过滤器与展开、桥接转发；目标与相关
回归、ruff、ADR 索引/分层/动态执行、全
量分片与基线比对结果见提交信息。本阶段
无可见界面变化（过滤器后缀列表除外），
无截图。
