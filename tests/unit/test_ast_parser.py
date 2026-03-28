"""Tests for AST parser."""
import os
import pytest
from deadrift.core.ast_parser import PythonASTParser
from deadrift.models import SymbolKind, Language

FIXTURE_DIR = os.path.join(
    os.path.dirname(__file__), "..", "fixtures", "sample_project"
)


def test_parse_directory_returns_symbols():
    parser = PythonASTParser()
    result = parser.parse_directory(FIXTURE_DIR)
    assert len(result.symbols) > 0


def test_detects_functions():
    parser = PythonASTParser()
    result = parser.parse_directory(FIXTURE_DIR)
    names = [s.name for s in result.symbols]
    assert "calculate_tax" in names
    assert "legacy_export_csv" in names


def test_suppressed_symbol():
    parser = PythonASTParser()
    result = parser.parse_directory(FIXTURE_DIR)
    suppressed = [s for s in result.symbols if s.name == "emergency_rollback"]
    assert suppressed, "emergency_rollback should be found"
    assert suppressed[0].suppressed is True


def test_call_graph_built():
    parser = PythonASTParser()
    result = parser.parse_directory(FIXTURE_DIR)
    tax_sym = next((s for s in result.symbols if s.name == "calculate_tax"), None)
    assert tax_sym is not None
    assert "process_order" in tax_sym.callers


def test_language_is_python():
    parser = PythonASTParser()
    result = parser.parse_directory(FIXTURE_DIR)
    for sym in result.symbols:
        assert sym.language == Language.PYTHON


def test_file_paths_set():
    parser = PythonASTParser()
    result = parser.parse_directory(FIXTURE_DIR)
    for sym in result.symbols:
        assert sym.file.endswith(".py")


def test_line_numbers_positive():
    parser = PythonASTParser()
    result = parser.parse_directory(FIXTURE_DIR)
    for sym in result.symbols:
        assert sym.line >= 1


def test_total_scanned_increments():
    parser = PythonASTParser()
    result = parser.parse_directory(FIXTURE_DIR)
    assert result.total_scanned >= 1