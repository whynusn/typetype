# ADR-149: 字提示方案导入

<!-- 状态: accepted | 决策日期: 2026-11-01 -->

## 背景

fork 2d1f8ca 新增字提示方案导入：设置页选 .txt 文件，校验后
复制到用户字提示目录、刷新列表并加载新方案。用户已批准“做”；
格式经确认是单字 .txt“汉字<Tab>提示”，哈希查单字，无分词无词库。

## 决策

- 后端近移植：FileZitiRepository.import_scheme（文件存在、
  .txt 后缀、至少一条有效提示三校验；同名覆盖；源文件已在
  方案目录时不重复复制）→ ZitiGateway → ZitiAdapter.importScheme
  （start_worker 持 worker 引用，dev 已有等价实现，不重复 fork
  的 _active_workers）→ Bridge 信号/槽/文件对话框。
- 导入成功后 Adapter 先刷新方案列表再加载新方案，QML 列表与
  当前方案随既有信号同步；QML 落点在 settings/ZitiSection.qml
  新增“导入方案”按钮（对话框样式与快照导入一致）。

## 测试

tests/test_ziti_import.py：复制与返回 stem、非 .txt/空文件/
缺失文件拒绝、同名覆盖、桥接/QML 断言。
