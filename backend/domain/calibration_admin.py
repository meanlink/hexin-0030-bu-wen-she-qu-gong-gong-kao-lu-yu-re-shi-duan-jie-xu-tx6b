"""校准券（calibration_cycles，券号即 run_code）的更正与撤销。

- 更正：PATCH 部分字段或 PUT 整券替换；券号本身也允许抄改（唯一约束兜底）。
- 撤销：软撤销（status='revoked'），记录撤销人与时间；券保留可核对，
  但不再进入任何重新选样。重复撤销幂等。
- 任何更正/撤销/迟到补录之后，本炉所有未签交班单立即重新选样；
  只有入样券或实测值变化时才会入队新估时。
"""

from core.errors import DomainError
from domain import recompute, registry

EDITABLE_COLUMNS = (
    "run_code",
    "observed_day",
    "ambient_c",
    "residual_c",
    "target_c",
    "load_trays",
    "waiting_min",
    "preheat_min",
)


def _require_oven(conn, code: str):
    return registry.oven(conn, code)


def get_cycle(conn, code: str, ticket: str) -> dict:
    """按券号 run_code 或数字主键定位本炉校准券。"""
    _require_oven(conn, code)
    row = conn.execute(
        "SELECT * FROM calibration_cycles WHERE oven_code=%s AND run_code=%s",
        (code, ticket),
    ).fetchone()
    if row is None and ticket.isdigit():
        row = conn.execute(
            "SELECT * FROM calibration_cycles WHERE oven_code=%s AND id=%s",
            (code, int(ticket)),
        ).fetchone()
    if row is None:
        raise DomainError(404, "Calibration coupon not found")
    return row


def list_cycles(conn, code: str, *, before=None, observed_day=None, include_revoked=False, limit=300):
    _require_oven(conn, code)
    clauses = ["oven_code=%s"]
    params: list = [code]
    if not include_revoked:
        clauses.append("status='active'")
    if before is not None:
        clauses.append("observed_day < %s")
        params.append(before)
    if observed_day is not None:
        clauses.append("observed_day=%s")
        params.append(observed_day)
    params.append(limit)
    return conn.execute(
        f"SELECT * FROM calibration_cycles WHERE {' AND '.join(clauses)} "
        "ORDER BY observed_day DESC, id DESC LIMIT %s",
        params,
    ).fetchall()


def _assert_run_code_free(conn, run_code: str, except_id: int):
    clash = conn.execute(
        "SELECT id FROM calibration_cycles WHERE run_code=%s AND id<>%s LIMIT 1",
        (run_code, except_id),
    ).fetchone()
    if clash is not None:
        raise DomainError(409, "Calibration coupon run_code already exists")


def update_cycle(conn, code: str, ticket: str, changes: dict, user_id: int) -> dict:
    cycle = get_cycle(conn, code, ticket)
    updates = {key: value for key, value in changes.items() if key in EDITABLE_COLUMNS and value is not None}
    if not updates:
        return cycle
    if "run_code" in updates and updates["run_code"] != cycle["run_code"]:
        _assert_run_code_free(conn, updates["run_code"], cycle["id"])

    # 温度一致性在服务端再兜一层（部分更新后可能只改了其中一个）。
    residual = updates.get("residual_c", cycle["residual_c"])
    ambient = updates.get("ambient_c", cycle["ambient_c"])
    if residual < ambient:
        raise DomainError(422, "Residual temperature is below the ambient temperature")

    assignments = ", ".join(f"{column}=%({column})s" for column in updates)
    params = {**updates, "cycle_id": cycle["id"], "user_id": user_id}
    row = conn.execute(
        f"UPDATE calibration_cycles SET {assignments}, updated_at=now(), corrected_by=%(user_id)s "
        "WHERE id=%(cycle_id)s RETURNING *",
        params,
    ).fetchone()
    recompute.resample_oven_handoffs(conn, code)
    return row


def replace_cycle(conn, code: str, ticket: str, body, user_id: int) -> dict:
    """PUT 整券更正：以 CycleIn 的全部字段替换（路径券号定位记录）。"""
    changes = body.model_dump()
    return update_cycle(conn, code, ticket, changes, user_id)


def revoke_cycle(conn, code: str, ticket: str, user_id: int) -> dict:
    cycle = get_cycle(conn, code, ticket)
    if cycle["status"] == "revoked":
        return cycle
    row = conn.execute(
        "UPDATE calibration_cycles SET status='revoked', revoked_at=now(), revoked_by=%s, updated_at=now() "
        "WHERE id=%s RETURNING *",
        (user_id, cycle["id"]),
    ).fetchone()
    recompute.resample_oven_handoffs(conn, code)
    return row
