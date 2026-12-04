from psycopg.types.json import Jsonb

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
    # 重复签字（如断线重放）直接返回已签单，不改动签字内容、不重复占窗。
    if initial["state"] == "signed":
        return handoff_store.detail(conn, item_id)
    registry.oven(conn, initial["oven_code"], lock=True)
    plan = handoff_store.handoff(conn, item_id)
    if plan["state"] == "signed":
        return handoff_store.detail(conn, item_id)
    if plan["state"] != "ready":
        raise DomainError(409, "Only a feasible preheat handover can be signed; wait for the new estimate")
    if signer == plan["requested_by"]:
        raise DomainError(409, "The requester and handover signer must differ")
    source, destination, reading = handoff_store.related(
        conn, plan["source_bake"], plan["destination_bake"], plan["reading_id"],
    )
    reason = windows.pairing_failure(conn, source, destination, reading)
    if reason:
        raise DomainError(409, reason)

    # 冻结签字时所用的那份样本（券号 + 实测值），今后更正/撤销券或重算都不改写它。
    signed_digest = plan["sample_digest"] or plan["model_digest"]
    signed_snapshot = plan["sample_snapshot"]
    if signed_snapshot is None:
        # 理论上 ready 的估时一定带快照；防御性地按当前选样补齐。
        from domain import samples

        history = samples.select_history(conn, plan["oven_code"], plan["work_day"])
        signed_digest = samples.fingerprint(history)
        signed_snapshot = samples.snapshot(history)

    cursor = conn.execute(
        "UPDATE shift_handoffs SET state='signed',signed_by=%s,signed_at=now(),sign_note=%s,"
        "signed_sample_digest=%s,signed_sample_snapshot=%s "
        "WHERE id=%s AND state='ready'",
        (signer, note, signed_digest, Jsonb(signed_snapshot), item_id),
    )
    if cursor.rowcount == 0:
        # 签字与重算并发：重算已把单子退回 queued，本次签字作废，等新估时出来再签。
        raise DomainError(409, "The handover is being recalculated; sign after the new estimate is ready")
    return handoff_store.detail(conn, item_id)
