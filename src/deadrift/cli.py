from __future__ import annotations
import json
import re
import sys
from pathlib import Path
from typing import Optional
import typer
from rich.console import Console
from rich.table import Table
from rich import box
from .core.ast_parser import PythonASTParser
from .core.git_analyzer import GitAnalyzer
from .connectors.github_connector import GitHubConnector
from .connectors.traffic_analyzer import TrafficAnalyzer
from .scoring.confidence import score_all
from .reporters.terminal import print_scan_result
from .reporters.html_reporter import generate_html_report


def version_callback(value: bool):
    if value:
        import deadrift
        print("deadrift v" + deadrift.__version__)
        raise typer.Exit()


app = typer.Typer(
    name="deadrift",
    help="Find every piece of code your team is afraid to delete.",
    add_completion=False,
)
console = Console()


@app.callback()
def main_callback(
    version: bool = typer.Option(
        None, "--version", "-v",
        callback=version_callback,
        is_eager=True,
        help="Show version and exit.",
    ),
):
    pass


def _run_pipeline(path, no_git, github_repo, github_token, traffic_log, threshold):
    target = str(Path(path).resolve())
    parser = PythonASTParser()
    result = parser.parse_directory(target)
    console.print("[dim]Found " + str(len(result.symbols)) + " symbols in "
                  + str(result.total_scanned) + " files[/dim]")

    if not no_git:
        analyzer = GitAnalyzer(target)
        if analyzer.available:
            result.symbols = analyzer.enrich_all(result.symbols)

    if github_repo:
        gh = GitHubConnector(repo=github_repo, token=github_token)
        result.symbols = gh.enrich_all(result.symbols)

    if traffic_log:
        ta = TrafficAnalyzer(log_path=traffic_log)
        result.symbols = ta.enrich_all(result.symbols)

    result.symbols = score_all(result.symbols)
    result.symbols = [s for s in result.symbols if (s.confidence_score or 0) >= threshold]
    return result, target


# ── AI comment detection ──────────────────────────────────────────────────────

# Patterns that identify AI-generated garbage comments.
# Only matches comment lines (start with #), never code.
_GARBAGE_PATTERNS: list[re.Pattern] = [
    # Confidence/quality claims
    re.compile(r"#.*\b(100\s*%|perfect(ly)?|fully\s+tested|working\s+fine|works?\s+(great|perfectly))\b", re.I),
    # AI authorship markers
    re.compile(r"#.*(ai[\s\-]*(generated|reviewed|written|created)|auto[\s\-]*generated)", re.I),
    re.compile(r"#.*(copilot|chatgpt|gpt[\s\-]*[34]?|claude[\s\-]*(generated|wrote))", re.I),
    # Suppression abuse
    re.compile(r"#.*(do\s+not\s+modify|don'?t\s+modify|no\s+changes?\s+needed)", re.I),
    # Hype phrases
    re.compile(r"#.*(best\s+(way|implementation|approach|practice)|optimized?\s+for\s+maximum)", re.I),
    re.compile(r"#.*(lgtm|looks?\s+good\s+to\s+me)\b", re.I),
    # Emoji-heavy comment lines (3+ emoji on a comment line = garbage)
    re.compile(r"#[^\n]*([🚀🎉✨💯🔥👍🤖⚡🌟💪🎯✅🏆😎🤩]{3,}|"
               r"(?:[🚀🎉✨💯🔥👍🤖⚡🌟💪🎯✅🏆😎🤩].*){3,})", re.U),
    # Inline trailing garbage (code followed by hype comment)
    re.compile(r".+#\s*(works?\s+(great|perfectly)|lgtm|perfect|100\s*%)[!.\s]*$", re.I),
]


def _is_garbage_comment(line: str) -> bool:
    """Return True only if this line is a garbage AI comment."""
    stripped = line.strip()
    # Must be a comment line or end with a trailing comment
    if not stripped:
        return False
    # Pure comment line
    is_comment_line = stripped.startswith("#")
    # Inline trailing comment (code + #)
    has_inline = "#" in stripped and not stripped.startswith("#")

    if not is_comment_line and not has_inline:
        return False

    return any(p.search(stripped) for p in _GARBAGE_PATTERNS)


@app.command()
def scan(
    path: str = typer.Argument(".", help="Path to scan"),
    no_git: bool = typer.Option(False, "--no-git"),
    threshold: int = typer.Option(30, "--threshold", "-t"),
    github_repo: Optional[str] = typer.Option(None, "--github-repo"),
    github_token: Optional[str] = typer.Option(None, "--github-token"),
    traffic_log: Optional[str] = typer.Option(None, "--traffic-log"),
    html: bool = typer.Option(False, "--html"),
    html_out: str = typer.Option("deadrift-report.html", "--html-out"),
    output_json: bool = typer.Option(False, "--json"),
):
    """Scan a codebase for dead code."""
    console.print("[dim]Scanning " + str(Path(path).resolve()) + "...[/dim]")
    result, _ = _run_pipeline(path, no_git, github_repo, github_token, traffic_log, threshold)

    if output_json:
        print(json.dumps([
            {"name": s.name, "score": s.confidence_score, "file": s.file,
             "line": s.line, "callers": s.callers}
            for s in result.symbols
        ], indent=2))
        return

    print_scan_result(result)

    if html:
        out = generate_html_report(result, html_out)
        console.print("[green]HTML report:[/green] " + out)


@app.command()
def prune(
    path: str = typer.Argument(".", help="Path to scan and prune"),
    no_git: bool = typer.Option(False, "--no-git"),
    threshold: int = typer.Option(30, "--threshold", "-t"),
    github_repo: Optional[str] = typer.Option(None, "--github-repo"),
    github_token: Optional[str] = typer.Option(None, "--github-token"),
    traffic_log: Optional[str] = typer.Option(None, "--traffic-log"),
    dry_run: bool = typer.Option(False, "--dry-run"),
):
    """
    Interactively review and remove dead code.

    For each flagged symbol choose:
      d = delete permanently
      c = comment out (reversible)
      k = suppress forever (# deadrift: keep)
      s = skip
    """
    console.print("[dim]Scanning " + str(Path(path).resolve()) + "...[/dim]")
    result, target = _run_pipeline(path, no_git, github_repo, github_token,
                                   traffic_log, threshold)

    candidates = [s for s in result.symbols if not s.suppressed]
    if not candidates:
        console.print("[green]Nothing to prune above " + str(threshold) + "% threshold.[/green]")
        return

    console.print("")
    console.print("[bold]Found " + str(len(candidates)) + " symbol(s) above "
                  + str(threshold) + "% confidence.[/bold]")

    if dry_run:
        console.print("[dim]DRY RUN — no files will be changed[/dim]")
    else:
        console.print("[dim]For each symbol:[/dim]  "
                      "[bold red]d[/bold red]=delete  "
                      "[bold yellow]c[/bold yellow]=comment out  "
                      "[bold cyan]k[/bold cyan]=keep (suppress)  "
                      "[dim]s[/dim]=skip")
    console.print("")

    deleted, commented, kept, skipped = [], [], [], []

    for i, sym in enumerate(sorted(candidates, key=lambda s: s.confidence_score or 0,
                                   reverse=True), start=1):
        score = sym.confidence_score or 0
        color = "red" if score >= 80 else "yellow" if score >= 60 else "cyan"

        console.print(
            "[dim](" + str(i) + "/" + str(len(candidates)) + ")[/dim]  "
            "[" + color + "][bold]" + str(int(score)) + "% confidence dead[/bold][/" + color + "]"
        )
        console.print("  [bold white]" + sym.name + "[/bold white]"
                      + "  [dim]" + sym.file + ":" + str(sym.line) + "[/dim]")

        signals = []
        if not sym.callers:            signals.append("no callers")
        if sym.traffic_calls == 0:     signals.append("zero traffic")
        if sym.tickets_open is False:  signals.append("ticket closed")
        elif not sym.ticket_refs:      signals.append("no ticket ref")
        if sym.last_modified_days and sym.last_modified_days > 180:
            signals.append("untouched " + str(sym.last_modified_days) + "d")
        if signals:
            console.print("  [dim]Evidence: " + ", ".join(signals) + "[/dim]")

        if dry_run:
            console.print("  [dim]-> Would prompt: [d]elete / [c]omment / [k]eep / [s]kip[/dim]")
            console.print("")
            continue

        while True:
            try:
                raw = input("  Action [d/c/k/s] (default=s): ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                console.print("\n[yellow]Interrupted.[/yellow]")
                _print_prune_summary(deleted, commented, kept, skipped)
                return
            if raw == "":
                raw = "s"
            if raw in ("d", "c", "k", "s"):
                break
            console.print("  [red]Enter d, c, k, or s.[/red]")

        if raw == "d":
            if _delete_symbol(sym):
                deleted.append(sym.name)
                console.print("  [red]Deleted[/red] " + sym.name)
            else:
                skipped.append(sym.name)
                console.print("  [yellow]Could not delete — skipped[/yellow]")
        elif raw == "c":
            if _comment_symbol(sym):
                commented.append(sym.name)
                console.print("  [yellow]Commented out[/yellow] " + sym.name)
            else:
                skipped.append(sym.name)
                console.print("  [yellow]Could not comment — skipped[/yellow]")
        elif raw == "k":
            _suppress_symbol(sym)
            kept.append(sym.name)
            console.print("  [cyan]Suppressed[/cyan] " + sym.name + " [dim](# deadrift: keep added)[/dim]")
        else:
            skipped.append(sym.name)
            console.print("  [dim]Skipped[/dim]")

        console.print("")

    _print_prune_summary(deleted, commented, kept, skipped)


def _print_prune_summary(deleted, commented, kept, skipped):
    console.print("[bold]Summary[/bold]")
    if deleted:
        console.print("  [red]Deleted (" + str(len(deleted)) + "):[/red]   " + ", ".join(deleted))
    if commented:
        console.print("  [yellow]Commented (" + str(len(commented)) + "):[/yellow] " + ", ".join(commented))
    if kept:
        console.print("  [cyan]Kept (" + str(len(kept)) + "):[/cyan]      " + ", ".join(kept))
    if skipped:
        console.print("  [dim]Skipped (" + str(len(skipped)) + "):[/dim]    " + ", ".join(skipped))


@app.command(name="clean-comments")
def clean_comments(
    path: str = typer.Argument(".", help="Path to clean"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview without removing"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation prompt"),
):
    """
    Remove AI-generated garbage comments from Python source files.

    Detects lines matching hype/AI patterns (not legitimate code comments).
    Always shows a preview and asks confirmation before removing anything.

    Examples of what gets removed:
      # This is 100% working and fully tested!
      # AI generated this perfectly — do not modify
      # LGTM 👍 👍 👍
      result = compute()  # works great! ✨
    """
    target = Path(path).resolve()
    py_files = [
        f for f in target.rglob("*.py")
        if ".venv" not in str(f) and "__pycache__" not in str(f)
    ]

    # First pass: collect all garbage without touching files
    findings: list[tuple[Path, list[tuple[int, str]], list[str]]] = []
    total_found = 0

    for filepath in sorted(py_files):
        try:
            raw = filepath.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        lines = raw.splitlines(keepends=True)
        clean_lines: list[str] = []
        removed: list[tuple[int, str]] = []

        for i, line in enumerate(lines, start=1):
            if _is_garbage_comment(line):
                removed.append((i, line.rstrip()))
            else:
                clean_lines.append(line)

        if removed:
            findings.append((filepath, removed, clean_lines))
            total_found += len(removed)

    if total_found == 0:
        console.print("[green]No garbage AI comments found.[/green]")
        return

    # Always show preview
    console.print("[bold]Found " + str(total_found) + " garbage comment(s) in "
                  + str(len(findings)) + " file(s):[/bold]\n")

    for filepath, removed, _ in findings:
        short = str(filepath.relative_to(target) if filepath.is_relative_to(target) else filepath.name)
        console.print("[yellow]" + short + "[/yellow]  (" + str(len(removed)) + " line(s))")
        for lineno, text in removed:
            console.print("  [dim]line " + str(lineno) + ":[/dim] " + text)
        console.print("")

    if dry_run:
        console.print("[dim][DRY RUN] No files changed. Remove --dry-run to act.[/dim]")
        return

    # Confirmation
    if not yes:
        console.print("[bold]Remove " + str(total_found) + " line(s)?[/bold]  "
                      "[dim]y=yes all  n=cancel  p=per-file[/dim]")
        try:
            choice = input("  Choice [y/n/p] (default=n): ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[yellow]Cancelled.[/yellow]")
            return

        if choice == "p":
            removed_total = 0
            for filepath, removed, clean_lines in findings:
                short = filepath.name
                console.print("[yellow]" + short + "[/yellow] — " + str(len(removed)) + " line(s)")
                try:
                    fc = input("  Remove from this file? [y/n] (default=n): ").strip().lower()
                except (EOFError, KeyboardInterrupt):
                    break
                if fc == "y":
                    filepath.write_text("".join(clean_lines), encoding="utf-8")
                    removed_total += len(removed)
                    console.print("  [green]Cleaned[/green] " + short)
                else:
                    console.print("  [dim]Skipped[/dim] " + short)
            console.print("\n[green]Removed " + str(removed_total) + " line(s).[/green]")
            return
        elif choice != "y":
            console.print("[yellow]Cancelled — no files changed.[/yellow]")
            return

    # Remove all
    for filepath, removed, clean_lines in findings:
        filepath.write_text("".join(clean_lines), encoding="utf-8")

    console.print("[green]Removed " + str(total_found) + " garbage comment line(s) from "
                  + str(len(findings)) + " file(s).[/green]")


@app.command()
def explain(
    symbol_name: str = typer.Argument(..., help="Symbol to explain"),
    path: str = typer.Option(".", "--path", "-p"),
    model: str = typer.Option("llama3", "--model", "-m",
                               help="Ollama model to use (default: llama3)"),
):
    """
    AI explanation of why a symbol is likely dead (runs locally via Ollama).

    Requires Ollama running locally: https://ollama.com
    Pull a model first:  ollama pull llama3

    No API keys. No cost. Fully local.
    """
    result, _ = _run_pipeline(path, no_git=True, github_repo=None,
                               github_token=None, traffic_log=None, threshold=0)
    found = [s for s in result.symbols if s.name == symbol_name]
    if not found:
        console.print("[red]Symbol not found: " + symbol_name + "[/red]")
        raise typer.Exit(1)

    sym = found[0]

    # Read the actual source of this symbol
    source_snippet = _extract_source(sym)

    # Build evidence summary
    evidence = []
    if not sym.callers:
        evidence.append("no callers found in the codebase")
    else:
        evidence.append("callers: " + ", ".join(sym.callers))
    if sym.traffic_calls == 0:
        evidence.append("zero production traffic")
    elif sym.traffic_calls is not None:
        evidence.append(str(sym.traffic_calls) + " traffic calls")
    if sym.tickets_open is False:
        evidence.append("linked ticket is CLOSED")
    elif sym.ticket_refs:
        evidence.append("ticket refs: " + ", ".join(sym.ticket_refs))
    if sym.last_modified_days:
        evidence.append("last modified " + str(sym.last_modified_days) + " days ago")

    score_val = int(sym.confidence_score or 0)

    prompt = (
        "You are a senior software engineer doing a code review.\n\n"
        "A dead code detector flagged this Python symbol as " + str(score_val) + "% likely dead.\n\n"
        "Symbol: " + sym.name + "\n"
        "File: " + sym.file + "\n"
        "Evidence: " + "; ".join(evidence) + "\n\n"
        "Source code:\n```python\n" + (source_snippet or "(could not extract source)") + "\n```\n\n"
        "In 3-5 sentences: explain WHY this is likely dead code, what risk exists in deleting it, "
        "and whether you recommend deleting, commenting out, or keeping it. Be direct and concrete."
    )

    console.print("")
    console.print("[bold]" + sym.name + "[/bold]  [red]" + str(score_val) + "% dead[/red]")
    console.print("[dim]Asking " + model + " via Ollama...[/dim]\n")

    try:
        import urllib.request
        import urllib.error

        payload = json.dumps({
            "model": model,
            "prompt": prompt,
            "stream": False,
        }).encode()

        req = urllib.request.Request(
            "http://localhost:11434/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read())
            explanation = data.get("response", "").strip()

        console.print("[bold cyan]AI Analysis:[/bold cyan]")
        console.print(explanation)
        console.print("")

    except Exception as e:
        err = str(e)
        if "111" in err or "Connection refused" in err or "urlopen" in err.lower():
            console.print("[red]Ollama is not running.[/red]")
            console.print("[dim]Start it with:  ollama serve")
            console.print("Pull a model with: ollama pull llama3[/dim]")
        else:
            console.print("[red]Error: " + err + "[/red]")
        raise typer.Exit(1)


def _extract_source(sym) -> str:
    """Extract the source lines for a symbol from its file."""
    try:
        filepath = Path(sym.file)
        if not filepath.exists():
            return ""
        lines = filepath.read_text(encoding="utf-8").splitlines()
        start = sym.line - 1
        end = start + 1
        while end < len(lines):
            line = lines[end]
            if line.strip() and not line[0].isspace():
                break
            end += 1
        # Cap at 40 lines to keep prompt manageable
        snippet_lines = lines[start:min(end, start + 40)]
        return "\n".join(snippet_lines)
    except Exception:
        return ""


@app.command()
def score(
    symbol_name: str = typer.Argument(..., help="Symbol name to inspect"),
    path: str = typer.Option(".", "--path", "-p"),
):
    """Show full confidence breakdown for a specific symbol."""
    result, _ = _run_pipeline(path, no_git=True, github_repo=None,
                               github_token=None, traffic_log=None, threshold=0)
    found = [s for s in result.symbols if s.name == symbol_name]
    if not found:
        names = [s.name for s in result.symbols[:8]]
        console.print("[red]Symbol not found: " + symbol_name + "[/red]")
        console.print("[dim]Available: " + ", ".join(names) + "...[/dim]")
        raise typer.Exit(1)

    sym = found[0]
    score_val = sym.confidence_score or 0
    color = "red" if score_val >= 60 else "yellow" if score_val >= 30 else "green"

    console.print("")
    console.print("[bold]" + sym.name + "[/bold]  ["
                  + color + "]" + str(int(score_val)) + "% confidence dead[/" + color + "]")
    console.print("  File:        " + sym.file + ":" + str(sym.line))
    console.print("  Kind:        " + str(sym.kind.value if hasattr(sym.kind, "value") else sym.kind))
    console.print("  Callers:     " + str(sym.callers or "none"))
    console.print("  Calls:       " + str(sym.calls or "none"))
    console.print("  Tickets:     " + str(sym.ticket_refs or "none"))
    console.print("  Suppressed:  " + str(sym.suppressed))
    traffic = str(sym.traffic_calls) if sym.traffic_calls is not None else "no data"
    console.print("  Traffic:     " + traffic)
    modified = (str(sym.last_modified_days) + "d ago") if sym.last_modified_days else "unknown"
    console.print("  Last git:    " + modified)
    console.print("")


@app.command()
def annotate(
    path: str = typer.Argument(".", help="Path to annotate"),
    threshold: int = typer.Option(30, "--threshold", "-t"),
    dry_run: bool = typer.Option(False, "--dry-run"),
):
    """Add # deadrift warning comments above dead code (non-destructive)."""
    result, _ = _run_pipeline(path, no_git=True, github_repo=None,
                               github_token=None, traffic_log=None, threshold=threshold)
    candidates = [s for s in result.symbols if not s.suppressed]
    if not candidates:
        console.print("[green]Nothing to annotate.[/green]")
        return

    for sym in candidates:
        comment = ("# deadrift: " + str(int(sym.confidence_score or 0))
                   + "% confidence dead | callers: " + str(sym.callers or "none") + "\n")
        if dry_run:
            console.print("[dim]Would annotate:[/dim] " + sym.name
                          + " (" + sym.file + ":" + str(sym.line) + ")")
        else:
            try:
                filepath = Path(sym.file)
                if not filepath.is_absolute():
                    continue
                lines = filepath.read_text().splitlines(keepends=True)
                lines.insert(sym.line - 1, comment)
                filepath.write_text("".join(lines))
                console.print("[green]Annotated[/green] " + sym.name)
            except Exception as e:
                console.print("[yellow]Warning: " + str(e) + "[/yellow]")


def _delete_symbol(sym) -> bool:
    try:
        filepath = Path(sym.file)
        if not filepath.is_absolute():
            return False
        lines = filepath.read_text(encoding="utf-8").splitlines(keepends=True)
        start = sym.line - 1
        if start >= len(lines):
            return False
        end = start + 1
        while end < len(lines):
            line = lines[end]
            if line.strip() and not line[0].isspace():
                break
            end += 1
        del lines[start:end]
        filepath.write_text("".join(lines), encoding="utf-8")
        return True
    except Exception as e:
        console.print("[yellow]Delete error: " + str(e) + "[/yellow]")
        return False


def _comment_symbol(sym) -> bool:
    try:
        filepath = Path(sym.file)
        if not filepath.is_absolute():
            return False
        lines = filepath.read_text(encoding="utf-8").splitlines(keepends=True)
        start = sym.line - 1
        if start >= len(lines):
            return False
        end = start + 1
        while end < len(lines):
            line = lines[end]
            if line.strip() and not line[0].isspace():
                break
            end += 1
        header = "# deadrift: commented out — " + str(int(sym.confidence_score or 0)) + "% dead\n"
        lines.insert(start, header)
        end += 1
        for i in range(start + 1, end):
            if not lines[i].startswith("#"):
                lines[i] = "# " + lines[i]
        filepath.write_text("".join(lines), encoding="utf-8")
        return True
    except Exception as e:
        console.print("[yellow]Comment error: " + str(e) + "[/yellow]")
        return False


def _suppress_symbol(sym) -> None:
    try:
        filepath = Path(sym.file)
        if not filepath.is_absolute():
            return
        lines = filepath.read_text(encoding="utf-8").splitlines(keepends=True)
        lines.insert(sym.line - 1, "# deadrift: keep\n")
        filepath.write_text("".join(lines), encoding="utf-8")
    except Exception as e:
        console.print("[yellow]Suppress error: " + str(e) + "[/yellow]")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
