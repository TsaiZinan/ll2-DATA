"""Aggregate source launch records by UTC day, operator, and vehicle."""
from collections import Counter, defaultdict


OUTCOMES = ("success", "failure", "unknown")


def source_label(value):
    if isinstance(value, str):
        value = value.strip()
        if value and value.casefold() not in {"-", "?", "unknown", "tbd"}:
            return value
    return None


def summarize(launches):
    by_day, by_group = defaultdict(Counter), defaultdict(Counter)
    seen = set()
    for launch in launches:
        key, day, outcome = launch["id"], launch["date"], launch["outcome"]
        if not key or key in seen or outcome not in OUTCOMES:
            raise ValueError("Invalid or duplicate launch detail")
        seen.add(key)
        by_day[day][outcome] += 1
        by_group[day, launch["company"], launch["model"]][outcome] += 1
    days = [{"date": day, **{key: counts[key] for key in OUTCOMES}} for day, counts in sorted(by_day.items())]
    rows = [[*group, *(counts[key] for key in OUTCOMES)] for group, counts in sorted(by_group.items())]
    return days, rows
