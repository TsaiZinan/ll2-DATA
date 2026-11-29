"""Rebuild the historical bootstrap calendar offline.

Use data/orbital_launches.csv at Tristan-Hotham/rocket-launches commit
bc8668c87b8742e323a9004bb3bdfa2f3685abfb. The input is never fetched by the
scheduled LL2 job. Only China daily aggregates and filter labels are exported.
"""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from china_taxonomy import classify_gcat


SOURCE_URL = (
    "https://github.com/Tristan-Hotham/rocket-launches/blob/"
    "bc8668c87b8742e323a9004bb3bdfa2f3685abfb/data/orbital_launches.csv"
)
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
OUTCOMES = ("success", "failure", "unknown")
SOURCE_ROWS_HASH = "dec2bee9de8d65d4f022f97577b5b06a8ca72c223212219492846e8c81ebadad"
DAILY_COUNTS_HASH = "25a1d251b6f430134269d69fe2284571262b7fad21c22cda57cc7399e10cf19f"


def fingerprint(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def calendar_from_csv(stream):
    records = [
        (row["Launch_Date"], row["Agency"], row["LV_Type"], row["LaunchCode"])
        for row in csv.DictReader(stream)
        if row["agency_state"] == "CN"
    ]
    if fingerprint(records) != SOURCE_ROWS_HASH:
        raise ValueError("Source records differ from the pinned GCAT snapshot")

    companies, models = {}, {}
    by_day, by_filter = defaultdict(Counter), defaultdict(Counter)
    for timestamp, agency, vehicle, code in records:
        year, month, day = timestamp.split()[:3]
        utc_day = date(int(year), MONTHS.index(month) + 1, int(day.rstrip("?"))).isoformat()
        outcome = "success" if code in {"OS", "DS"} else "failure"
        company, company_info, model, model_info = classify_gcat(agency, vehicle)
        if companies.setdefault(company, company_info) != company_info or models.setdefault(model, model_info) != model_info:
            raise ValueError("Conflicting labels for one filter ID")
        by_day[utc_day][outcome] += 1
        by_filter[utc_day, company, model][outcome] += 1

    days = [
        {"date": day, **{outcome: by_day[day][outcome] for outcome in OUTCOMES}}
        for day in sorted(by_day)
    ]
    if fingerprint(days) != DAILY_COUNTS_HASH:
        raise ValueError("Daily totals disagree with the original 810-launch calendar")

    rows = [
        [*key, *(by_filter[key][outcome] for outcome in OUTCOMES)]
        for key in sorted(by_filter)
    ]
    return {
        "schema_version": 1,
        "country_code": "CHN",
        "source": "GCAT",
        "updated_at": "2026-11-01T12:08:45Z",
        "coverage": {"complete": False, "from": "1970-04-24", "through": "2026-10-27"},
        "attribution": {
            "name": "Jonathan McDowell (GCAT) and Tristan Hotham",
            "url": SOURCE_URL,
            "catalog_url": "https://planet4589.org/space/gcat/",
            "license": "CC BY 4.0",
            "license_url": "https://creativecommons.org/licenses/by/4.0/",
            "changes": "UTC daily aggregation by Chinese lead agency and vehicle family/variant. "
                       "Partial successes are counted as failures.",
        },
        "total_launches": len(records),
        "days": days,
        "breakdown": {"version": 1, "companies": companies, "models": models, "rows": rows},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="Pinned orbital_launches.csv downloaded from " + SOURCE_URL)
    parser.add_argument("output", type=Path, help="Destination for the GCAT filtered snapshot")
    args = parser.parse_args()
    with args.csv.open(encoding="utf-8-sig", newline="") as stream:
        calendar = calendar_from_csv(stream)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(".tmp")
    temporary.write_text(json.dumps(calendar, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    temporary.replace(args.output)


if __name__ == "__main__":
    main()

