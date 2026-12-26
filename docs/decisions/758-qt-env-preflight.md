# ADR-758: Qt 环境变量预检——缩放越界与未知渲染后端不再空转/abort

<!-- 状态: accepted | 决策日期: 2026-12-14 | 最后验证: 2026-12-14 -->

> 日期：2026-12-14 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–757）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查
> check-runs 2 项 success、无新评审）、voyager
> 不在线，ADR-726–757 修复全在本地待推。本轮补
> 启动面的 Qt 环境变量面：参数/显示/单实例/继承
> 状态/资源都判定了，Qt 自己读的变量没人判定。
> 同轮探针排除：`QT_SCALE_FACTOR=abc`、
> `QT_SCREEN_SCALE_FACTORS=0;0`、`QT_FONT_DPI=0/-5`、
> 失效 `DBUS_SESSION_BUS_ADDRESS`、未知
> `QT_STYLE_OVERRIDE` 均正常启动（Qt 自行降级）。

## 背景（实证）

- `QT_SCALE_FACTOR` 越界：`0` 启动后进程 100%
  CPU 空转、SIGTERM 退不掉只能 SIGKILL；`nan`
  与 `0.01` 同款空转抗 TERM。`100`/`150`（把
  百分比当倍数是常见手误）能拉起但 QPainter
  全线失效、界面画不出来；`1e9` 播种都拖不完
  （8 秒只落 73/114 文件）。`0.1` 起正常。
- `QT_QUICK_BACKEND` 未知值：Qt 6 已无 Qt 5 的
  `opengl` 后端，照旧教程设 `opengl` 或拼错
  名字，播种 114 个文件后 abort（退出 134），
  报错误导到「插件没装对」。合法值只有
  `rhi`/`software`/`openvg`/`d3d12`，
  `software` 实测正常拉起。
- 未知 `QT_QPA_PLATFORM` 同样 abort，但维持
  ADR-754 放行口径：平台插件是真扩展点，且
  Qt 报错会点名插件；场景图后端名在 Qt 6 是
  固定集合，无此顾虑。

## 决策

- 新单点 `utils/qt_env_preflight.py`（纯
  stdlib）：`sanitize_qt_env` 只动两处实证
  咬人的变量——
  - `QT_SCALE_FACTOR` 可解析为浮点但非有限、
    `<0.1` 或 `>10` 时剔除并警告（附正确
    写法提示：1.25 表示 125%）；解析不了的
    值 Qt 自己忽略，逐字不动。
  - `QT_QUICK_BACKEND` 非空且不在 Qt 6
    合法集合（大小写不敏感）时剔除并警告，
    按默认后端继续启动，不再播种后 abort。
  - 合法值与无关变量逐字不动；回显剥控制
    字符截断，防终端转义注入。
- 逃生开关 `TYPETYPE_KEEP_QT_ENV=1` 整段
  跳过（自备场景图后端插件、确需极端缩放的
  用户自担），警告文案里明说。
- main 接线：单实例与启动警告之后、Qt 导入
  与播种之前——`--help` 不警告。剔除后继续
  启动不退出（同 ADR-749/757 降级政策）；
  `bootstrap()` 程序化调用不改宿主环境。

## 影响

- `QT_SCALE_FACTOR=0` + `QT_QUICK_BACKEND=
  opengl` 启动：stderr 明说两处剔除，正常
  播种拉起，SIGTERM 正常退出。正常环境
  逐字不变、无警告。界面无可见变化，无截图。
- 四则门禁进 `tests/test_ci_platform_closure.py`
  （78 → 82）：缩放越界/合法/解析不了矩阵 +
  无关变量不动、后端未知/合法/空值 + 回显
  清洗 + 逃生开关、坏环境子进程警告拉起
  TERM 可退 + `--help` 干净、接线顺序 +
  bootstrap 不动宿主。ADR-756 的 safe_write
  计数门禁 5 → 6。
- 全量首跑另抓出既有秒边界 flake：
  test_phase11_closure 导出载体比对含秒级
  exported_at，跨秒即红；比对前摘掉该字段
  （其余逐字一致不变），单跑复核通过。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
