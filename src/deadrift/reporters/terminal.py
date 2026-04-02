from __future__ import annotations
from rich.console import Console
from rich.table import Table
from rich import box
from ..models import ScanResult

console = Console()
RISK_COLORS = {"HIGH": "red", "MEDIUM": "yellow", "LOW": "cyan", "SAFE": "green"}


def print_scan_result(result: ScanResult) -> None:
    flagged = sorted(
        [s for s in result.symbols if not s.suppressed],
        key=lambda s: s.confidence_score or 0,
        reverse=True,
    )

    console.print("")
    console.print("[bold]deadrift[/bold] scanned [cyan]" + result.path + "[/cyan]")
    console.print(
        "  " + str(result.total_scanned) + " files · "
        + str(len(result.symbols)) + " symbols above threshold · "
        + "[red]" + str(len(flagged)) + " flagged[/red]"
    )
    console.print("")

    if not flagged:
        console.print("[green]No dead code found above threshold.[/green]")
        console.print("")
        return

    table = Table(box=box.ROUNDED, show_header=True, header_style="bold")
    table.add_column("Risk",    width=8)
    table.add_column("Score",   width=7)
    table.add_column("Symbol",  width=28)
    table.add_column("File",    width=30)
    table.add_column("Signals", width=45)

    for sym in flagged:
        score = sym.confidence_score or 0
        label = sym.risk_label
        color = RISK_COLORS.get(label, "white")

        signals = []
        if not sym.callers:
            signals.append("no callers")
        if sym.traffic_calls == 0:
            signals.append("zero traffic")
        elif sym.traffic_calls is None:
            signals.append("no traffic data")
        if sym.last_modified_days and sym.last_modified_days > 180:
            signals.append("untouched " + str(sym.last_modified_days) + "d")
        if sym.tickets_open is False:
            signals.append("ticket closed")
        elif not sym.ticket_refs:
            signals.append("no ticket ref")

        short_file = sym.file.split("/src/")[-1] if "/src/" in sym.file else sym.file

        table.add_row(
            "[" + color + "]" + label + "[/" + color + "]",
            "[" + color + "]" + str(int(score)) + "%[/" + color + "]",
            sym.name,
            short_file,
            ", ".join(signals) or "-",
        )

    console.print(table)
    console.print("")
