"""Sample project for testing deadrift."""
from datetime import datetime


def calculate_tax(amount: float, region: str) -> float:
    """Calculate tax - actively used by process_order."""
    rates = {"US": 0.08, "UK": 0.20, "IN": 0.18}
    return amount * rates.get(region, 0.1)


def process_order(order_id: str) -> dict:
    """Process an order - calls calculate_tax."""
    tax = calculate_tax(100.0, "US")
    return {"order_id": order_id, "tax": tax, "timestamp": datetime.now().isoformat()}


# deadrift: keep
def emergency_rollback() -> None:
    """Fallback handler - suppressed from deadrift intentionally."""
    pass


def legacy_export_csv(data: list) -> str:
    """Old CSV export - never called anywhere, no ticket."""
    rows = [",".join(str(v) for v in row) for row in data]
    return "\n".join(rows)


def old_migration_helper(user_id: int) -> None:
    """Migration helper from 2022 - completely orphaned."""
    print(f"Migrating user {user_id}")


class LegacyReportBuilder:
    """Old report builder - no callers, no ticket."""

    def build(self) -> str:
        return "report"

    def export(self) -> None:
        pass
