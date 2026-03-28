"""Tests for GitHub connector — uses mocking, no real API calls."""
import pytest
from unittest.mock import patch, MagicMock
from deadrift.connectors.github_connector import GitHubConnector
from deadrift.models import Symbol, SymbolKind


def make_sym(name="test_fn", ticket_refs=None):
    return Symbol(
        name=name,
        kind=SymbolKind.FUNCTION,
        file="src/test.py",
        line=1,
        ticket_refs=ticket_refs or [],
    )


def test_no_ticket_refs_leaves_tickets_open_none():
    gh = GitHubConnector(repo="owner/repo")
    sym = make_sym(ticket_refs=[])
    result = gh.enrich_symbol(sym)
    assert result.tickets_open is None


def test_closed_issue_sets_tickets_open_false():
    gh = GitHubConnector(repo="owner/repo")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"state": "closed", "number": 441}
    with patch("requests.get", return_value=mock_resp):
        sym = make_sym(ticket_refs=["#441"])
        result = gh.enrich_symbol(sym)
    assert result.tickets_open is False


def test_open_issue_sets_tickets_open_true():
    gh = GitHubConnector(repo="owner/repo")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"state": "open", "number": 42}
    with patch("requests.get", return_value=mock_resp):
        sym = make_sym(ticket_refs=["#42"])
        result = gh.enrich_symbol(sym)
    assert result.tickets_open is True


def test_404_issue_leaves_tickets_open_none():
    gh = GitHubConnector(repo="owner/repo")
    mock_resp = MagicMock()
    mock_resp.status_code = 404
    with patch("requests.get", return_value=mock_resp):
        sym = make_sym(ticket_refs=["#999"])
        result = gh.enrich_symbol(sym)
    assert result.tickets_open is None


def test_cache_avoids_duplicate_requests():
    gh = GitHubConnector(repo="owner/repo")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"state": "closed"}
    with patch("requests.get", return_value=mock_resp) as mock_get:
        sym1 = make_sym(ticket_refs=["#441"])
        sym2 = make_sym(name="other_fn", ticket_refs=["#441"])
        gh.enrich_symbol(sym1)
        gh.enrich_symbol(sym2)
        assert mock_get.call_count == 1  # cached on second call


def test_network_error_leaves_tickets_open_none():
    gh = GitHubConnector(repo="owner/repo")
    with patch("requests.get", side_effect=Exception("network error")):
        sym = make_sym(ticket_refs=["#441"])
        result = gh.enrich_symbol(sym)
    assert result.tickets_open is None
