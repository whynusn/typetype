# ADR-1070: SDL .sdl 导入

> 日期：2026-12-28 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> SDL 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

形式化族已认至 Esterel .strl
（ADR-1069），唯 SDL（Specification
and Description Language）形式化
规约 .sdl 全路不认——规约文件只
能改扩展名才进来。格式事实：
system/package/block/process/
procedure/service 等定义以
end<关键字> [名字]; 收尾可嵌套，
内含 signal/dcl/state/input/
output/nextstate 等分号收尾的单
元，/* */ 与 comment…endcomment
注释，关键字大小写不敏感。有界
构造级对账，零新依赖，不编译、
不执行。只认专用扩展名 .sdl；
未知单元头整份拒绝（referenced/
use 只渲染不跟随，不读外部文件）。

## 决策

- **认的形**：.sdl 后缀（大小写两形，
  判定一律 name.lower().endswith）。
  顶层须 system/package/block/
  process/procedure/service 定义，
  定义（另含 state/newtype/
  channel/gate/substructure/
  operator/method/decision）以
  end<关键字> [名字]; 收尾、嵌套
  须对位、收尾名字须与定义名一
  致、定义体非空、定义名不重
  （state 名除外）；referenced 引
  用形只渲染不算定义；内含单元分
  号收尾、单元头只认已知 SDL 关
  键字表或赋值/调用/判定分支形，
  未知头整份拒绝。注释与字符串/
  字符字面量互不干扰地去掉/保留，
  未闭合整份拒绝；括号不同类配
  平、尾随残文、双分号整份拒绝；
  不读外部文件。
- **正文口径**：首行「SDL 规约 文件
  名」，系统/包/块/进程/过程/服务/
  状态/信号/声明/输入/输出/次态等
  逐单元一行并带中文类别标签，结
  束单元标「结束」，原文折叠空白
  后保留。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-sdl 缓存进同一文本
  预览队列。命令行至多 20 个、坏文件
  明说退出 2、usage 同步。压缩包内成
  员不递归（同既有形式化格式口径）。行/
  字数封顶同 Esterel（100000 行 /
  16000000 字），文件封顶 64MiB，编
  码走 decode_local_text 单点（GBK 照
  收）。

## 验证

新增守卫（演示系统、包与关键字
注释、GBK 编码、坏形拒绝、文件
夹位置与去重、包内不递归、命令
行接受/坏文件/封顶、对话框过滤
器与展开、桥接导入地址与大写后
缀）。目标与相关回归、ruff
check/format、ADR 索引/分层/动态
执行与全量分片结果见提交信息。
本阶段无可见界面变化（过滤器后
缀除外），无截图。
