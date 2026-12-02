"""Offline tests for leakage-safe Slice 8 dataset assembly and export."""

import csv
import io
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from vch.database import VchDatabase
from vch.dataset import DATASET_SCHEMA_VERSION, build_dataset, export_csv, export_json
from vch.domain import ContentItem, GrowthMetric, MetricSnapshot, OutcomeStatus, Platform, SemanticFeatures
from vch.service import calculate_growth


NOW = datetime(2026, 11, 1, tzinfo=timezone.utc)


class DatasetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.database = VchDatabase(Path(self.temp.name) / "vch.sqlite3")
        self.database.initialize()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _content(self, external_id: str = "post", platform: Platform = Platform.REDDIT) -> int:
        return self.database.store_content(ContentItem(external_id=external_id, platform=platform, title="Post", url=f"https://example.com/{external_id}", published_at=NOW - timedelta(days=1)))

    def _observed_outcome(self, content_id: int, feature_time: datetime = NOW - timedelta(minutes=1)) -> None:
        self.database.store_features(content_id, SemanticFeatures(hook=1, emotion=2, utility=3, surprise=4, controversy=5), "fixture-v1", feature_time)
        baseline = self.database.store_metric_snapshot(MetricSnapshot(content_id=content_id, platform=Platform.REDDIT, observed_at=NOW, collector_version="test", reddit_score=10))
        follow_up = self.database.store_metric_snapshot(MetricSnapshot(content_id=content_id, platform=Platform.REDDIT, observed_at=NOW + timedelta(hours=25), collector_version="test", reddit_score=15, role="follow_up"))
        outcome = self.database.get_or_create_outcome(content_id, 24, baseline)
        self.database.complete_outcome(outcome.model_copy(update={"status": OutcomeStatus.OBSERVED, "observed_at": follow_up.observed_at, "follow_up_snapshot_id": follow_up.id, "growth": calculate_growth(baseline, follow_up)}))

    def test_builds_leakage_safe_example_and_deterministic_exports(self) -> None:
        content_id = self._content()
        self._observed_outcome(content_id)
        result = build_dataset(self.database, 24)
        self.assertEqual(len(result.rows), 1)
        row = result.rows[0]
        self.assertEqual(row["prediction_cutoff_at"], NOW.isoformat())
        self.assertEqual(row["features"]["utility"], 3)
        self.assertEqual(row["outcome_growth"]["reddit_score"]["absolute_change"], 5)
        self.assertEqual(export_json(result), export_json(build_dataset(self.database, 24)))
        document = json.loads(export_json(result))
        self.assertEqual(document["schema_version"], DATASET_SCHEMA_VERSION)
        csv_rows = list(csv.DictReader(io.StringIO(export_csv(result))))
        self.assertEqual(csv_rows[0]["growth_reddit_score_absolute_change"], "5")

    def test_future_features_are_excluded_to_prevent_temporal_leakage(self) -> None:
        content_id = self._content()
        self._observed_outcome(content_id, NOW + timedelta(minutes=1))
        result = build_dataset(self.database, 24)
        self.assertEqual(result.rows, [])
        self.assertEqual(result.excluded, {"no_features_at_cutoff": 1})

    def test_pending_and_missing_labels_are_excluded_not_zeroed(self) -> None:
        content_id = self._content()
        baseline = self.database.store_metric_snapshot(MetricSnapshot(content_id=content_id, platform=Platform.REDDIT, observed_at=NOW, collector_version="test", reddit_score=0))
        self.database.get_or_create_outcome(content_id, 24, baseline)
        result = build_dataset(self.database, 24)
        self.assertEqual(result.rows, [])
        self.assertEqual(result.excluded, {"outcome_pending": 1})
        self.assertEqual(result.status()["training_suitability"], "not assessed")

    def test_snapshot_platform_mismatch_is_excluded(self) -> None:
        content_id = self._content()
        self.database.store_features(content_id, SemanticFeatures(hook=1, emotion=2, utility=3, surprise=4, controversy=5), "fixture-v1", NOW - timedelta(minutes=1))
        baseline = self.database.store_metric_snapshot(MetricSnapshot(content_id=content_id, platform=Platform.REDDIT, observed_at=NOW, collector_version="test", reddit_score=1))
        follow_up = self.database.store_metric_snapshot(MetricSnapshot(content_id=content_id, platform=Platform.YOUTUBE, observed_at=NOW + timedelta(hours=25), collector_version="test", youtube_view_count=10, role="follow_up"))
        outcome = self.database.get_or_create_outcome(content_id, 24, baseline)
        self.database.complete_outcome(outcome.model_copy(update={"status": OutcomeStatus.OBSERVED, "observed_at": follow_up.observed_at, "follow_up_snapshot_id": follow_up.id, "growth": {"youtube_view_count": GrowthMetric(baseline=1, follow_up=10, absolute_change=9)}}))
        self.assertEqual(build_dataset(self.database, 24).excluded, {"snapshot_platform_mismatch": 1})

    def test_other_horizons_do_not_enter_requested_export(self) -> None:
        content_id = self._content()
        self._observed_outcome(content_id)
        self.assertEqual(build_dataset(self.database, 72).rows, [])
