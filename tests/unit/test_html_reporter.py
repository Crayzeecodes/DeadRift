"""Tests for HTML report generator."""
import os
import tempfile
from deadrift.models import ScanResult, Symbol, SymbolKind
from deadrift.reporters.html_reporter import generate_html_report
from deadrift.scoring.confidence import score_all


def make_result():
    syms = [
        Symbol(name="legacy_export_csv", kind=SymbolKind.FUNCTION,
               file="src/services.py", line=20, callers=[], ticket_refs=[]),
        Symbol(name="calculate_tax", kind=SymbolKind.FUNCTION,
               file="src/services.py", line=5, callers=["process_order"], ticket_refs=[]),
        Symbol(name="old_migration", kind=SymbolKind.FUNCTION,
               file="src/services.py", line=35, callers=[], ticket_refs=[],
               tickets_open=False, traffic_calls=0),
    ]
    syms = score_all(syms)
    result = ScanResult(path="/tmp/test_project", total_scanned=1, symbols=syms)
    return result


def test_generates_html_file():
    result = make_result()
    with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as f:
        path = f.name
    generate_html_report(result, path)
    assert os.path.exists(path)
    content = open(path).read()
    assert "deadrift" in content
    assert "legacy_export_csv" in content
    os.unlink(path)


def test_html_contains_all_symbols():
    result = make_result()
    with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as f:
        path = f.name
    generate_html_report(result, path)
    content = open(path).read()
    assert "legacy_export_csv" in content
    assert "old_migration" in content
    os.unlink(path)


def test_html_contains_risk_badges():
    result = make_result()
    with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as f:
        path = f.name
    generate_html_report(result, path)
    content = open(path).read()
    assert "badge" in content
    assert "LOW" in content or "MEDIUM" in content or "HIGH" in content
    os.unlink(path)


def test_html_contains_stats():
    result = make_result()
    with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as f:
        path = f.name
    generate_html_report(result, path)
    content = open(path).read()
    assert "Files Scanned" in content
    assert "Symbols Found" in content
    os.unlink(path)


def test_html_has_filter_buttons():
    result = make_result()
    with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as f:
        path = f.name
    generate_html_report(result, path)
    content = open(path).read()
    assert "filterTable" in content
    os.unlink(path)
