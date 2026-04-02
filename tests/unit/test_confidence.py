"""Tests for confidence scorer."""
import pytest
from deadrift.models import Symbol, SymbolKind, Language
from deadrift.scoring.confidence import score_symbol, score_all


def make_sym(**kwargs) -> Symbol:
    defaults = dict(
        name="test_fn",
        kind=SymbolKind.FUNCTION,
        file="src/test.py",
        line=1,
    )
    defaults.update(kwargs)
    return Symbol(**defaults)


def test_suppressed_always_zero():
    sym = make_sym(suppressed=True, callers=[], traffic_calls=0)
    assert score_symbol(sym) == 0.0


def test_active_traffic_crushes_score():
    sym = make_sym(traffic_calls=1000, callers=[])
    assert score_symbol(sym) == 0.0


def test_zero_traffic_raises_score():
    sym_no_traffic = make_sym(traffic_calls=None)
    sym_zero_traffic = make_sym(traffic_calls=0)
    assert score_symbol(sym_zero_traffic) > score_symbol(sym_no_traffic)


def test_no_callers_raises_score():
    sym_with = make_sym(callers=["some_caller"])
    sym_without = make_sym(callers=[])
    assert score_symbol(sym_without) > score_symbol(sym_with)


def test_old_code_raises_score():
    recent = make_sym(last_modified_days=10, callers=[])
    old = make_sym(last_modified_days=400, callers=[])
    assert score_symbol(old) > score_symbol(recent)


def test_closed_ticket_raises_score():
    open_ticket = make_sym(tickets_open=True, callers=[])
    closed_ticket = make_sym(tickets_open=False, callers=[])
    assert score_symbol(closed_ticket) > score_symbol(open_ticket)


def test_score_clamped_0_to_100():
    sym = make_sym(callers=[], traffic_calls=0, last_modified_days=500, tickets_open=False)
    s = score_symbol(sym)
    assert 0.0 <= s <= 100.0


def test_dead_code_scores_higher_than_live():
    dead = make_sym(name="dead_fn", callers=[], traffic_calls=0, last_modified_days=400)
    live = make_sym(name="live_fn", callers=["caller_a"], traffic_calls=5000)
    assert score_symbol(dead) > score_symbol(live)


def test_score_all_sets_confidence_score():
    syms = [make_sym(name=f"fn_{i}") for i in range(3)]
    scored = score_all(syms)
    for s in scored:
        assert s.confidence_score is not None