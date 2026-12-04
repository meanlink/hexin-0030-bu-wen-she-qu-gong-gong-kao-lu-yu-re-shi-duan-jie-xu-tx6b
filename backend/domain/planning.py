from domain import handoff_store, measurements, registry, regression, windows


def calculate(conn, item_id):
    first = handoff_store.handoff(conn, item_id)
    oven = registry.oven(conn, first["oven_code"], lock=True)
    row = handoff_store.handoff(conn, item_id)
    if row["state"] != "queued":
        return {"id": item_id, "state": row["state"], "processed": False}
    source, destination, reading = handoff_store.related(
        conn, row["source_bake"], row["destination_bake"], row["reading_id"],
    )
    failure = windows.pairing_failure(conn, source, destination, reading)
    if failure:
        return block(conn, item_id, failure)
    history = measurements.model_history(conn, row["oven_code"], row["work_day"])
    try:
        model = regression.calculate(history, windows.scenario(source, destination, reading))
    except regression.HistoryGap as gap:
        return block(conn, item_id, str(gap))

    receiving_shift = registry.shift(conn, destination["shift_id"])
    first_usable = windows.earliest_start(oven, source, receiving_shift, reading)
    calculated_start = destination["start_min"] - model["predicted_min"]
    reason = "cleanup_and_preheat_do_not_fit" if calculated_start < first_usable else None
    status = "blocked" if reason else "ready"
    conn.execute(
        "UPDATE shift_handoffs SET state=%s,blocked_reason=%s,available_from_min=%s,calculated_start_min=%s,"
        "predicted_min=%s,model_digest=%s,model_features=%s,model_mae=%s WHERE id=%s",
        (status, reason, first_usable, calculated_start, model["predicted_min"], model["digest"],
         model["features"], model["mae"], item_id),
    )
    return {
        "id": item_id, "state": status, "block": reason, "predicted_min": model["predicted_min"],
        "available_from_min": first_usable, "calculated_start_min": calculated_start,
        "training_rows": len(history), "selected_features": model["features"],
        "validation_mae": model["mae"], "model_digest": model["digest"],
    }


def block(conn, item_id, reason):
    conn.execute("UPDATE shift_handoffs SET state='blocked',blocked_reason=%s WHERE id=%s", (reason, item_id))
    return {"id": item_id, "state": "blocked", "block": reason}
