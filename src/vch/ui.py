"""Optional Gradio dashboard that delegates all work to the VCH backend."""

import io
import sys
from contextlib import redirect_stderr, redirect_stdout
from threading import Lock
from typing import Any, Callable

from . import cli
from .config import load_database_path
from .database import VchDatabase
from .service import evaluation_summary
from .trends import trend_report

_operation_lock = Lock()


class UiUnavailableError(RuntimeError):
    """Raised when the optional dashboard dependency is not installed."""


def _load_gradio() -> Any:
    try:
        import gradio
    except ImportError as error:
        raise UiUnavailableError("Gradio is optional. Install it with: pip install -e \".[ui]\"") from error
    return gradio


def run_operation(arguments: list[str]) -> str:
    """Run one existing CLI action, preventing concurrent database writers."""
    if not _operation_lock.acquire(blocking=False):
        return "Another dashboard operation is running. Please wait for it to finish."
    output, errors = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(output), redirect_stderr(errors):
            exit_code = cli.main(arguments)
    except SystemExit as error:
        exit_code = int(error.code) if isinstance(error.code, int) else 1
    except Exception:
        return "Operation failed unexpectedly. Check the application logs and configuration."
    finally:
        _operation_lock.release()
    message = output.getvalue().strip() or errors.getvalue().strip() or "Operation completed."
    return f"[{ 'success' if exit_code == 0 else 'failed' }] {message}"


def dashboard_data(window_hours: int = 48) -> tuple[dict[str, object], list[list[object]], list[list[object]], dict[str, object]]:
    """Return persisted evidence for display without contacting a platform."""
    database = VchDatabase(load_database_path())
    database.initialize()
    coverage = evaluation_summary(database)
    report = trend_report(database, window_hours)
    posts = [
        [post["platform"], post["external_id"], post["url"], post["observation_count"], ", ".join(post["limitations"])]
        for post in report["posts"]
    ]
    topics = [
        [topic["topic"], topic["tracked_posts"], topic["comparable_posts"], topic["assessment"]]
        for topic in report["topics"]
    ]
    return coverage, posts, topics, report


def _refresh_dashboard(window_hours: int) -> tuple[dict[str, object], list[list[object]], list[list[object]], dict[str, object], str]:
    try:
        coverage, posts, topics, report = dashboard_data(window_hours)
        return coverage, posts, topics, report, "Loaded saved evidence; no platform collection was triggered."
    except Exception:
        return {}, [], [], {}, "Could not load dashboard data. Check the database path and configuration."


def build_dashboard() -> Any:
    """Create, but do not launch, the optional Gradio application."""
    gr = _load_gradio()
    with gr.Blocks(title="VCH-AGENT") as dashboard:
        gr.Markdown("# VCH-AGENT\nEvidence-based content intelligence from locally stored observations.")
        with gr.Tab("Overview"):
            hours = gr.Slider(minimum=1, maximum=168, value=48, step=1, label="Trend window (hours)")
            refresh = gr.Button("Refresh saved evidence")
            notice = gr.Textbox(label="Status", interactive=False)
            coverage = gr.JSON(label="Outcome coverage")
            posts = gr.Dataframe(headers=["Platform", "Content ID", "Source URL", "Observations", "Limitations"], interactive=False, label="Posts")
            topics = gr.Dataframe(headers=["Topic", "Tracked posts", "Comparable posts", "Assessment"], interactive=False, label="Topic evidence")
            raw_report = gr.JSON(label="Traceable trend report")
            refresh.click(_refresh_dashboard, inputs=hours, outputs=[coverage, posts, topics, raw_report, notice])
        with gr.Tab("Operations"):
            gr.Markdown("Operations run only after a button click and use the existing CLI configuration.")
            result = gr.Textbox(label="Operation result", lines=4, interactive=False)
            with gr.Row():
                harvest_reddit = gr.Button("Harvest Reddit")
                harvest_youtube = gr.Button("Harvest YouTube")
                scan_reddit = gr.Button("Scan Reddit")
                scan_youtube = gr.Button("Scan YouTube")
            with gr.Row():
                outcomes_24 = gr.Button("Collect 24h outcomes")
                outcomes_72 = gr.Button("Collect 72h outcomes")
                collect_trends = gr.Button("Run trend collection")
            harvest_reddit.click(lambda: run_operation(["harvest", "reddit"]), outputs=result)
            harvest_youtube.click(lambda: run_operation(["harvest", "youtube"]), outputs=result)
            scan_reddit.click(lambda: run_operation(["scan", "reddit"]), outputs=result)
            scan_youtube.click(lambda: run_operation(["scan", "youtube"]), outputs=result)
            outcomes_24.click(lambda: run_operation(["outcomes", "collect", "--horizon", "24h"]), outputs=result)
            outcomes_72.click(lambda: run_operation(["outcomes", "collect", "--horizon", "72h"]), outputs=result)
            collect_trends.click(lambda: run_operation(["trends", "collect"]), outputs=result)
    return dashboard


def main() -> int:
    """Launch the dashboard only when the explicit dashboard command is run."""
    try:
        build_dashboard().queue(default_concurrency_limit=1).launch()
    except UiUnavailableError as error:
        print(error, file=sys.stderr)
        return 1
    return 0
