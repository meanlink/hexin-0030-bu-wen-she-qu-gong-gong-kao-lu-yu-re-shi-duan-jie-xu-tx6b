from datetime import date

from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import handoff_intake, handoff_store, registry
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


@router.post("/handoffs", status_code=202)
def create(body: HandoffIn, user=Depends(allow("operator"))):
    with transaction() as conn:
        return handoff_intake.submit(conn, body, user["id"])


@router.post("/handoffs/{item_id}/sign")
def sign(item_id: int, body: SignIn, user=Depends(allow("admin"))):
    with transaction() as conn:
        return handoff_intake.sign(conn, item_id, body.note, user["id"])
