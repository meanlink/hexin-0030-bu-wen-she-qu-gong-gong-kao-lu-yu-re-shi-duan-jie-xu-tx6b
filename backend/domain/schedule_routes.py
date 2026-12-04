from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import calendar, measurements, registry
from domain.contracts import BookingIn, CycleIn, OvenIn, ReadingIn, ShiftIn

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
