from __future__ import annotations
import json
from pathlib import Path
import typer
from rich.console import Console
from .core.ast_parser import PythonASTParser
from .core.git_analyzer import GitAnalyzer
from .scoring.confidence import score_all
from .reporters.terminal import print_scan_result

app = typer.Typer(
    name="deadrift",
    help="💀 Find every piece of code your team is afraid to delete.",
    add_completion=False,
)
console = Console()


@app.command()
def scan(
    path: str = typer.Argument(".", help="Path to scan"),
    no_git: bool = typer.Option(False, "--no-git", help="Skip git analysis"),
    threshold: int = typer.Option(50, "--threshold", "-t", help="Min score to show"),
    output_json: bool = typer.Option(False, "--json", help="Output raw JSON"),
):
    """Scan a codebase for dead code."""
    target = str(Path(path).resolve())
    console.print(f"[dim]Scanning {target}...[/dim]")

    parser = PythonASTParser()
    result = parser.parse_directory(target)

    if not no_git:
        analyzer = GitAnalyzer(target)
        if analyzer.available:
            result.symbols = analyzer.enrich_all(result.symbols)

    result.symbols = score_all(result.symbols)
    result.symbols = [s for s in result.symbols if (s.confidence_score or 0) >= threshold]

    if output_json:
        data = [{"name": s.name, "score": s.confidence_score, "file": s.file} for s in result.symbols]
        print(json.dumps(data, indent=2))
    else:
        print_scan_result(result)


@app.command()
def score(
    symbol_name: str = typer.Argument(..., help="Symbol name to score"),
    path: str = typer.Option(".", "--path", "-p"),
):
    """Show confidence breakdown for a specific symbol."""
    target = str(Path(path).resolve())
    parser = PythonASTParser()
    result = parser.parse_directory(target)
    result.symbols = score_all(result.symbols)
    found = [s for s in result.symbols if s.name == symbol_name]
    if not found:
        console.print(f"[red]Symbol '{symbol_name}' not found.[/red]")
        raise typer.Exit(1)
    sym = found[0]
    console.print(f"\n[bold]{sym.name}[/bold] — {sym.file}:{sym.line}")
    console.print(f"  Score:   [{'red' if sym.is_dead else 'green'}]{sym.confidence_score}%[/]")
    console.print(f"  Callers: {sym.callers or 'none'}")
    console.print(f"  Tickets: {sym.ticket_refs or 'none'}\n")


@app.command()
def annotate(
    path: str = typer.Argument(".", help="Path to annotate"),
    threshold: int = typer.Option(90, "--threshold", "-t"),
    dry_run: bool = typer.Option(False, "--dry-run"),
):
    """Add deadrift comments above dead code."""
    target = str(Path(path).resolve())
    parser = PythonASTParser()
    result = parser.parse_directory(target)
    result.symbols = score_all(result.symbols)
    candidates = [s for s in result.symbols if (s.confidence_score or 0) >= threshold]
    if not candidates:
        console.print("[green]Nothing to annotate above threshold.[/green]")
        return
    for sym in candidates:
        comment = f"# ⚠️  deadrift: {sym.confidence_score:.0f}% dead | callers: {sym.callers or 'none'}\n"
        if dry_run:
            console.print(f"[dim]Would annotate[/dim] {sym.name} at {sym.file}:{sym.line}")
        else:
            lines = Path(sym.file).read_text().splitlines(keepends=True)
            lines.insert(sym.line - 1, comment)
            Path(sym.file).write_text("".join(lines))
            console.print(f"[green]Annotated[/green] {sym.name}")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
