from core.errors import DomainError
from domain import calendar, registry, samples
from domain.contracts import CycleIn, ReadingIn


def record_reading(conn, booking_id, body: ReadingIn, user_id):
    initial = calendar.booking(conn, booking_id)
    registry.oven(conn, initial["oven_code"], lock=True)
    source = calendar.booking(conn, booking_id)
    if source["state"] != "completed" or body.observed_min < source["end_min"]:
        raise DomainError(409, "Take the residual reading after the source baking slot has completed")
    return conn.execute(
        "INSERT INTO oven_readings(bake_id,observed_min,residual_c,ambient_c,recorded_by) "
        "VALUES (%s,%s,%s,%s,%s) RETURNING *",
        (booking_id, body.observed_min, body.residual_c, body.ambient_c, user_id),
    ).fetchone()


def reading(conn, reading_id):
    result = conn.execute("SELECT * FROM oven_readings WHERE id=%s", (reading_id,)).fetchone()
    if result is None:
        raise DomainError(404, "Residual warmth reading not found")
    return result


def add_cycle(conn, code, body: CycleIn):
    registry.oven(conn, code)
    row = conn.execute(
        "INSERT INTO calibration_cycles(oven_code,run_code,observed_day,ambient_c,residual_c,target_c,"
        "load_trays,waiting_min,preheat_min) "
        "VALUES (%(oven_code)s,%(run_code)s,%(observed_day)s,%(ambient_c)s,%(residual_c)s,%(target_c)s,"
        "%(load_trays)s,%(waiting_min)s,%(preheat_min)s) RETURNING *",
        {**body.model_dump(), "oven_code": code},
    ).fetchone()
    # 迟到补录的券也按实测日进入选样；本炉未签交班单据此重新选样，
    # 仅当入样券或实测值变化时才入队重算（函数内导入避免循环依赖）。
    from domain import recompute

    recompute.resample_oven_handoffs(conn, code)
    return row


def model_history(conn, code, before):
    # 选样口径统一收敛到 domain.samples：交班日前本炉最近 300 条有效券，
    # 迟到补录按实测日归位，已撤销券不入样。
    return samples.select_history(conn, code, before)
