"""Offline tests for the optional dashboard adapter without requiring Gradio."""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from vch.database import VchDatabase
from vch.domain import ContentItem, MetricSnapshot, Platform
from vch import ui


NOW = datetime(2026, 10, 4, tzinfo=timezone.utc)


class DashboardAdapterTests(unittest.TestCase):
    def test_dashboard_data_uses_saved_evidence_without_collecting(self) -> None:
        observed_at = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vch.sqlite3"
            database = VchDatabase(path)
            database.initialize()
            content_id = database.store_content(ContentItem(external_id="post", platform=Platform.REDDIT, title="Post", url="https://reddit.com/post", published_at=observed_at - timedelta(days=1), community_or_channel="python"))
            database.store_metric_snapshot(MetricSnapshot(content_id=content_id, platform=Platform.REDDIT, observed_at=observed_at - timedelta(hours=24), collector_version="test", reddit_score=4))
            database.store_metric_snapshot(MetricSnapshot(content_id=content_id, platform=Platform.REDDIT, observed_at=observed_at, collector_version="test", reddit_score=8, role="follow_up"))
            with patch("vch.ui.load_database_path", return_value=path):
                coverage, posts, topics, report = ui.dashboard_data(48)

        self.assertEqual(coverage["tracked_content"], 1)
        self.assertEqual(posts[0][1], "post")
        self.assertEqual(topics[0][0], "python")
        self.assertEqual(report["posts"][0]["comparisons"][0]["absolute_change"], 4)

    def test_operation_delegates_to_existing_cli_and_captures_output(self) -> None:
        def command(arguments: list[str]) -> int:
            print(f"completed {' '.join(arguments)}")
            return 0

        with patch("vch.ui.cli.main", side_effect=command) as main:
            result = ui.run_operation(["trends", "collect"])

        self.assertEqual(result, "[success] completed trends collect")
        main.assert_called_once_with(["trends", "collect"])

    def test_unexpected_operation_failure_is_sanitized(self) -> None:
        with patch("vch.ui.cli.main", side_effect=RuntimeError("secret token")):
            result = ui.run_operation(["harvest", "reddit"])
        self.assertNotIn("secret token", result)
        self.assertIn("failed unexpectedly", result)

    def test_concurrent_operation_is_rejected(self) -> None:
        self.assertTrue(ui._operation_lock.acquire(blocking=False))
        try:
            self.assertIn("Another dashboard operation", ui.run_operation(["trends", "collect"]))
        finally:
            ui._operation_lock.release()
