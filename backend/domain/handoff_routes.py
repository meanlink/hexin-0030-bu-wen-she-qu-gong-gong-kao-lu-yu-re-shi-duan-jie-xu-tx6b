from datetime import date

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from core.access import allow
from core.db import transaction
from domain import handoff_intake, handoff_store, recompute, registry
from domain.contracts import HandoffIn, HandoffState, SignIn

router = APIRouter(tags=["Preheat handovers"])


@router.get("/ovens/{code}/handoffs")
def list_handoffs(code: str, work_day: date, state: HandoffState | None = None, _user=Depends(allow())):
    with transaction() as conn:
        registry.oven(conn, code)
        return handoff_store.list_handoffs(conn, code, work_day, state)


@router.get("/handoffs/{item_id}")
def detail(item_id: int, _user=Depends(allow())):
    with transaction() as conn:
        return handoff_store.detail(conn, item_id)


@router.get("/handoffs/{item_id}/sample")
def sample(item_id: int, _user=Depends(allow())):
    """核对估时所用券号与实测值；已签单返回签字时冻结的那份。"""
    with transaction() as conn:
        return handoff_store.sample_view(conn, item_id)


@router.post("/handoffs", status_code=202)
def create(body: HandoffIn, user=Depends(allow("operator"))):
    with transaction() as conn:
        return handoff_intake.submit(conn, body, user["id"])


@router.post("/handoffs/{item_id}/recompute")
def recompute_handoff(item_id: int, user=Depends(allow("operator", "admin"))):
    """未签单按交班日前本炉最近 300 条重新选样；样本没变则不重算。"""
    with transaction() as conn:
        outcome = recompute.request_recompute(conn, item_id, reason="manual")
    return JSONResponse(status_code=202 if outcome.get("recomputed") else 200, content=outcome)


@router.post("/handoffs/{item_id}/recalculate")
def recalculate_handoff(item_id: int, user=Depends(allow("operator", "admin"))):
    # 语义别名，便于不同调用习惯。
    with transaction() as conn:
        outcome = recompute.request_recompute(conn, item_id, reason="manual")
    return JSONResponse(status_code=202 if outcome.get("recomputed") else 200, content=outcome)


@router.post("/handoffs/{item_id}/resample")
def resample_handoff(item_id: int, user=Depends(allow("operator", "admin"))):
    # 重新选样别名。
    with transaction() as conn:
        outcome = recompute.request_recompute(conn, item_id, reason="manual")
    return JSONResponse(status_code=202 if outcome.get("recomputed") else 200, content=outcome)


@router.post("/handoffs/{item_id}/refresh")
def refresh_handoff(item_id: int, user=Depends(allow("operator", "admin"))):
    # 重新选样别名。
    with transaction() as conn:
        outcome = recompute.request_recompute(conn, item_id, reason="manual")
    return JSONResponse(status_code=202 if outcome.get("recomputed") else 200, content=outcome)


@router.post("/handoffs/{item_id}/retry", status_code=202)
def retry_handoff(item_id: int, user=Depends(allow("operator", "admin"))):
    """重算失败后重试：无条件开新一代计算，新估时出来前单子保持 queued 不可签。"""
    with transaction() as conn:
        return recompute.retry(conn, item_id)


@router.post("/handoffs/{item_id}/sign")
def sign(item_id: int, body: SignIn, user=Depends(allow("admin"))):
    with transaction() as conn:
        return handoff_intake.sign(conn, item_id, body.note, user["id"])
