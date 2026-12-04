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
- 校准券抄错时，管理员可用 `PATCH /ovens/{code}/calibration/{run_code}`（或数字 `id`；`PUT` 为整券替换）更正券号、实测日与各项实测值；用 `DELETE /ovens/{code}/calibration/{run_code}`（或 `POST .../revoke`）撤销。撤销为软撤销并留痕，券仍可核对但不再入样；`GET /ovens/{code}/calibration` 可按 `before`、`observed_day` 过滤，`include_revoked=true` 能看撤销记录。
- 迟到的校准记录仍用 `POST /ovens/{code}/calibration` 补录，按 `observed_day`（实测日）归入交班日之前的选样序列，而不是按录入时间。
- 操作员通过 `POST /bakes` 预约，通过 `PATCH /bakes/{id}?state=completed` 标记结束。预约必须在所属班次内，同炉同时间不能重叠。
- 余温记录使用 `POST /bakes/{id}/readings`，接受前场结束后的读数并保留记录人。跨班接续使用 `POST /handoffs`，两个预约必须同炉同日且中间无别的预约。
- `GET /handoffs/{id}` 读取估算、班次与签字，并附带本次估时所用的逐券清单（`sample_coupons`/`calibration_coupons`，含券号 `run_code`、实测日与全部实测值）与样本指纹 `sample_digest`；`GET /handoffs/{id}/sample` 是同样用途的精简核对接口。`POST /handoffs/{id}/sign` 再次核对前后预约及其间隙，由管理员签发。签发后窗口禁止插入烤制预约，接班预约不能取消。

## 校准券变更与交班重算

- 未签交班单（`queued`/`ready`/`blocked`）始终按**交班日之前、本炉最近 300 条有效校准券**重新选样，口径在 `backend/domain/samples.py` 统一实现：按实测日倒序、同日按录入 id 倒序取 300 条，再按实测日、券号定序。
- 校准券的新增（含迟到补录）、更正、撤销都会触发本炉全部未签交班单重新选样。系统对入样券的券号与全部实测值计算 SHA-256 指纹：**入样券集合或实测值没变就不重算**（`POST /handoffs/{id}/recompute` 同样返回 `200 {"recomputed": false, "reason": "sample_unchanged"}`）；变了才把单子退回 `queued` 并入队新一代 `fit_preheat_handover` 任务（返回 202）。
- 重算失败（如样本不足 36 条/跨不足四日，业务阻断为 `blocked`；或任务异常为 `jobs.status=failed`）后，可用 `POST /handoffs/{id}/retry` 无条件开新一代任务重试。新估时落定前单子保持 `queued`/`blocked`，`POST /handoffs/{id}/sign` 一律 409；重算期间校准券照常接收，写券不持炉位长锁。
- 每次重算带世代号并以 `shift_handoffs.job_id` 作为落库守卫：worker 只接受仍是当前世代的任务结果，并发晚到的旧估时即使算完也会被判定 `stale` 并放弃条件写回，**不能把交班单从 `queued` 拉回待签的 `ready`**。
- 签字时把当时估时所用的券号与实测值原样冻结到 `signed_sample_snapshot`（`signed_sample_digest` 同步留存）。今后即使相关校准券被更正或撤销、甚至该单再次触发重算，已签单 `GET /handoffs/{id}` 与 `/handoffs/{id}/sample` 永远返回签字时那一份（`sample_source="signed_at_signature"`）；已签单不再参与自动重算，对其调用 recompute 返回 409。重复签字幂等返回原单，不改动签字内容。
- 上述持久化在 `backend/migrations/050_coupon_revision_and_sample_snapshot.sql`：校准券增加 `status/updated_at/corrected_by/revoked_at/revoked_by`，交班单增加 `sample_digest/sample_snapshot/sample_count/signed_sample_digest/signed_sample_snapshot/estimate_generation/recompute_count/last_recompute_at`。

## 模型与时间口径

数值时间是工作日当地时间自午夜起的分钟数，区间左闭右开。当前炉位工作日前最多 300 条校准试验进入样本。至少需要 36 条跨四日的记录。候选输入为目标温度与余温差、余温、室温、目标温度、托盘数和相邻预约间隔。互信息选择三个变量，用标准化后的变量拟合 Ridge，正则系数 2。按时间切分前 80% 和后 20% 计算 MAE，再对全量拟合。固定随机种子 30，返回预测分钟、入选特征、MAE 和 SHA-256。可行开始时间取前场结束加清场时长、接班开始和读数时刻中的最晚者。估算开始早于此边界时保存阻断状态。

预约状态在 `migrations/020_bakes_and_residuals.sql` 与 `domain/schedule_routes.py`。交班状态在 `migrations/040_shift_handoffs.sql`、`migrations/050_coupon_revision_and_sample_snapshot.sql` 与 `domain/contracts.py`；选样指纹与世代守卫在 `domain/samples.py`、`domain/recompute.py`、`domain/planning.py`。账户角色受 `migrations/001_core.sql` 约束，由 `core/access.py` 检验。

本地开发可在安装 `backend/requirements.txt` 并配置数据库与 Redis 后，从 `backend/` 运行 `uvicorn main:app` 和 `python -m core.queue_worker`。领域代码在 `backend/domain/`，迁移在 `backend/migrations/`。许可证见 `LICENSE`。
