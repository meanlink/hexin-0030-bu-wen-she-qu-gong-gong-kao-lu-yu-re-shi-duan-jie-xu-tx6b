from core.errors import DomainError
from domain.planning import calculate


def run(conn, kind, payload, job_id=None):
    if kind == "fit_preheat_handover":
        return calculate(conn, payload["id"], job_id=job_id)
    raise DomainError(400, "Unknown worker calculation")
