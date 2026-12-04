"""未签交班单的重新选样与重算编排。

规则：
- 只处理未签（state <> 'signed'）的交班单；已签单冻结签字时那份样本。
- 重新选样后比对样本指纹：入样券集合或实测值没变、且当前估时已落定的，
  不重复拟合，直接返回现有计划（``recomputed=False``）。
- 样本变化（或强制重试、上一个任务失败）时，把交班单退回 ``queued``、
   bump 世代并登记新 job；worker 落库时用 ``job_id`` 世代守卫，
  并发晚到的旧估时写不回 ``ready``。
- 校准券增改撤后，由校准管理模块按炉调用 :func:`resample_oven_handoffs`，
  重算在请求事务内照常收券，不持炉位长锁。
"""

from core.errors import DomainError
from core.jobs import enqueue
from domain import handoff_store, samples


def _locked_handoff(conn, item_id):
    row = conn.execute(
        "SELECT * FROM shift_handoffs WHERE id=%s FOR UPDATE", (item_id,),
    ).fetchone()
    if row is None:
        raise DomainError(404, "Shift handover not found")
    return row


def _job_status(conn, job_id):
    if job_id is None:
        return None
    row = conn.execute("SELECT status FROM jobs WHERE id=%s", (job_id,)).fetchone()
    return row["status"] if row else None


def request_recompute(conn, item_id, *, force: bool = False, reason: str = "manual") -> dict:
    """按最新选样决定是否重算，并在需要时入队新一代计算任务。"""
    current = handoff_store.handoff(conn, item_id)
    if current["state"] == "signed":
        raise DomainError(409, "A signed handover keeps the estimate frozen at signature")

    plan = _locked_handoff(conn, item_id)
    history = samples.select_history(conn, plan["oven_code"], plan["work_day"])
    digest = samples.fingerprint(history)
    job_status = _job_status(conn, plan["job_id"])
    settled = plan["state"] in ("ready", "blocked")
    failed = job_status == "failed"

    # 内容未变且已有落定估时：按需求不重算。强制重试或上次任务失败除外。
    unchanged = (
        not force
        and not failed
        and settled
        and plan["sample_digest"] is not None
        and plan["sample_digest"] == digest
    )
    if unchanged:
        return {
            "id": item_id,
            "state": plan["state"],
            "recomputed": False,
            "changed": False,
            "reason": "sample_unchanged",
            "sample_digest": digest,
            "sample_count": len(history),
            "job_id": plan["job_id"],
            "estimate_generation": plan["estimate_generation"],
        }

    generation = int(plan["estimate_generation"] or 1) + 1
    job = enqueue(conn, "fit_preheat_handover", {"id": item_id, "generation": generation, "reason": reason})
    conn.execute(
        "UPDATE shift_handoffs SET state='queued', job_id=%s, blocked_reason=NULL, "
        "estimate_generation=%s, recompute_count=recompute_count+1, last_recompute_at=now() "
        "WHERE id=%s",
        (job["id"], generation, item_id),
    )
    return {
        "id": item_id,
        "state": "queued",
        "recomputed": True,
        "changed": plan["sample_digest"] != digest or plan["sample_digest"] is None,
        "reason": reason,
        "job_id": job["id"],
        "sample_digest": digest,
        "sample_count": len(history),
        "estimate_generation": generation,
    }


def retry(conn, item_id) -> dict:
    """重算失败后的显式重试：无条件开新一代任务。"""
    return request_recompute(conn, item_id, force=True, reason="retry")


def resample_oven_handoffs(conn, oven_code: str) -> list[dict]:
    """校准券变更后，对本炉全部未签交班单逐一重新选样（内容变了才入队）。"""
    rows = conn.execute(
        "SELECT id FROM shift_handoffs WHERE oven_code=%s AND state <> 'signed' ORDER BY id",
        (oven_code,),
    ).fetchall()
    outcomes = []
    for row in rows:
        outcomes.append(request_recompute(conn, row["id"], reason="calibration_change"))
    return outcomes
