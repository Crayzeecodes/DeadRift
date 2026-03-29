"""Tests for PR generator — dry run and body generation."""
from deadrift.models import Symbol, SymbolKind
from deadrift.reporters.pr_generator import _build_pr_body, PRGenerator


def make_sym(name, score=85.0, callers=None, ticket_refs=None, tickets_open=None, traffic=0):
    s = Symbol(name=name, kind=SymbolKind.FUNCTION, file="src/services.py", line=10,
               callers=callers or [], ticket_refs=ticket_refs or [],
               tickets_open=tickets_open, traffic_calls=traffic)
    s.confidence_score = score
    return s


def test_pr_body_contains_symbol_names():
    syms = [make_sym("legacy_export"), make_sym("old_migration")]
    body = _build_pr_body(syms)
    assert "legacy_export" in body
    assert "old_migration" in body


def test_pr_body_contains_evidence_table():
    syms = [make_sym("dead_fn")]
    body = _build_pr_body(syms)
    assert "| Symbol |" in body
    assert "Score" in body


def test_pr_body_contains_review_instructions():
    syms = [make_sym("dead_fn")]
    body = _build_pr_body(syms)
    assert "Merge" in body
    assert "Close" in body
    assert "deadrift: keep" in body


def test_dry_run_returns_summary():
    pr = PRGenerator(token="fake", repo="owner/repo")
    syms = [make_sym("legacy_export"), make_sym("old_migration")]
    result = pr.create_pr(syms, dry_run=True)
    assert "DRY RUN" in result
    assert "legacy_export" in result
    assert "old_migration" in result


def test_dry_run_shows_symbol_count():
    pr = PRGenerator(token="fake", repo="owner/repo")
    syms = [make_sym(f"fn_{i}") for i in range(5)]
    result = pr.create_pr(syms, dry_run=True)
    assert "5" in result


def test_pr_body_shows_no_callers_signal():
    syms = [make_sym("dead_fn", callers=[])]
    body = _build_pr_body(syms)
    assert "no callers" in body


def test_pr_body_shows_ticket_closed_signal():
    syms = [make_sym("dead_fn", tickets_open=False)]
    body = _build_pr_body(syms)
    assert "ticket closed" in body
