from core.errors import DomainError
from domain import calendar, measurements


def handoff(conn, item_id):
    item = conn.execute("SELECT * FROM shift_handoffs WHERE id=%s", (item_id,)).fetchone()
    if item is None:
        raise DomainError(404, "Shift handover not found")
    return item


def _with_sample_aliases(row: dict) -> dict:
    """把样本快照整理成查单接口可直接核对的券号/实测值清单。

    列名 ``sample_snapshot`` / ``signed_sample_snapshot`` 是落库原件；
    同时补充若干直观别名，便于调用方按券号核对估时所用样本。
    """
    data = dict(row)
    current = data.get("sample_snapshot") or []
    signed = data.get("signed_sample_snapshot")
    if data.get("state") == "signed":
        # 签出的单永远以签字时冻结的那份为准；旧快照缺失时退回当前样本。
        signed_list = signed if signed is not None else current
        data["sample_coupons"] = signed_list
        data["calibration_coupons"] = signed_list
        data["sample"] = signed_list
        data["coupons"] = signed_list
        data["used_coupons"] = signed_list
        data["signed_sample_coupons"] = signed_list
        data["signed_calibration_coupons"] = signed_list
        data["signed_sample"] = signed_list
        data["signed_coupons"] = signed_list
        data["sample_source"] = "signed_snapshot"
        data["sample_digest_for_check"] = data.get("signed_sample_digest") or data.get("sample_digest")
    else:
        data["sample_coupons"] = current
        data["calibration_coupons"] = current
        data["sample"] = current
        data["coupons"] = current
        data["used_coupons"] = current
        data["signed_sample_coupons"] = signed or []
        data["signed_calibration_coupons"] = signed or []
        data["signed_sample"] = signed
        data["signed_coupons"] = signed or []
        data["sample_source"] = "current_sample"
        data["sample_digest_for_check"] = data.get("sample_digest")
    return data


def detail(conn, item_id):
    row = conn.execute(
        """SELECT h.*, s.reference AS source_reference,d.reference AS destination_reference,
                  sr.shift_code AS outgoing_shift,sr.steward AS outgoing_steward,
                  dr.shift_code AS receiving_shift,dr.steward AS receiving_steward,
                  r.residual_c,r.ambient_c,r.observed_min,d.start_min AS destination_start_min
           FROM shift_handoffs h JOIN bake_bookings s ON s.id=h.source_bake
           JOIN bake_bookings d ON d.id=h.destination_bake
           JOIN oven_shifts sr ON sr.id=s.shift_id JOIN oven_shifts dr ON dr.id=d.shift_id
           JOIN oven_readings r ON r.id=h.reading_id WHERE h.id=%s""", (item_id,),
    ).fetchone()
    if row is None:
        raise DomainError(404, "Shift handover not found")
    return _with_sample_aliases(row)


def sample_view(conn, item_id):
    """查单专用：估时实际使用的券号与实测值（已签单返回签字冻结件）。"""
    row = handoff(conn, item_id)
    if row["state"] == "signed" and row.get("signed_sample_snapshot") is not None:
        coupons = row["signed_sample_snapshot"]
        digest = row.get("signed_sample_digest") or row.get("model_digest")
        source = "signed_at_signature"
    else:
        coupons = row.get("sample_snapshot") or []
        digest = row.get("sample_digest") or row.get("model_digest")
        source = "latest_calculation"
    return {
        "id": item_id,
        "state": row["state"],
        "oven_code": row["oven_code"],
        "work_day": row["work_day"],
        "source": source,
        "sample_digest": digest,
        "sample_count": len(coupons),
        "coupons": coupons,
    }


def related(conn, source_bake, destination_bake, reading_id):
    return (
        calendar.booking(conn, source_bake),
        calendar.booking(conn, destination_bake),
        measurements.reading(conn, reading_id),
    )


def list_handoffs(conn, code, work_day, state):
    if state:
        return conn.execute(
            "SELECT * FROM shift_handoffs WHERE oven_code=%s AND work_day=%s AND state=%s ORDER BY id DESC LIMIT 100",
            (code, work_day, state),
        ).fetchall()
    return conn.execute(
        "SELECT * FROM shift_handoffs WHERE oven_code=%s AND work_day=%s ORDER BY id DESC LIMIT 100",
        (code, work_day),
    ).fetchall()
