# Commerce Ledger：商品、库存与订单后端

[![CI](https://github.com/simonshi-stu/commerce-ledger/actions/workflows/ci.yml/badge.svg)](https://github.com/simonshi-stu/commerce-ledger/actions/workflows/ci.yml) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue) [![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

一个用 Python + FastAPI + SQLite 写的小型电商后端，用来学关系数据库和后端业务。功能不多，重点放在"数据不能错"：最后一件商品被 20 个人同时抢、网络超时后客户端重试、取消订单要退库存，库存和流水都必须对得上；数据库坏了，要能用经过验证的备份恢复。

所有商品和库存都是合成数据，金额统一用人民币分（整数）。

**当前状态：** 190 项测试全部通过，4 个演示脚本都能跑通；CI 在 Linux 和 Windows、Python 3.10 和 3.12 上每次提交都会重跑。只在 SQLite 上实测过，PostgreSQL 还没有。

## 这个项目解决了什么

| 问题 | 做法 | 在哪里 |
| --- | --- | --- |
| 20 人同时买最后一件 | `BEGIN IMMEDIATE` 拿写锁，用带条件的 UPDATE 扣库存，按受影响行数判断成没成功 | [app/db.py](app/db.py)、[app/service.py](app/service.py) 的 `place_order` |
| 多商品订单只成功一半 | 整单在一个事务里：任何一件缺货，整单回滚 | 同上 |
| 超时后客户端重试 | 每单带 `request_key`。同键同内容返回原订单，同键不同内容返回 409，不会重复扣库存 | `orders.request_key` 唯一约束 + 请求内容哈希 |
| 取消订单重复退库存 | 只有 PLACED 能转出；并发取消时只退一次，并追加一条返还流水 | `transition_order` |
| 有人改了历史账目 | 数据库触发器禁止改写订单明细和库存流水（DB v2） | [app/migrations/002_history_guards.sql](app/migrations/002_history_guards.sql) |
| 库存和流水还对不对 | `GET /integrity` 在只读事务里逐项核对库存、流水和订单金额 | [docs/08](docs/08-reconciliation-learning.md) |
| 数据库文件坏了 | 备份先经过结构、外键和业务核对才发布；恢复只写到新文件，不覆盖原库 | [app/recovery.py](app/recovery.py)、[docs/13](docs/13-backup-and-recovery.md) |
| 付款前先占住库存 | 限时预留、模拟付款、超时批量释放（DB v3） | [app/reservations.py](app/reservations.py)、[docs/13-reservation-stage](docs/13-reservation-stage.md) |

## 架构

~~~mermaid
flowchart LR
    U[Swagger 或 HTTP 客户端] --> A[FastAPI 路由与 API Key]
    A --> V[Pydantic 输入校验]
    V --> S[业务服务：下单 / 取消 / 履约 / 预留]
    S --> T[独立连接 + 整单事务]
    T --> D[(SQLite)]
    D --> P[商品与库存]
    D --> O[订单与价格快照]
    D --> M[只能追加的库存流水]
~~~

~~~mermaid
erDiagram
    PRODUCTS ||--|| INVENTORY : has
    PRODUCTS ||--o{ ORDER_ITEMS : included
    ORDERS ||--|{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ STOCK_MOVEMENTS : audited
    PRODUCTS ||--o{ STOCK_RESERVATIONS : held
    STOCK_RESERVATIONS ||--o{ SIMULATED_PAYMENT_RECEIPTS : receipts
    STOCK_RESERVATIONS |o--o| ORDERS : "paid into"
~~~

~~~mermaid
stateDiagram-v2
    [*] --> PLACED: 原子扣库存并创建订单
    PLACED --> CANCELLED: 返还库存一次
    PLACED --> FULFILLED: 确认履约
    CANCELLED --> [*]
    FULFILLED --> [*]
~~~

读代码建议按请求经过的顺序：`app/main.py` → `app/schemas.py` → `app/service.py` → `app/db.py` → `app/schema.sql`。

## 快速开始

需要 Python 3.10 或更新版本。

Windows PowerShell：

~~~powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m scripts.demo          # 一条命令看完整流程，用临时数据库
.\.venv\Scripts\python.exe -m pytest -q             # 190 项测试
~~~

macOS / Linux：

~~~bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m scripts.demo
.venv/bin/python -m pytest -q
~~~

`scripts.demo` 会在临时数据库里依次演示：买下最后一件、第二次购买被拒、取消后库存返还、对账通过、只读凭据不能下单。它不会动 `data/commerce.db`。

### 启动服务

~~~powershell
.\.venv\Scripts\python.exe -m app.migrate --apply    # 建库或升级到最新版本，升级前会自动备份
.\.venv\Scripts\python.exe -m app.seed               # 写入 5 个合成商品，可重复执行
$env:COMMERCE_API_KEY = "local-learning-key-change-me"
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8018 --no-access-log
~~~

打开 <http://127.0.0.1:8018/docs>，点 Authorize 填入 API Key 就能在页面里调接口。

| 环境变量 | 作用 |
| --- | --- |
| `COMMERCE_API_KEY` | 必填。管理凭据，没有默认值 |
| `COMMERCE_READ_API_KEY` | 可选。只读凭据，写操作会返回 403，不能和管理凭据相同 |
| `COMMERCE_DB` | 可选。数据库文件路径，默认 `data/commerce.db` |

### 其他演示脚本

| 命令 | 演示内容 |
| --- | --- |
| `python -m scripts.smoke_http` | 用随机端口真实启动服务，检查健康检查、文档、增删改查、鉴权、对账、预留和付款 |
| `python -m scripts.migration_demo` | 旧库从 v1 升级到 v3：数据保留、备份可读、终态订单不能改、重复执行安全 |
| `python -m scripts.recovery_demo` | 备份 → 原库继续变化 → 恢复到新文件 → 重试不重复扣库存 → 拒绝覆盖原库 |
| `python -m app.recovery backup / verify / restore` | 手动备份、校验和恢复，参数见 [docs/13](docs/13-backup-and-recovery.md) |

## 接口

| 方法与路径 | 作用 |
| --- | --- |
| `GET /health` | 健康检查 |
| `POST /products`、`GET /products`、`GET/PUT/DELETE /products/{id}` | 商品管理 |
| `POST /products/{id}/stock-adjustments` | 调整库存，同时写一条流水 |
| `GET /products/{id}/movements` | 查库存流水 |
| `POST /orders`、`GET /orders`、`GET /orders/{id}` | 下单（带 `request_key`）与查询 |
| `POST /orders/{id}/cancel`、`POST /orders/{id}/fulfill` | 取消（退库存）或履约 |
| `POST /reservations`、`GET /reservations/{id}` | 限时预留库存 |
| `POST /reservations/{id}/simulated-payment` | 模拟付款，把预留转成订单 |
| `POST /reservations/expire` | 批量释放已超时的预留 |
| `GET /integrity` | 只读对账：库存与流水、订单总额与明细 |

每个响应都带服务器生成的 `X-Request-ID`。错误日志不记录请求体、凭据和异常原文。完整定义见 [docs/openapi.json](docs/openapi.json)。

## 目录

| 位置 | 内容 |
| --- | --- |
| `app/main.py` | 路由、鉴权、错误映射 |
| `app/schemas.py` | 输入校验：类型、范围、重复商品 |
| `app/service.py` | 下单、取消、履约、库存调整和事务边界 |
| `app/reservations.py` | 限时预留、模拟付款、超时释放 |
| `app/db.py` | 每个请求独立连接、开启外键、`BEGIN IMMEDIATE`、提交与回滚 |
| `app/schema.sql`、`app/migrations/` | 表结构（v1）和后续迁移（v2 历史保护、v3 预留） |
| `app/migrate.py`、`app/recovery.py` | 迁移、备份、校验和恢复的命令行工具 |
| `tests/` | 8 个测试文件：业务与 HTTP、边界与原子性、并发、对账、恢复、预留 |
| `scripts/` | 4 个演示脚本 |
| `docs/` | 中文教程和每个阶段的验证记录 |

## 文档导读

**按顺序学**

1. [数据库与业务设计](docs/02-design.md)：表、约束、事务边界、接口表
2. [分步骤学习](docs/03-learning.md)：跟着发请求，跑通一个完整流程
3. [从零写一遍的顺序](docs/06-code-walkthrough.md)：每一层为什么这样写
4. [下单请求代码地图](docs/10-order-code-map.md)：一次下单从路由走到测试

**一致性与安全**

- [只读核对与快照](docs/08-reconciliation-learning.md)：为什么多个查询要在同一个快照里
- [订单流水语义核对](docs/18-ledger-semantics.md)：总数相等为什么还不够
- [凭据与权限边界](docs/09-security-boundaries.md)

**迁移、备份与恢复**

- [版本迁移与本地运行](docs/11-migrations-and-local-running.md)
- [备份与恢复到新文件](docs/13-backup-and-recovery.md)
- [恢复时也要保护下一次写入](docs/20-recovery-schema-contract.md)
- [限时预留与模拟付款](docs/13-reservation-stage.md)

**验证记录**（各阶段当时的结果）：[05](docs/05-verification.md) · [12](docs/12-publication-verification.md) · [14](docs/14-recovery-verification.md) · [17](docs/17-cloud-validation.md) · [19](docs/19-stage-publication.md)；变更历史见 [CHANGELOG.md](CHANGELOG.md)。

**其他**：[参考项目拆解](docs/01-reference-review.md) · [数据来源与后续计划](docs/04-data-and-roadmap.md) · [面试讲解与自测](docs/15-interview-guide.md)

## 边界

- 只在 SQLite 上验证过。SQLite 上的正确性不代表 MySQL/PostgreSQL 的并发表现，也不代表生产性能。
- API Key 是单商家的教学用凭据，不是账号体系、多租户或完整的权限控制。
- 付款是模拟的，没有接入支付网关；没有部署到线上，也没有做生产级灾备。

## 参考与说明

业务流程参考了开源项目 [ranxi2001/Hotel-information-management-system](https://github.com/ranxi2001/Hotel-information-management-system)（MIT）的"资源管理 → 占用资源 → 完成业务 → 报表"思路，从酒店场景改成了电商场景。代码、SQL 和数据都是独立编写的，拆解过程见 [docs/01](docs/01-reference-review.md)。开发中使用了 AI 辅助，设计取舍和验证过程都记录在 `docs/` 里。

## License

[MIT](LICENSE)
