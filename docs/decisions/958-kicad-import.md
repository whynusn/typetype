# ADR-958: KiCad 设计文件 .kicad_sch/.kicad_pcb/.kicad_sym/.kicad_mod 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> KiCad 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队
> 列/对话框全部复用既有口径，文本对话
> 框过滤器加四个后缀。

## 盘点结论

导入线绘图/工程侧已认 Krita
（ADR-957）、Scribus、Visio、
draw.io/Excalidraw/SVG 图表与
DXF CAD 图纸，唯 KiCad 电子设
计文件全路不认——.kicad_sch 原
理图、.kicad_pcb PCB、.kicad_sym
符号库、.kicad_mod 封装是开源
电子设计 KiCad 的原生格式，标
题栏、文字标签与元件说明只能
在 KiCad 里逐个复制。本轮探针
实证 .kicad_sch 顶层分类回
[]。格式是 S 表达式纯文本，标
准库有界解析抽取即可展开，不
新增依赖。只读本地文件、不联
网（零服务器铁律）。

## 决策

- **认的形**：.kicad_sch/.kicad_pcb/
  .kicad_sym/.kicad_mod 四个后缀
  （大小写两形，判定一律
  name.lower().endswith），后缀与
  根节点对账（kicad_sch/
  kicad_pcb/kicad_symbol_lib/
  footprint，旧版封装 module 同
  认），不符整份拒绝；括号不配
  平、引号串未闭合、根外有残余
  整份拒绝，不猜半份。
- **正文口径**：title_block 题名与
  comment 注释先行；正文按文档
  序收 text/label/global_label/
  hierarchical_label/gr_text 文字
  与标签、property 的 Value/
  Description/Sheet name、符号库
  顶层符号名、封装名与 descr 说
  明、fp_text user 用户文字；多
  行文字按行拆、同文去重（重复
  的电源标签/元件值只留一份）。
- **不进正文**：lib_symbols 库定义
  整棵跳过（与实例重复），位号
  Reference、封装路径
  Footprint、数据手册 Datasheet、
  子图文件 Sheet file、fp_text
  reference/value（与属性重复）、
  坐标/层/几何/uuid 等不进。没
  有正文（只有标题栏/只有几何）
  不认——读不出文字。
- **有界**：entered 同步判定只取封
  顶前部；扫描 64MiB、节点 200
  万、嵌套深度 256、行数 10
  万、字数 1600 万封顶，大设计
  只取前部。抽单个 .txt 进
  typetype-import-kicad 缓存（同
  Krita 缓存口径）。
- **全路同口径**：顶层拖放/粘贴/命令
  行/转发、文本对话框过滤器、文件
  夹内成员都认；命令行至多 20
  个、坏文件明说退出 2、usage 同
  步；压缩包内成员是嵌套容器不递
  归（同 .kra 先例）。
- **不认的**：不写回 KiCad 文件，不
  跟随数据手册/封装外链，不读同
  目录子图/工程伴随文件，不引入
  新依赖。

## 验证

新增守卫覆盖原理图题名/注释/
文字/标签/元件值与说明/子图
名、PCB 题名/用户文字/丝印文
字、符号库名与说明、封装名/
说明/用户文字、旧版 module 根
与大写后缀、垃圾/错根/括号不
配平/根外残余不认、只有标题
栏/只有几何不认、转义引号与
反斜杠、文件夹位置与坏文件跳
过及去重、包内不递归、行数封
顶、命令行接受/坏文件/封顶/
usage、对话框过滤器与展开、桥
接转发；测试数据手写 KiCad 文
件（与真实文件同形，含库定义
与几何节点）。目标与相关回
归、ruff、ADR 索引/分层/动态
执行结果见提交信息。本阶段无
可见界面变化（过滤器后缀列表
除外），无截图。
## 历史归档

已完成的功能详细设计文档和实施方案已移至 `docs/history/`。历史设计文档不修改、不删除。

> 历史设计文档和实施方案已归档，详见 `docs/history/`。
