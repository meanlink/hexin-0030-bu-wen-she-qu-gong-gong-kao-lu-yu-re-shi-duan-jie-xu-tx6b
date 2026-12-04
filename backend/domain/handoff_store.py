from core.errors import DomainError
from domain import calendar, measurements


def handoff(conn, item_id):
    item = conn.execute("SELECT * FROM shift_handoffs WHERE id=%s", (item_id,)).fetchone()
    if item is None:
        raise DomainError(404, "Shift handover not found")
    return item


def detail(conn, item_id):
    row = conn.execute(
        """SELECT h.*, s.reference AS source_reference,d.reference AS destination_reference,
                  sr.shift_code AS outgoing_shift,sr.steward AS outgoing_steward,
                  dr.shift_code AS receiving_shift,dr.steward AS receiving_steward,
                  r.residual_c,r.ambient_c,r.observed_min,d.start_min AS destination_start_min
           FROM shift_handoffs h JOIN bake_bookings s ON s.id=h.source_bake
           JOIN bake_bookings d ON d.id=h.destination_bake
           JOIN oven_shifts sr ON sr.id=s.shift_id JOIN oven_shifts dr ON dr.id=d.shift_id
           JOIN oven_readings r ON r.id=h.reading_id WHERE h.id=%s""", (item_id,),
    ).fetchone()
    if row is None:
        raise DomainError(404, "Shift handover not found")
    return row


def related(conn, source_bake, destination_bake, reading_id):
    return (
        calendar.booking(conn, source_bake),
        calendar.booking(conn, destination_bake),
        measurements.reading(conn, reading_id),
    )


def list_handoffs(conn, code, work_day, state):
    if state:
        return conn.execute(
            "SELECT * FROM shift_handoffs WHERE oven_code=%s AND work_day=%s AND state=%s ORDER BY id DESC LIMIT 100",
            (code, work_day, state),
        ).fetchall()
    return conn.execute(
        "SELECT * FROM shift_handoffs WHERE oven_code=%s AND work_day=%s ORDER BY id DESC LIMIT 100",
        (code, work_day),
    ).fetchall()
