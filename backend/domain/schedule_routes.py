from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from domain import calibration_admin, calendar, measurements, registry
from domain.contracts import BookingIn, CycleIn, CyclePatch, OvenIn, ReadingIn, ShiftIn

router = APIRouter(tags=["Oven shifts, bookings, and readings"])


@router.get("/ovens")
def list_ovens(_user=Depends(allow())):
    with transaction() as conn:
        return conn.execute("SELECT * FROM ovens ORDER BY code LIMIT 100").fetchall()


@router.post("/ovens", status_code=201)
def register_oven(body: OvenIn, _user=Depends(allow("admin"))):
    with transaction() as conn:
        return conn.execute(
            "INSERT INTO ovens(code,label,cleanup_floor_min,insulated) "
            "VALUES (%(code)s,%(label)s,%(cleanup_floor_min)s,%(insulated)s) RETURNING *",
            body.model_dump(),
        ).fetchone()


@router.get("/ovens/{code}/shifts")
def shifts(code: str, work_day: date, _user=Depends(allow())):
    with transaction() as conn:
        return registry.shifts_on(conn, code, work_day)


@router.post("/ovens/{code}/shifts", status_code=201)
def add_shift(code: str, body: ShiftIn, _user=Depends(allow("admin"))):
    with transaction() as conn:
        return registry.add_shift(conn, code, body)


@router.get("/ovens/{code}/schedule")
def schedule(code: str, work_day: date, _user=Depends(allow())):
    with transaction() as conn:
        return calendar.schedule(conn, code, work_day)


@router.post("/bakes", status_code=201)
def reserve(body: BookingIn, user=Depends(allow("operator"))):
    with transaction() as conn:
        return calendar.create(conn, body, user["id"])


@router.patch("/bakes/{booking_id}")
def update_status(booking_id: int, state: Literal["completed", "cancelled"], _user=Depends(allow("operator"))):
    with transaction() as conn:
        return calendar.finish(conn, booking_id, state)


@router.post("/bakes/{booking_id}/readings", status_code=201)
def record_reading(booking_id: int, body: ReadingIn, user=Depends(allow("operator"))):
    with transaction() as conn:
        return measurements.record_reading(conn, booking_id, body, user["id"])


@router.post("/ovens/{code}/calibration", status_code=201)
def add_cycle(code: str, body: CycleIn, _user=Depends(allow("admin"))):
    with transaction() as conn:
        return measurements.add_cycle(conn, code, body)


@router.get("/ovens/{code}/calibration")
def list_cycles(
    code: str,
    before: date | None = None,
    observed_day: date | None = None,
    include_revoked: bool = False,
    limit: int = Query(300, ge=1, le=2000),
    _user=Depends(allow()),
):
    """核对校准券：默认只列有效券，可按实测日/交班日过滤。"""
    with transaction() as conn:
        return calibration_admin.list_cycles(
            conn, code, before=before, observed_day=observed_day,
            include_revoked=include_revoked, limit=limit,
        )


@router.patch("/ovens/{code}/calibration/{ticket}")
def correct_cycle(
    code: str, ticket: str, body: CyclePatch,
    user=Depends(allow("admin")),
):
    """更正抄错的校准券（按券号 run_code 或数字 id 定位）；变更会触发未签单重选样。"""
    with transaction() as conn:
        return calibration_admin.update_cycle(
            conn, code, ticket, body.model_dump(exclude_unset=True), user["id"],
        )


@router.put("/ovens/{code}/calibration/{ticket}")
def replace_cycle(
    code: str, ticket: str, body: CycleIn,
    user=Depends(allow("admin")),
):
    """整券更正：用提交的完整券内容替换。"""
    with transaction() as conn:
        return calibration_admin.replace_cycle(conn, code, ticket, body, user["id"])


@router.post("/ovens/{code}/calibration/{ticket}/correct")
def correct_cycle_action(
    code: str, ticket: str, body: CyclePatch,
    user=Depends(allow("admin")),
):
    """更正动作的别名路由（与 PATCH 等价）。"""
    with transaction() as conn:
        return calibration_admin.update_cycle(
            conn, code, ticket, body.model_dump(exclude_unset=True), user["id"],
        )


@router.delete("/ovens/{code}/calibration/{ticket}")
def revoke_cycle(code: str, ticket: str, user=Depends(allow("admin"))):
    """撤销校准券：软撤销并留痕，撤销券不再入样，已签快照不受影响。"""
    with transaction() as conn:
        return calibration_admin.revoke_cycle(conn, code, ticket, user["id"])


@router.post("/ovens/{code}/calibration/{ticket}/revoke")
def revoke_cycle_action(code: str, ticket: str, user=Depends(allow("admin"))):
    """撤销动作的别名路由。"""
    with transaction() as conn:
        return calibration_admin.revoke_cycle(conn, code, ticket, user["id"])


# ---- 不带炉位前缀的等价路由，方便按券号直接操作 / 核对 ----


@router.get("/calibration")
def list_all_cycles(
    oven_code: str,
    before: date | None = None,
    include_revoked: bool = False,
    limit: int = Query(300, ge=1, le=2000),
    _user=Depends(allow()),
):
    with transaction() as conn:
        return calibration_admin.list_cycles(
            conn, oven_code, before=before, include_revoked=include_revoked, limit=limit,
        )


@router.patch("/calibration/{ticket}")
def correct_cycle_top(ticket: str, body: CyclePatch, user=Depends(allow("admin"))):
    with transaction() as conn:
        cycle = conn.execute(
            "SELECT oven_code FROM calibration_cycles WHERE run_code=%s OR id=%s LIMIT 1",
            (ticket, int(ticket) if ticket.isdigit() else -1),
        ).fetchone()
        if cycle is None:
            from core.errors import DomainError

            raise DomainError(404, "Calibration coupon not found")
        return calibration_admin.update_cycle(
            conn, cycle["oven_code"], ticket, body.model_dump(exclude_unset=True), user["id"],
        )


@router.delete("/calibration/{ticket}")
def revoke_cycle_top(ticket: str, user=Depends(allow("admin"))):
    with transaction() as conn:
        cycle = conn.execute(
            "SELECT oven_code FROM calibration_cycles WHERE run_code=%s OR id=%s LIMIT 1",
            (ticket, int(ticket) if ticket.isdigit() else -1),
        ).fetchone()
        if cycle is None:
            from core.errors import DomainError

            raise DomainError(404, "Calibration coupon not found")
        return calibration_admin.revoke_cycle(conn, cycle["oven_code"], ticket, user["id"])
