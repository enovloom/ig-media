#!/usr/bin/env python3
"""Audit actual publication timing without publishing, rescheduling, or using credentials."""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path


def read(path, default):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default


def timestamp(value):
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError("timestamp requires timezone")
    return result.astimezone(timezone.utc)


def check(repo, now, lookback_hours=48, late_minutes=60, cluster_minutes=10):
    if now.tzinfo is None:
        raise ValueError("now requires timezone")
    if min(lookback_hours, late_minutes, cluster_minutes) <= 0:
        raise ValueError("thresholds must be positive")
    now = now.astimezone(timezone.utc)
    cutoff = now - timedelta(hours=lookback_hours)
    state = read(repo / "queue/state.json", {})
    held = set(read(repo / "auto/hold.json", {"hold": []})["hold"])
    posts, errors = {}, []
    for root in ("queue", "auto/queue"):
        for path in sorted((repo / root).glob("*/post.json")):
            ident = path.parent.name
            try:
                if ident in posts:
                    raise ValueError("duplicate ID across queue roots")
                post = read(path, {})
                posts[ident] = (timestamp(post["publishAt"]), bool(post.get("approved")))
            except (KeyError, TypeError, ValueError, OSError) as exc:
                errors.append({"id": ident, "error": str(exc)})

    published, overdue, late, unknown_schedule = [], [], [], []
    for ident, entry in state.items():
        if entry.get("status") != "published":
            continue
        try:
            at = timestamp(entry["postedAt"])
            if at > now:
                raise ValueError("postedAt is in the future")
            published.append((at, ident))
            if at < cutoff:
                continue
            if ident not in posts:
                unknown_schedule.append(ident)
                continue
            scheduled = posts[ident][0]
            if at < scheduled:
                raise ValueError("postedAt precedes publishAt; check schedule history")
            minutes = (at - scheduled).total_seconds() / 60
            if minutes > late_minutes:
                late.append({"id": ident, "scheduledAt": scheduled.isoformat(),
                             "postedAt": at.isoformat(), "delayMinutes": round(minutes, 2)})
        except (KeyError, TypeError, ValueError) as exc:
            errors.append({"id": ident, "error": str(exc)})

    for ident, (at, approved) in posts.items():
        status = state.get(ident, {}).get("status")
        if (approved and ident not in held and status != "published"
                and now - at > timedelta(minutes=late_minutes)):
            overdue.append({"id": ident, "scheduledAt": at.isoformat(),
                            "status": status or "not_recorded",
                            "delayMinutes": round((now - at).total_seconds() / 60, 2)})

    groups = []
    for item in sorted(published):
        if groups and item[0] - groups[-1][-1][0] < timedelta(minutes=cluster_minutes):
            groups[-1].append(item)
        else:
            groups.append([item])
    clusters = [{"ids": [ident for _, ident in group],
                 "firstAt": group[0][0].isoformat(), "lastAt": group[-1][0].isoformat(),
                 "elapsedSeconds": round((group[-1][0] - group[0][0]).total_seconds(), 2)}
                for group in groups if len(group) > 1 and group[-1][0] >= cutoff]
    return {"ok": not errors, "needsAttention": bool(errors or late or overdue or clusters or unknown_schedule),
            "checkedAt": now.isoformat(), "lookbackHours": lookback_hours,
            "thresholds": {"lateMinutes": late_minutes, "clusterMinutes": cluster_minutes},
            "recentPublished": sum(at >= cutoff for at, _ in published),
            "latePublished": sorted(late, key=lambda row: row["postedAt"]),
            "clusters": clusters, "overdue": overdue,
            "publishedWithoutSchedule": unknown_schedule, "errors": errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--now", help="Timezone-qualified ISO time; defaults to current UTC")
    parser.add_argument("--lookback-hours", type=float, default=48)
    parser.add_argument("--late-minutes", type=float, default=60)
    parser.add_argument("--cluster-minutes", type=float, default=10)
    args = parser.parse_args()
    try:
        result = check(args.repo, timestamp(args.now) if args.now else datetime.now(timezone.utc),
                       args.lookback_hours, args.late_minutes, args.cluster_minutes)
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.exit(1, f"publication check failed: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
