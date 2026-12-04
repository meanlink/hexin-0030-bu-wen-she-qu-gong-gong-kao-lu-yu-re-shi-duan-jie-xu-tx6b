from core.errors import DomainError
from core.jobs import enqueue
from domain import calendar, handoff_store, registry, windows
from domain.contracts import HandoffIn


def submit(conn, body: HandoffIn, user_id):
    source = calendar.booking(conn, body.source_bake)
    registry.oven(conn, source["oven_code"], lock=True)
    source, destination, reading = handoff_store.related(
        conn, body.source_bake, body.destination_bake, body.reading_id,
    )
    reason = windows.pairing_failure(conn, source, destination, reading)
    if reason:
        raise DomainError(409, reason)
    result = conn.execute(
        "INSERT INTO shift_handoffs(oven_code,work_day,source_bake,destination_bake,reading_id,requested_by) "
        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id,state",
        (source["oven_code"], source["work_day"], source["id"], destination["id"], reading["id"], user_id),
    ).fetchone()
    job = enqueue(conn, "fit_preheat_handover", {"id": result["id"]})
    conn.execute("UPDATE shift_handoffs SET job_id=%s WHERE id=%s", (job["id"], result["id"]))
    return {**result, "job_id": job["id"]}


def sign(conn, item_id, note, signer):
    initial = handoff_store.handoff(conn, item_id)
    registry.oven(conn, initial["oven_code"], lock=True)
    plan = handoff_store.handoff(conn, item_id)
    if plan["state"] != "ready":
        raise DomainError(409, "Only a feasible preheat handover can be signed")
    if signer == plan["requested_by"]:
        raise DomainError(409, "The requester and handover signer must differ")
    source, destination, reading = handoff_store.related(
        conn, plan["source_bake"], plan["destination_bake"], plan["reading_id"],
    )
    reason = windows.pairing_failure(conn, source, destination, reading)
    if reason:
        raise DomainError(409, reason)
    conn.execute(
        "UPDATE shift_handoffs SET state='signed',signed_by=%s,signed_at=now(),sign_note=%s WHERE id=%s",
        (signer, note, item_id),
    )
    return handoff_store.detail(conn, item_id)
