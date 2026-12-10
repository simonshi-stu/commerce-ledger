# 更新记录

每条记的是当时的状态，测试数量以当时为准。

## 2026-12-10

- 复跑：`pytest` 190 项通过、0 失败，1 条依赖弃用警告。四个演示脚本全部通过。
- README 重写成项目说明，阶段记录移到本文件。

## 2026-11-20 · 限时库存预留与模拟付款（DB v3）

- 新增单品限时预留、模拟付款、批量超时释放和对账验证，测试增加到 190 项。
- 已有的 SQLite 文件要先备份，再升级到 v3。这里的付款是模拟的，没有接入支付网关。详见 [docs/13-reservation-stage.md](docs/13-reservation-stage.md)。

## 2026-11-11 · 恢复时核对完整结构

- `verify` / `backup` / `restore` 改为核对当前版本的完整应用结构，拒绝以下几种快照：
  - 缺失或失效的历史保护触发器；
  - 被削弱的表约束；
  - 有未识别的结构。
- 181 项测试通过（这次新增 28 项）。详见 [docs/20-recovery-schema-contract.md](docs/20-recovery-schema-contract.md)。

## 2026-11-08 · 订单与流水逐项核对

- 订单和 SALE/CANCEL 流水改为逐项核对，避免"总数相等"掩盖错误的关联。异常的备份/恢复文件不再发布。
- 153 项测试通过（新增 49 项）。详见 [docs/18-ledger-semantics.md](docs/18-ledger-semantics.md)。

## 2026-11-06 · 修复整数越界和取消回滚

- 修正整数越界导致的 500 错误，补上整单取消回滚和并发测试。
- 104 项测试通过（新增 37 项）。详见 [docs/17-cloud-validation.md](docs/17-cloud-validation.md)。

## 2026-11-03 · 从第一版到备份恢复演练

当天连续完成，按先后顺序：

- 第一版：商品、库存和订单的增删改查；多商品整单事务、幂等重试、取消返还库存；20 个并发连接抢最后一件。
- 只读快照对账（`GET /integrity`）。
- 只读凭据，以及失败请求的隔离处理。
- 旧库迁移到 DB v2：用触发器禁止改写历史明细和库存流水。到这一步共 50 项测试通过，见 [docs/05-verification.md](docs/05-verification.md)、[docs/11-migrations-and-local-running.md](docs/11-migrations-and-local-running.md)。
- 可验证的备份，以及恢复到新文件的演练：67 项测试通过，见 [docs/14-recovery-verification.md](docs/14-recovery-verification.md)。
