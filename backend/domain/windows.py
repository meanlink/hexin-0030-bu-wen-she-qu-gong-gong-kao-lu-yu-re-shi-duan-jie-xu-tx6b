def pairing_failure(conn, source, destination, reading):
    if source["state"] != "completed" or destination["state"] != "reserved":
        return "source_must_be_completed_and_destination_reserved"
    if (source["oven_code"], source["work_day"]) != (destination["oven_code"], destination["work_day"]):
        return "bakes_must_share_oven_and_workday"
    if source["shift_id"] == destination["shift_id"]:
        return "handover_requires_two_distinct_shifts"
    if source["end_min"] >= destination["start_min"]:
        return "destination_must_follow_source"
    if reading["bake_id"] != source["id"] or not source["end_min"] <= reading["observed_min"] < destination["start_min"]:
        return "reading_must_belong_to_source_between_bakes"
    if conn.execute(
        "SELECT id FROM bake_bookings WHERE oven_code=%s AND work_day=%s AND state<>'cancelled' "
        "AND id <> %s AND id <> %s AND start_min < %s AND end_min > %s LIMIT 1",
        (source["oven_code"], source["work_day"], source["id"], destination["id"],
         destination["start_min"], source["end_min"]),
    ).fetchone():
        return "another_bake_intervenes_between_shifts"
    return None


def earliest_start(oven, source, receiving_shift, reading):
    cleanup_end = source["end_min"] + max(oven["cleanup_floor_min"], source["cleanup_min"])
    return max(cleanup_end, receiving_shift["start_min"], reading["observed_min"])


def scenario(source, destination, reading):
    return {
        "residual_c": reading["residual_c"],
        "ambient_c": reading["ambient_c"],
        "target_c": destination["target_c"],
        "load_trays": destination["load_trays"],
        "waiting_min": min(180, destination["start_min"] - source["end_min"]),
    }
