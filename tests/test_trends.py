"""Offline evidence-report tests for Slice 6."""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from vch.database import VchDatabase
from vch.domain import ContentItem, MetricSnapshot, Platform
from vch.trends import TrendCollectionService, compare_metric, trend_report


NOW = datetime(2026, 10, 3, tzinfo=timezone.utc)


class TrendTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.db = VchDatabase(Path(self.temp.name) / "test.sqlite3")
        self.db.initialize()
        self.id = self.db.store_content(ContentItem(external_id="post", platform=Platform.REDDIT, title="Post", url="https://reddit.com/post", published_at=NOW - timedelta(days=2), community_or_channel="python"))
        self.first = self.db.store_metric_snapshot(MetricSnapshot(content_id=self.id, platform=Platform.REDDIT, observed_at=NOW - timedelta(hours=24), collector_version="test", reddit_score=10))

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_comparison_handles_growth_zero_and_invalid_order(self) -> None:
        later = MetricSnapshot(content_id=self.id, platform=Platform.REDDIT, observed_at=NOW, collector_version="test", reddit_score=15)
        self.assertEqual(compare_metric("reddit_score", self.first, later)["percentage_change"], 50)
        zero = self.first.model_copy(update={"reddit_score": 0})
        self.assertIsNone(compare_metric("reddit_score", zero, later)["percentage_change"])
        self.assertFalse(compare_metric("reddit_score", later, self.first)["available"])

    def test_report_never_invents_history_and_has_topic_evidence(self) -> None:
        report = trend_report(self.db, 48, NOW)
        self.assertEqual(report["posts"][0]["limitations"], ["insufficient_observations"])
        self.db.store_metric_snapshot(MetricSnapshot(content_id=self.id, platform=Platform.REDDIT, observed_at=NOW, collector_version="test", reddit_score=20, role="follow_up"))
        report = trend_report(self.db, 48, NOW)
        self.assertEqual(report["posts"][0]["comparisons"][0]["absolute_change"], 10)
        self.assertEqual(report["topics"][0]["assessment"], "insufficient evidence")

    def test_twelve_hour_cycle_skips_recent_and_appends_due_observation(self) -> None:
        class Collector:
            def collect(_, content_id, baseline):
                return MetricSnapshot(content_id=content_id, platform=Platform.REDDIT, observed_at=NOW, collector_version="fake", reddit_score=12)
        result = TrendCollectionService(self.db, Collector(), lambda: NOW).collect_due()
        self.assertEqual(result.collected, 1)
        self.assertEqual(len(self.db.list_metric_snapshots(self.id)), 2)
        self.assertEqual(TrendCollectionService(self.db, Collector(), lambda: NOW).collect_due().skipped, 1)

    def test_youtube_content_is_skipped_without_reddit_snapshot(self) -> None:
        youtube_id = self.db.store_content(ContentItem(external_id="video", platform=Platform.YOUTUBE, title="Video", url="https://youtube.com/watch?v=video", published_at=NOW - timedelta(days=2)))
        self.db.store_metric_snapshot(MetricSnapshot(content_id=youtube_id, platform=Platform.YOUTUBE, observed_at=NOW - timedelta(hours=24), collector_version="test", youtube_view_count=5))

        class Collector:
            def collect(_, content_id, baseline):
                return MetricSnapshot(content_id=content_id, platform=Platform.REDDIT, observed_at=NOW, collector_version="fake", reddit_score=12)

        result = TrendCollectionService(self.db, Collector(), lambda: NOW).collect_due()
        self.assertEqual(result.skipped, 1)
        self.assertEqual(len(self.db.list_metric_snapshots(youtube_id)), 1)
        self.assertEqual(self.db.list_metric_snapshots(youtube_id)[0].platform, Platform.YOUTUBE)

    def test_failed_snapshot_retries_before_twelve_hours(self) -> None:
        class FlakyCollector:
            calls = 0
            def collect(self, content_id, baseline):
                self.calls += 1
                if self.calls == 1:
                    return MetricSnapshot(content_id=content_id, platform=Platform.REDDIT, observed_at=NOW, collector_version="fake", status="failed", error_message="collection_error")
                return MetricSnapshot(content_id=content_id, platform=Platform.REDDIT, observed_at=NOW + timedelta(hours=1), collector_version="fake", reddit_score=12)

        collector = FlakyCollector()
        first = TrendCollectionService(self.db, collector, lambda: NOW).collect_due()
        second = TrendCollectionService(self.db, collector, lambda: NOW + timedelta(hours=1)).collect_due()
        self.assertEqual(first.failed, 1)
        self.assertEqual(second.collected, 1)
        self.assertEqual(collector.calls, 2)

    def test_collector_exception_is_persisted_and_does_not_block_retry(self) -> None:
        class FlakyCollector:
            calls = 0
            def collect(self, content_id, baseline):
                self.calls += 1
                if self.calls == 1:
                    raise OSError("network unavailable")
                return MetricSnapshot(content_id=content_id, platform=Platform.REDDIT, observed_at=NOW + timedelta(hours=1), collector_version="fake", reddit_score=12)

        collector = FlakyCollector()
        first = TrendCollectionService(self.db, collector, lambda: NOW).collect_due()
        failure = self.db.list_metric_snapshots(self.id)[-1]
        second = TrendCollectionService(self.db, collector, lambda: NOW + timedelta(hours=1)).collect_due()
        self.assertEqual(first.failed, 1)
        self.assertEqual(failure.status.value, "failed")
        self.assertEqual(failure.error_message, "collection_error")
        self.assertEqual(second.collected, 1)

    def test_partial_failure_does_not_discard_other_collection(self) -> None:
        other_id = self.db.store_content(ContentItem(external_id="other", platform=Platform.REDDIT, title="Other", url="https://reddit.com/other", published_at=NOW - timedelta(days=2), community_or_channel="python"))
        self.db.store_metric_snapshot(MetricSnapshot(content_id=other_id, platform=Platform.REDDIT, observed_at=NOW - timedelta(hours=24), collector_version="test", reddit_score=4))

        class Collector:
            def collect(_, content_id, baseline):
                if content_id == self.id:
                    raise OSError("network unavailable")
                return MetricSnapshot(content_id=content_id, platform=Platform.REDDIT, observed_at=NOW, collector_version="fake", reddit_score=8)

        result = TrendCollectionService(self.db, Collector(), lambda: NOW).collect_due()
        self.assertEqual((result.collected, result.failed), (1, 1))
        self.assertEqual(self.db.list_metric_snapshots(other_id)[-1].reddit_score, 8)

    def test_topic_evidence_is_grouped_by_metric_and_includes_intervals(self) -> None:
        second_id = self.db.store_content(ContentItem(external_id="second", platform=Platform.REDDIT, title="Second", url="https://reddit.com/second", published_at=NOW - timedelta(days=2), community_or_channel="python"))
        self.db.store_metric_snapshot(MetricSnapshot(content_id=second_id, platform=Platform.REDDIT, observed_at=NOW - timedelta(hours=12), collector_version="test", reddit_comment_count=2))
        self.db.store_metric_snapshot(MetricSnapshot(content_id=second_id, platform=Platform.REDDIT, observed_at=NOW, collector_version="test", reddit_comment_count=5, role="follow_up"))
        self.db.store_metric_snapshot(MetricSnapshot(content_id=self.id, platform=Platform.REDDIT, observed_at=NOW, collector_version="test", reddit_score=20, role="follow_up"))
        topic = trend_report(self.db, 48, NOW)["topics"][0]
        self.assertIn("reddit_score", topic["metric_evidence"])
        self.assertIn("reddit_comment_count", topic["metric_evidence"])
        self.assertEqual(topic["metric_evidence"]["reddit_comment_count"]["interval_hours"], {"min": 12.0, "max": 12.0})
        self.assertEqual(topic["assessment"], "insufficient evidence")

    def test_topic_does_not_label_mixed_intervals_as_increasing(self) -> None:
        second_id = self.db.store_content(ContentItem(external_id="second-score", platform=Platform.REDDIT, title="Second", url="https://reddit.com/second-score", published_at=NOW - timedelta(days=2), community_or_channel="python"))
        self.db.store_metric_snapshot(MetricSnapshot(content_id=second_id, platform=Platform.REDDIT, observed_at=NOW - timedelta(hours=12), collector_version="test", reddit_score=2))
        self.db.store_metric_snapshot(MetricSnapshot(content_id=second_id, platform=Platform.REDDIT, observed_at=NOW, collector_version="test", reddit_score=5, role="follow_up"))
        self.db.store_metric_snapshot(MetricSnapshot(content_id=self.id, platform=Platform.REDDIT, observed_at=NOW, collector_version="test", reddit_score=20, role="follow_up"))
        metric = trend_report(self.db, 48, NOW)["topics"][0]["metric_evidence"]["reddit_score"]
        self.assertEqual(metric["interval_hours"], {"min": 12.0, "max": 24.0})
        self.assertFalse(metric["interval_consistent"])
        self.assertEqual(trend_report(self.db, 48, NOW)["topics"][0]["assessment"], "insufficient evidence")

    def test_report_is_json_serializable_with_traceable_post_evidence(self) -> None:
        self.db.store_metric_snapshot(MetricSnapshot(content_id=self.id, platform=Platform.REDDIT, observed_at=NOW, collector_version="refresh", reddit_score=20, role="follow_up"))
        report = trend_report(self.db, 48, NOW)
        comparison = report["posts"][0]["comparisons"][0]
        self.assertEqual(report["posts"][0]["url"], "https://reddit.com/post")
        self.assertEqual(comparison["provenance"], ["test", "refresh"])
        self.assertIn('"generated_at"', json.dumps(report, sort_keys=True))
