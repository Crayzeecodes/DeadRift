from __future__ import annotations
from ..models import Symbol

WEIGHTS = {
    "no_callers":     30,
    "no_traffic":     25,
    "old_code":       15,
    "ticket_closed":  20,
    "no_ticket_ref":   5,
}

PENALTY_TRAFFIC_ACTIVE = 60
PENALTY_HAS_CALLERS    = 40


def score_symbol(symbol: Symbol) -> float:
    if symbol.suppressed:
        return 0.0

    score = 0.0

    if symbol.traffic_calls is not None:
        if symbol.traffic_calls > 100:
            return 0.0
        elif symbol.traffic_calls == 0:
            score += WEIGHTS["no_traffic"]
    else:
        score += WEIGHTS["no_traffic"] * 0.4

    if not symbol.callers:
        score += WEIGHTS["no_callers"]
    else:
        score -= PENALTY_HAS_CALLERS

    if symbol.last_modified_days is not None:
        if symbol.last_modified_days > 365:
            score += WEIGHTS["old_code"]
        elif symbol.last_modified_days > 180:
            score += WEIGHTS["old_code"] * 0.5

    if symbol.tickets_open is False:
        score += WEIGHTS["ticket_closed"]
    elif not symbol.ticket_refs:
        score += WEIGHTS["no_ticket_ref"]

    return round(min(max(score, 0.0), 100.0), 1)


def score_all(symbols: list[Symbol]) -> list[Symbol]:
    for sym in symbols:
        sym.confidence_score = score_symbol(sym)
    return symbols
