from core.errors import DomainError
from domain import registry
from domain.contracts import BookingIn


def booking(conn, booking_id):
    row = conn.execute("SELECT * FROM bake_bookings WHERE id=%s", (booking_id,)).fetchone()
    if row is None:
        raise DomainError(404, "Bake booking not found")
    return row


def schedule(conn, code, work_day):
    registry.oven(conn, code)
    return conn.execute(
        "SELECT b.*,s.shift_code,s.steward FROM bake_bookings b JOIN oven_shifts s ON s.id=b.shift_id "
        "WHERE b.oven_code=%s AND b.work_day=%s ORDER BY b.start_min,b.id", (code, work_day),
    ).fetchall()


def overlaps(conn, code, work_day, start_min, end_min):
    return conn.execute(
        "SELECT id FROM bake_bookings WHERE oven_code=%s AND work_day=%s AND state<>'cancelled' "
        "AND start_min < %s AND end_min > %s ORDER BY start_min LIMIT 1",
        (code, work_day, end_min, start_min),
    ).fetchone()


def create(conn, body: BookingIn, user_id):
    shift = registry.shift(conn, body.shift_id)
    code, day = shift["oven_code"], shift["work_day"]
    registry.oven(conn, code, lock=True)
    if body.start_min < shift["start_min"] or body.end_min > shift["end_min"]:
        raise DomainError(409, "Baking interval must be within its duty shift")
    if overlaps(conn, code, day, body.start_min, body.end_min):
        raise DomainError(409, "Oven has a booking during that interval")
    signed_window = conn.execute(
        "SELECT h.id FROM shift_handoffs h JOIN bake_bookings b ON b.id=h.destination_bake "
        "JOIN bake_bookings source ON source.id=h.source_bake "
        "WHERE h.oven_code=%s AND h.work_day=%s AND h.state='signed' "
        "AND source.end_min < %s AND b.start_min > %s LIMIT 1",
        (code, day, body.end_min, body.start_min),
    ).fetchone()
    if signed_window:
        raise DomainError(409, "Interval would cross a signed cleanup and preheat handover")
    return conn.execute(
        "INSERT INTO bake_bookings(reference,oven_code,shift_id,work_day,start_min,end_min,target_c,"
        "load_trays,cleanup_min,recipe,created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (body.reference, code, body.shift_id, day, body.start_min, body.end_min, body.target_c,
         body.load_trays, body.cleanup_min, body.recipe, user_id),
    ).fetchone()


def finish(conn, booking_id, state):
    initial = booking(conn, booking_id)
    registry.oven(conn, initial["oven_code"], lock=True)
    current = booking(conn, booking_id)
    if current["state"] != "reserved":
        raise DomainError(409, "Only an active booking can change its reservation state")
    if state == "cancelled" and conn.execute(
        "SELECT id FROM shift_handoffs WHERE destination_bake=%s AND state='signed'", (booking_id,),
    ).fetchone():
        raise DomainError(409, "The receiving booking already has a signed handover")
    return conn.execute(
        "UPDATE bake_bookings SET state=%s WHERE id=%s RETURNING *", (state, booking_id),
    ).fetchone()
