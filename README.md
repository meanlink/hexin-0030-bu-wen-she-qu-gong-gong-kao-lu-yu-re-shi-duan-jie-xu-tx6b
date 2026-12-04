# 簿温 · 社区公共烤炉预热时段接续

西椿街社区共享厨房由六名志愿者分班维护，居民按预约使用北灶。交班前，班长在纸单记下关炉后的余温，以往接班人拿固定的预热时长从开烤时刻倒排。纸单经常遗漏室温和盘数，清场被压缩，另一组插单后也很难发现交班条已失效。这个后端把烘焙预约、余温读数和清场窗口放到同一条交班记录中，下游接班人在值班表上取得已签发的预热时刻。烤箱、温度、人员和经验证的时长均为模拟数据。

## 启动

```sh
cp .env.example .env
docker compose up -d --build --wait
curl -fsS http://127.0.0.1:18379/health
docker compose exec -T backend python -m scripts.seed_demo
```

网关在 `127.0.0.1:18379`，后端 API 在 `127.0.0.1:19379`，数据库端口为 `17879`。查看 `/openapi.json` 获取全部接口。容器包含 Nginx 网关、FastAPI、Python worker、PostgreSQL 和 Redis，均带健康检查。PostgreSQL 保存预约、读数、交班记录和运算任务，Redis 支持运行健康检查。

| 账号 | 演示密码 | 可以执行的业务 |
|---|---|---|
| operator | `operator-hexin-demo` | 创建和完结预约，登记余温，申请交班计划 |
| admin | `admin-hexin-demo` | 登记炉位、班次和校准试验，对可行的交班计划签字 |
| viewer | `viewer-hexin-demo` | 查询班表、烘焙日程、交班和运算明细 |

端口、`DB_PASSWORD`、`JWT_SECRET` 和 `SEED_DEMO` 从 `.env` 读取。首次提交演示数据按唯一炉位、班次代码与校准券号补齐，重复命令保留已有记录。

## 交班剧本

1. 11 月 29 日 08:00，查看 `OV-NORTH` 的秦榉和饶岑两个班次。两组预约分别从 09:15、11:10 开始。
2. 09:55，前一组把 `OV-WEEKEND-A` 标记为完成。该组预留 14 分钟清场。
3. 10:05，班长登记余温 137°C、室温 18°C。这份读数关联已结束的预约。
4. 10:06，操作员为 `OV-WEEKEND-B` 申请接续。worker 用此前 96 条校准试验估算预热时间。最早可用分钟为 609，即 10:09。
5. 10:07，独立管理员核对结果，签字后可在接班时读取前后班次、读数、预测与清场边界。
6. 10:10，操作员试把另一场安排在 10:15–10:20，已签交班窗口阻止这次插单。
7. 11 月 30 日，前一组 09:58 结束，预约预留 20 分钟清场。后一组 10:10 开始，清场与预热组合不下，worker 保存阻断原因。
8. 交班台按日期复看已签计划和被阻断方案，分别完成接班与改约处理。

## 接口

- 管理员通过 `/ovens`、`/ovens/{code}/shifts` 和 `/ovens/{code}/calibration` 登记炉位、班次与校准周期。
- 操作员通过 `POST /bakes` 预约，通过 `PATCH /bakes/{id}?state=completed` 标记结束。预约必须在所属班次内，同炉同时间不能重叠。
- 余温记录使用 `POST /bakes/{id}/readings`，接受前场结束后的读数并保留记录人。跨班接续使用 `POST /handoffs`，两个预约必须同炉同日且中间无别的预约。
- `GET /handoffs/{id}` 读取估算、班次与签字。`POST /handoffs/{id}/sign` 再次核对前后预约及其间隙，由管理员签发。签发后窗口禁止插入烤制预约，接班预约不能取消。

## 模型与时间口径

数值时间是工作日当地时间自午夜起的分钟数，区间左闭右开。当前炉位工作日前最多 300 条校准试验进入样本。至少需要 36 条跨四日的记录。候选输入为目标温度与余温差、余温、室温、目标温度、托盘数和相邻预约间隔。互信息选择三个变量，用标准化后的变量拟合 Ridge，正则系数 2。按时间切分前 80% 和后 20% 计算 MAE，再对全量拟合。固定随机种子 30，返回预测分钟、入选特征、MAE 和 SHA-256。可行开始时间取前场结束加清场时长、接班开始和读数时刻中的最晚者。估算开始早于此边界时保存阻断状态。

预约状态在 `migrations/020_bakes_and_residuals.sql` 与 `domain/schedule_routes.py`。交班状态在 `migrations/040_shift_handoffs.sql` 与 `domain/contracts.py`。账户角色受 `migrations/001_core.sql` 约束，由 `core/access.py` 检验。

本地开发可在安装 `backend/requirements.txt` 并配置数据库与 Redis 后，从 `backend/` 运行 `uvicorn main:app` 和 `python -m core.queue_worker`。领域代码在 `backend/domain/`，迁移在 `backend/migrations/`。许可证见 `LICENSE`。
