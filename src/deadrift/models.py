from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class SymbolKind(str, Enum):
    FUNCTION = "function"
    CLASS    = "class"
    METHOD   = "method"
    ENDPOINT = "endpoint"


class Language(str, Enum):
    PYTHON  = "python"
    UNKNOWN = "unknown"


@dataclass
class Symbol:
    name:     str
    kind:     SymbolKind
    file:     str
    line:     int
    language: Language = Language.PYTHON

    # Static analysis — filled by ASTParser
    callers:         list[str] = field(default_factory=list)
    calls:           list[str] = field(default_factory=list)
    decorator_names: list[str] = field(default_factory=list)

    # Git signals — filled by GitAnalyzer
    last_modified_days: Optional[int] = None
    commit_count:       int = 0
    author_count:       int = 0
    ticket_refs:        list[str] = field(default_factory=list)

    # Ticket status — filled by GitHubConnector
    tickets_open: Optional[bool] = None

    # Traffic — filled by TrafficAnalyzer
    traffic_calls: Optional[int] = None

    # Suppression — user adds # deadrift: keep
    suppressed: bool = False

    # Score — filled by ConfidenceScorer
    confidence_score: Optional[float] = None

    @property
    def is_dead(self) -> bool:
        return (self.confidence_score or 0) >= 30

    @property
    def risk_label(self) -> str:
        s = self.confidence_score or 0
        if s >= 80: return "HIGH"
        if s >= 60: return "MEDIUM"
        if s >= 30: return "LOW"
        return "SAFE"


@dataclass
class ScanResult:
    path:          str
    symbols:       list[Symbol] = field(default_factory=list)
    total_scanned: int = 0
    errors:        list[str] = field(default_factory=list)

    @property
    def dead_symbols(self) -> list[Symbol]:
        return [s for s in self.symbols if s.is_dead and not s.suppressed]

    @property
    def high_confidence(self) -> list[Symbol]:
        return [s for s in self.dead_symbols if (s.confidence_score or 0) >= 80]
