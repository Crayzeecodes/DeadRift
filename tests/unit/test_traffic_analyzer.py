"""Tests for nginx log traffic analyzer."""
import os
import tempfile
import pytest
from deadrift.connectors.traffic_analyzer import TrafficAnalyzer
from deadrift.models import Symbol, SymbolKind

SAMPLE_LOG = """127.0.0.1 - - [10/Oct/2024:13:55:36 -0700] "GET /api/v1/legacy-export HTTP/1.1" 200 1234
127.0.0.1 - - [10/Oct/2024:13:55:37 -0700] "POST /api/v1/legacy-export HTTP/1.1" 200 567
127.0.0.1 - - [10/Oct/2024:13:55:38 -0700] "GET /api/v1/calculate-tax HTTP/1.1" 200 89
127.0.0.1 - - [10/Oct/2024:13:55:39 -0700] "GET /api/v1/calculate-tax HTTP/1.1" 200 89
127.0.0.1 - - [10/Oct/2024:13:55:40 -0700] "GET /api/v1/calculate-tax HTTP/1.1" 200 89
127.0.0.1 - - [10/Oct/2024:13:55:41 -0700] "GET /health HTTP/1.1" 200 2
"""


def make_sym(name):
    return Symbol(name=name, kind=SymbolKind.FUNCTION, file="src/test.py", line=1)


def make_analyzer_with_log(content):
    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".log", delete=False)
    tmp.write(content)
    tmp.close()
    return TrafficAnalyzer(tmp.name), tmp.name


def test_parses_log_and_counts_hits():
    ta, path = make_analyzer_with_log(SAMPLE_LOG)
    ta.parse_log()
    assert ta._counts["/api/v1/legacy-export"] == 2
    assert ta._counts["/api/v1/calculate-tax"] == 3
    os.unlink(path)


def test_returns_none_before_parsing():
    ta = TrafficAnalyzer("/nonexistent/path.log")
    sym = make_sym("some_function")
    assert ta.get_traffic(sym) is None


def test_returns_zero_for_unknown_endpoint():
    ta, path = make_analyzer_with_log(SAMPLE_LOG)
    ta.parse_log()
    sym = make_sym("totally_unknown_function")
    result = ta.get_traffic(sym)
    assert result == 0
    os.unlink(path)


def test_matches_endpoint_via_normalize():
    ta, path = make_analyzer_with_log(SAMPLE_LOG)
    ta.parse_log()
    sym = make_sym("legacy_export")
    result = ta.get_traffic(sym)
    assert result == 2  # matched /api/v1/legacy-export
    os.unlink(path)


def test_enrich_all_sets_traffic_calls():
    ta, path = make_analyzer_with_log(SAMPLE_LOG)
    syms = [make_sym("legacy_export"), make_sym("calculate_tax"), make_sym("ghost_func")]
    enriched = ta.enrich_all(syms)
    assert enriched[0].traffic_calls == 2
    assert enriched[1].traffic_calls == 3
    assert enriched[2].traffic_calls == 0
    os.unlink(path)


def test_missing_log_file_returns_none():
    ta = TrafficAnalyzer("/does/not/exist.log")
    ta.parse_log()
    sym = make_sym("anything")
    assert ta.get_traffic(sym) is None
