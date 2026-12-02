"""Leakage-safe assembly and deterministic export of VCH training examples."""

import csv
import io
import json
from dataclasses import dataclass
from typing import Any

from .database import VchDatabase
from .domain import CollectionStatus, OutcomeStatus

DATASET_SCHEMA_VERSION = "vch-dataset-v1"
METRICS = (
    "reddit_score", "reddit_comment_count", "reddit_upvote_ratio",
    "youtube_view_count", "youtube_like_count", "youtube_comment_count",
)
FEATURES = ("hook", "emotion", "utility", "surprise", "controversy")


@dataclass(frozen=True)
class DatasetBuildResult:
    """Valid examples plus auditable counts for rows that could not be labeled."""

    horizon_hours: int
    rows: list[dict[str, Any]]
    excluded: dict[str, int]

    def status(self) -> dict[str, Any]:
        return {
            "schema_version": DATASET_SCHEMA_VERSION,
            "horizon_hours": self.horizon_hours,
            "eligible_examples": len(self.rows),
            "excluded_examples": sum(self.excluded.values()),
            "excluded_by_reason": dict(sorted(self.excluded.items())),
            "training_suitability": "not assessed",
            "note": "This export is evidence for future experiments, not a trained model or a training-suitability claim.",
        }


def build_dataset(database: VchDatabase, horizon_hours: int) -> DatasetBuildResult:
    """Build examples using only records available at the initial observation time."""
    if horizon_hours < 1:
        raise ValueError("horizon_hours must be positive.")
    content = {int(item["id"]): item for item in database.list_content_references()}
    rows: list[dict[str, Any]] = []
    excluded: dict[str, int] = {}
    for outcome in database.list_outcomes():
        if outcome.horizon_hours != horizon_hours:
            continue
        reason, row = _build_row(database, content, outcome)
        if row is not None:
            rows.append(row)
        else:
            excluded[reason or "unknown"] = excluded.get(reason or "unknown", 0) + 1
    rows.sort(key=lambda row: (row["content_id"], row["outcome_id"]))
    return DatasetBuildResult(horizon_hours=horizon_hours, rows=rows, excluded=excluded)


def export_json(result: DatasetBuildResult) -> str:
    """Return a stable, versioned JSON document for later offline experiments."""
    document = {"schema_version": DATASET_SCHEMA_VERSION, "horizon_hours": result.horizon_hours, "status": result.status(), "rows": result.rows}
    return json.dumps(document, sort_keys=True, indent=2) + "\n"


def export_csv(result: DatasetBuildResult) -> str:
    """Return a stable flattened CSV schema without replacing missing values."""
    columns = [
        "schema_version", "content_id", "platform", "external_id", "url", "outcome_id",
        "horizon_hours", "prediction_cutoff_at", "feature_record_id", "feature_extracted_at",
        "extractor_version", "baseline_snapshot_id", "baseline_observed_at",
        "follow_up_snapshot_id", "follow_up_observed_at", "outcome_observed_at",
    ] + [f"feature_{name}" for name in FEATURES] + [f"baseline_{name}" for name in METRICS] + [
        f"growth_{name}_absolute_change" for name in METRICS
    ] + [f"growth_{name}_relative_percent" for name in METRICS]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    for row in result.rows:
        flattened: dict[str, Any] = {key: row.get(key) for key in columns}
        flattened["schema_version"] = DATASET_SCHEMA_VERSION
        flattened.update({f"feature_{name}": row["features"][name] for name in FEATURES})
        flattened.update({f"baseline_{name}": row["baseline_metrics"].get(name) for name in METRICS})
        for name in METRICS:
            growth = row["outcome_growth"].get(name, {})
            flattened[f"growth_{name}_absolute_change"] = growth.get("absolute_change")
            flattened[f"growth_{name}_relative_percent"] = growth.get("relative_growth_percent")
        writer.writerow(flattened)
    return stream.getvalue()


def _build_row(database: VchDatabase, content: dict[int, dict[str, object]], outcome: Any) -> tuple[str | None, dict[str, Any] | None]:
    if outcome.status != OutcomeStatus.OBSERVED:
        return f"outcome_{outcome.status.value}", None
    if outcome.follow_up_snapshot_id is None or outcome.observed_at is None:
        return "incomplete_outcome", None
    item = content.get(outcome.content_id)
    if item is None:
        return "missing_content", None
    snapshots = {snapshot.id: snapshot for snapshot in database.list_metric_snapshots(outcome.content_id)}
    baseline = snapshots.get(outcome.baseline_snapshot_id)
    follow_up = snapshots.get(outcome.follow_up_snapshot_id)
    if baseline is None or follow_up is None:
        return "missing_snapshot", None
    if baseline.content_id != outcome.content_id or follow_up.content_id != outcome.content_id:
        return "snapshot_content_mismatch", None
    if baseline.platform.value != item["platform"] or follow_up.platform.value != item["platform"]:
        return "snapshot_platform_mismatch", None
    if baseline.status != CollectionStatus.OBSERVED or follow_up.status != CollectionStatus.OBSERVED:
        return "unobserved_snapshot", None
    if baseline.role != "t0" or follow_up.observed_at <= baseline.observed_at or outcome.observed_at <= baseline.observed_at:
        return "temporal_leakage", None
    features = [record for record in database.list_feature_records(outcome.content_id) if record.extracted_at <= baseline.observed_at]
    if not features:
        return "no_features_at_cutoff", None
    feature = features[-1]
    if not outcome.growth:
        return "no_comparable_outcome_metrics", None
    return None, {
        "content_id": outcome.content_id,
        "platform": item["platform"],
        "external_id": item["external_id"],
        "url": item["url"],
        "outcome_id": outcome.id,
        "horizon_hours": outcome.horizon_hours,
        "prediction_cutoff_at": baseline.observed_at.isoformat(),
        "feature_record_id": feature.id,
        "feature_extracted_at": feature.extracted_at.isoformat(),
        "extractor_version": feature.extractor_version,
        "baseline_snapshot_id": baseline.id,
        "baseline_observed_at": baseline.observed_at.isoformat(),
        "follow_up_snapshot_id": follow_up.id,
        "follow_up_observed_at": follow_up.observed_at.isoformat(),
        "outcome_observed_at": outcome.observed_at.isoformat(),
        "features": feature.features.model_dump(),
        "baseline_metrics": {name: getattr(baseline, name) for name in METRICS if getattr(baseline, name) is not None},
        "outcome_growth": {name: metric.model_dump() for name, metric in outcome.growth.items()},
    }
