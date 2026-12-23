# ADR-953: TCX 运动记录 .tcx 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand TCX
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加
> .tcx 后缀。

## 盘点结论

导入线已认压缩包/电子书/办公/字
幕/邮件/数据库/结构化/平台条目/安装包/
ISO/Cabinet/XAR/7z/ar·cpio/.Z·LZMA/
MDict/StarDict/DSL/dictd/XDXF/TBX/
TEI/DITA/JATS/DocBook/AbiWord/
GraphML/GEDCOM/GeoJSON/OSM/GML/DBF
等，地理线认了 KML/KMZ/GPX（ADR-914）
与 GeoJSON/OSM/GML/DBF（ADR-949–952），
唯 TCX 运动记录全路不认——.tcx 是
Garmin Training Center 运动记录交换
格式（Garmin/Strava/佳明手表与运动应
用都导出），Activity 备注、Course 名
称与航点、Workout 步骤名正是跟打素
材，却只能在运动应用里逐个复制。本轮
探针实证 .tcx 顶层分类回 []、命令行
退出 2。格式是 XML，标准库解析抽取即
可展开，不新增依赖。只读本地文件、不
联网（零服务器铁律）。

## 决策

- **认的形**：.tcx 单文件（后缀大小
  写两形，判定一律
  name.lower().endswith）。根元素须是
  TrainingCenterDatabase（命名空间无
  关，改扩展名的 XML 不冒充）；实体声
  明拒绝防实体膨胀、GBK 编码声明回落
  同大纲 XML 单点。Activities/Courses/
  Workouts 容器与 MultiSportSession 嵌
  套活动按文档序收。
- **正文口径**：实体按文档序、块间空
  一行。Activity 取 Name（标准无此元
  素、部分导出器自加，照收）先行、
  Notes 随后、Lap Notes 依次；Course
  取 Name/Notes 成块，CoursePoint 的
  Name/Notes 逐个成块；Workout 取
  Name/Notes 先行、Step 步骤名（嵌套
  Child/Repeat 步骤按文档序）随后，步
  骤名重复照留（间歇课同名步骤是课程
  结构本身）。备注 HTML 走网页抽取器、
  链接地址与图片不进，纯文本备注按行
  保留；同活动/同课程块内重复行只留
  首个（Lap 备注复述活动备注），跨块
  同名保留。轨迹点数值（坐标/高程/心
  率/配速/时间）、运动分类代码（Sport/
  PointType/Intensity/TriggerMethod
  等枚举）、设备与作者元数据（Creator/
  Author）、厂商扩展（Extensions）不
  进正文。只有轨迹数值、只有设备作者
  元数据不认（同 DBF）；只有课程名照
  收（同 GPX 航点名）。
- **有界**：entered 同步判定只取封顶
  前部；行 10 万、字数 1600 万、扫描
  64MiB、元素扫描 40 万全封顶（同
  GML 口径）。缓存
  typetype-import-tcx 同口径。
- **全路同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件夹
  内成员都认；命令行至多 20 个、坏
  文件明说退出 2、usage 同步；压缩
  包内 .tcx 是嵌套容器不递归（同
  .dbf 先例，不进包内成员口径）。
- **不认的**：不写回 TCX 文件，不跟
  随备注里的外链，不读同目录伴随文
  件，.tcx.gz 等压缩形不认，不引入新
  依赖。

## 验证

新增守卫覆盖活动名称备注与 Lap 备
注顺序、课程与航点、训练步骤嵌套与
重复、多项运动嵌套活动、HTML 备注
与重复 Lap 备注去重、只有课程名照
收、大写后缀与 GBK 编码声明、垃圾文
本与错根及实体声明不认、只有轨迹数
值与元数据不认、文件夹位置与坏文件
跳过及去重、包内不递归、行数封顶保
前部、命令行接受/坏文件/封顶/usage、
对话框过滤器与展开、桥接转发；测试
数据手写 TCX。目标与相关回归、ruff、
ADR 索引/分层/动态执行结果见提交信
息。本阶段无可见界面变化（过滤器后
缀列表除外），无截图。
