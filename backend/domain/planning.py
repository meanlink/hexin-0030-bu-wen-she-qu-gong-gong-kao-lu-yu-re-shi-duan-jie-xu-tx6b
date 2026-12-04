from psycopg.types.json import Jsonb

from domain import handoff_store, measurements, registry, regression, samples, windows


class HistoryGap(ValueError):
    """The oven lacks adequately varied calibration observations."""


def _apply_update(conn, sql, params, item_id, job_id):
    """落库并做世代守卫：仅当本任务仍是交班单当前 job 时才写结果。

    返回 True 表示写入生效；False 表示已有更新的世代，本任务结果作废
    （并发晚到的旧估时不能把交班单写回 ready）。
    """
    if job_id is not None:
        sql = sql.rstrip()
        if sql.rstrip().endswith("WHERE id=%s"):
            sql = sql + " AND job_id=%s"
            params = (*params, job_id)
    cursor = conn.execute(sql, params)
    return cursor.rowcount > 0


def calculate(conn, item_id, job_id=None):
    row = handoff_store.handoff(conn, item_id)
    # 世代守卫（无锁快判）：属于旧世代的任务直接放弃，不做拟合、不写状态。
    if job_id is not None and row["job_id"] != job_id:
        return {"id": item_id, "state": row["state"], "processed": False, "stale": True}
    if row["state"] != "queued":
        return {"id": item_id, "state": row["state"], "processed": False}

    oven = registry.oven(conn, row["oven_code"], lock=True)
    row = handoff_store.handoff(conn, item_id)
    if job_id is not None and row["job_id"] != job_id:
        return {"id": item_id, "state": row["state"], "processed": False, "stale": True}
    if row["state"] != "queued":
        return {"id": item_id, "state": row["state"], "processed": False}

    source, destination, reading = handoff_store.related(
        conn, row["source_bake"], row["destination_bake"], row["reading_id"],
    )
    failure = windows.pairing_failure(conn, source, destination, reading)
    if failure:
        return block(conn, item_id, failure, job_id=job_id)

    history = measurements.model_history(conn, row["oven_code"], row["work_day"])
    digest = samples.fingerprint(history)
    snapshot = samples.snapshot(history)
    sample_count = len(history)
    try:
        model = regression.calculate(history, windows.scenario(source, destination, reading))
    except regression.HistoryGap as gap:
        return block(
            conn, item_id, str(gap), job_id=job_id,
            sample_digest=digest, sample_snapshot=snapshot, sample_count=sample_count,
        )

    receiving_shift = registry.shift(conn, destination["shift_id"])
    first_usable = windows.earliest_start(oven, source, receiving_shift, reading)
    calculated_start = destination["start_min"] - model["predicted_min"]
    reason = "cleanup_and_preheat_do_not_fit" if calculated_start < first_usable else None
    status = "blocked" if reason else "ready"
    applied = _apply_update(
        conn,
        "UPDATE shift_handoffs SET state=%s,blocked_reason=%s,available_from_min=%s,calculated_start_min=%s,"
        "predicted_min=%s,model_digest=%s,model_features=%s,model_mae=%s,"
        "sample_digest=%s,sample_snapshot=%s,sample_count=%s WHERE id=%s",
        (status, reason, first_usable, calculated_start, model["predicted_min"], model["digest"],
         model["features"], model["mae"], digest, Jsonb(snapshot), sample_count, item_id),
        item_id, job_id,
    )
    if not applied:
        return {"id": item_id, "state": "queued", "processed": False, "stale": True}
    return {
        "id": item_id, "state": status, "block": reason, "predicted_min": model["predicted_min"],
        "available_from_min": first_usable, "calculated_start_min": calculated_start,
        "training_rows": sample_count, "selected_features": model["features"],
        "validation_mae": model["mae"], "model_digest": model["digest"],
        "sample_digest": digest, "sample_count": sample_count,
        "sample_coupons": snapshot,
    }


def block(conn, item_id, reason, job_id=None, *, sample_digest=None, sample_snapshot=None, sample_count=None):
    if sample_digest is None:
        sql = "UPDATE shift_handoffs SET state='blocked',blocked_reason=%s WHERE id=%s"
        params = (reason, item_id)
    else:
        sql = (
            "UPDATE shift_handoffs SET state='blocked',blocked_reason=%s,"
            "sample_digest=%s,sample_snapshot=%s,sample_count=%s WHERE id=%s"
        )
        params = (reason, sample_digest, Jsonb(sample_snapshot), sample_count, item_id)
    applied = _apply_update(conn, sql, params, item_id, job_id)
    if not applied:
        return {"id": item_id, "state": "queued", "processed": False, "stale": True}
    return {"id": item_id, "state": "blocked", "block": reason}
