from core.errors import DomainError
from domain.planning import calculate


def run(conn, kind, payload):
    if kind == "fit_preheat_handover":
        return calculate(conn, payload["id"])
    raise DomainError(400, "Unknown worker calculation")
