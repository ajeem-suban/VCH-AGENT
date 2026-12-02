"""Evidence-only trend comparisons over immutable metric observations."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

from .database import VchDatabase
from .domain import CollectionStatus, MetricSnapshot, Platform
from .service import MetricCollector

METRICS = ("reddit_score", "reddit_comment_count", "reddit_upvote_ratio", "youtube_view_count", "youtube_like_count", "youtube_comment_count")


def compare_metric(name: str, earlier: MetricSnapshot, later: MetricSnapshot) -> dict[str, object]:
    """Compare one metric only when both timestamped observations support it."""
    if later.observed_at <= earlier.observed_at:
        return {"metric": name, "available": False, "reason": "invalid_timestamp_order"}
    before, after = getattr(earlier, name), getattr(later, name)
    if before is None or after is None:
        return {"metric": name, "available": False, "reason": "missing_metric"}
    change = after - before
    return {"metric": name, "available": True, "earlier_value": before, "later_value": after,
            "absolute_change": change, "percentage_change": None if before == 0 else change / before * 100,
            "percentage_reason": "zero_baseline" if before == 0 else None,
            "earlier_observed_at": earlier.observed_at.isoformat(), "later_observed_at": later.observed_at.isoformat(),
            "elapsed_hours": (later.observed_at - earlier.observed_at).total_seconds() / 3600,
            "provenance": [earlier.collector_version, later.collector_version]}


def trend_report(database: VchDatabase, window_hours: int, now: datetime | None = None) -> dict[str, object]:
    """Build deterministic, auditable post and topic summaries from saved observations."""
    timestamp = now or datetime.now(timezone.utc)
    cutoff = timestamp - timedelta(hours=window_hours)
    posts: list[dict[str, object]] = []
    for content in database.list_content_references():
        snapshots = [item for item in database.list_metric_snapshots(int(content["id"])) if item.status == CollectionStatus.OBSERVED]
        in_window = [item for item in snapshots if item.observed_at >= cutoff]
        record: dict[str, object] = {"content_id": content["id"], "platform": content["platform"], "external_id": content["external_id"], "url": content["url"], "topic": content["community_or_channel"], "observation_count": len(in_window), "limitations": []}
        if len(in_window) < 2:
            record["limitations"].append("insufficient_observations")
            record["comparisons"] = []
        else:
            earlier, later = in_window[0], in_window[-1]
            record["comparisons"] = [compare_metric(metric, earlier, later) for metric in METRICS]
            record["earliest_observed_at"] = earlier.observed_at.isoformat()
            record["latest_observed_at"] = later.observed_at.isoformat()
            if len(in_window) == 2:
                record["limitations"].append("two_observations_only")
        posts.append(record)
    topics: dict[str, dict[str, object]] = {}
    for post in posts:
        topic = str(post["topic"] or "unclassified")
        summary = topics.setdefault(topic, {"topic": topic, "tracked_posts": 0, "comparable_posts": 0, "metric_evidence": {}})
        summary["tracked_posts"] = int(summary["tracked_posts"]) + 1
        available = [item for item in post["comparisons"] if item.get("available")]
        if not available:
            continue
        summary["comparable_posts"] = int(summary["comparable_posts"]) + 1
        for comparison in available:
            metric = str(comparison["metric"])
            evidence = summary["metric_evidence"].setdefault(metric, [])
            evidence.append({"content_id": post["content_id"], "absolute_change": comparison["absolute_change"], "elapsed_hours": comparison["elapsed_hours"]})
    for summary in topics.values():
        for metric, evidence in summary["metric_evidence"].items():
            changes = [item["absolute_change"] for item in evidence]
            intervals = [item["elapsed_hours"] for item in evidence]
            summary["metric_evidence"][metric] = {"post_count": len(evidence), "increasing_posts": sum(change > 0 for change in changes), "decreasing_posts": sum(change < 0 for change in changes), "stable_posts": sum(change == 0 for change in changes), "interval_hours": {"min": min(intervals), "max": max(intervals)}, "interval_consistent": min(intervals) == max(intervals)}
        supported = [item for item in summary["metric_evidence"].values() if item["post_count"] >= 2 and item["increasing_posts"] >= 2 and item["interval_consistent"]]
        summary["assessment"] = "increasing activity observed" if supported else "insufficient evidence"
    return {"generated_at": timestamp.isoformat(), "window_hours": window_hours, "posts": posts, "topics": list(topics.values()), "limitations": ["Observations are VCH collection-time measurements; no provider historical totals are inferred."]}


@dataclass(frozen=True)
class CycleResult:
    collected: int = 0
    skipped: int = 0
    failed: int = 0


class TrendCollectionService:
    """A manually invoked, scheduler-friendly twelve-hour collection cycle."""
    def __init__(self, database: VchDatabase, collector: MetricCollector, clock: Callable[[], datetime] | None = None) -> None:
        self._database, self._collector = database, collector
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def collect_due(self, interval_hours: int = 12) -> CycleResult:
        now, collected, skipped, failed = self._clock(), 0, 0, 0
        for content in self._database.list_content_references():
            if content["platform"] != Platform.REDDIT.value:
                skipped += 1
                continue
            content_id = int(content["id"])
            snapshots = self._database.list_metric_snapshots(content_id)
            baseline = next((item for item in snapshots if item.status == CollectionStatus.OBSERVED), None)
            latest_successful = next((item for item in reversed(snapshots) if item.status == CollectionStatus.OBSERVED), None)
            if baseline is None or (latest_successful and now - latest_successful.observed_at < timedelta(hours=interval_hours)):
                skipped += 1
                continue
            try:
                snapshot = self._collector.collect(content_id, baseline).model_copy(update={"role": "follow_up"})
                self._database.store_metric_snapshot(snapshot)
                if snapshot.status == CollectionStatus.FAILED:
                    failed += 1
                else:
                    collected += 1
            except Exception:
                self._database.store_metric_snapshot(MetricSnapshot(
                    content_id=content_id,
                    platform=Platform.REDDIT,
                    observed_at=now,
                    collector_version="trend-service-v1",
                    status=CollectionStatus.FAILED,
                    error_message="collection_error",
                    role="follow_up",
                ))
                failed += 1
        return CycleResult(collected, skipped, failed)
