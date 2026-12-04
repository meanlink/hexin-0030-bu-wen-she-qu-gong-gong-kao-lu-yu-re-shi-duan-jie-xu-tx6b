from core.errors import DomainError
from domain.contracts import ShiftIn


def oven(conn, code, *, lock=False):
    query = "SELECT * FROM ovens WHERE code=%s"
    if lock:
        query += " FOR UPDATE"
    row = conn.execute(query, (code,)).fetchone()
    if row is None:
        raise DomainError(404, "Oven is not registered")
    return row


def shift(conn, shift_id):
    row = conn.execute("SELECT * FROM oven_shifts WHERE id=%s", (shift_id,)).fetchone()
    if row is None:
        raise DomainError(404, "Shift not found")
    return row


def shifts_on(conn, code, work_day):
    oven(conn, code)
    return conn.execute(
        "SELECT * FROM oven_shifts WHERE oven_code=%s AND work_day=%s ORDER BY start_min", (code, work_day),
    ).fetchall()


def add_shift(conn, code, body: ShiftIn):
    oven(conn, code, lock=True)
    if conn.execute(
        "SELECT id FROM oven_shifts WHERE oven_code=%s AND work_day=%s "
        "AND start_min < %s AND end_min > %s LIMIT 1", (code, body.work_day, body.end_min, body.start_min),
    ).fetchone():
        raise DomainError(409, "Shift window overlaps an existing shift")
    return conn.execute(
        "INSERT INTO oven_shifts(oven_code,shift_code,work_day,start_min,end_min,steward) "
        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING *",
        (code, body.shift_code, body.work_day, body.start_min, body.end_min, body.steward),
    ).fetchone()
