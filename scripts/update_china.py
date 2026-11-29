"""Publish a UTC launch calendar using Launch Library 2, without third-party packages."""
import hashlib
import json
import os
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

if __package__:
    from .china_taxonomy import classify_ll2
else:
    from china_taxonomy import classify_ll2

BASE = "https://ll.thespacedevs.com/2.3.0/"
AGENCIES = BASE + "agencies/"
PREVIOUS = BASE + "launches/previous/"
REQUESTS_PER_HOUR = 6
PERIOD = 3605  # Small margin around LL2's rolling one-hour window.
PAGE_SIZE = 100
UTC = timezone.utc
BREAKDOWN_VERSION = 1
OUTCOMES = ("success", "failure", "unknown")
taxonomy_source = Path(__file__).with_name("china_taxonomy.py").read_text(encoding="utf-8")
TAXONOMY_HASH = hashlib.sha256(taxonomy_source.encode("utf-8")).hexdigest()


def utc(instant):
    return datetime.fromtimestamp(instant, UTC)


def iso(value):
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def read_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temp, path)


def request_page(url):
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "TsaiZinan-ll2-China-calendar/1"})
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def retry_time(header, now):
    try:
        return now + max(1, int(header))
    except (TypeError, ValueError):
        try:
            return max(now + 1, parsedate_to_datetime(header).timestamp())
        except (TypeError, ValueError, OverflowError):
            return now + PERIOD


class InconsistentPage(ValueError):
    """Start a fresh scan rather than publishing a shifted or incomplete set."""


def next_offset(page, count, offset, endpoint):
    if (not isinstance(page, dict) or type(page.get("count")) is not int or
            page["count"] < 0 or (count is not None and page["count"] != count)):
        raise InconsistentPage("The result count is missing or changed during pagination")
    rows = page.get("results")
    if not isinstance(rows, list) or "next" not in page:
        raise InconsistentPage("Missing results or next link")
    end = offset + len(rows)
    if end > page["count"] or len(rows) > PAGE_SIZE:
        raise InconsistentPage("Invalid page length")
    if page["next"] is None:
        if end != page["count"]:
            raise InconsistentPage("Last page did not cover the declared count")
        return None
    parts = urlsplit(page["next"])
    offsets = parse_qs(parts.query).get("offset")
    if (not rows or end >= page["count"] or offsets != [str(end)] or
            parts.scheme != "https" or parts.netloc != urlsplit(endpoint).netloc or
            parts.path != urlsplit(endpoint).path):
        raise InconsistentPage("Unexpected next page")
    return end


def new_job(now, public, last_full):
    until = utc(now).replace(hour=0, minute=0, second=0, microsecond=0)
    # Include the 60-day overlap after downtime; a monthly full scan also handles deletions.
    full = (not has_breakdown(public) or public.get("source") != "Launch Library 2" or
            not public.get("coverage", {}).get("complete") or not last_full or now - last_full >= 30 * 86400)
    since = None
    if not full:
        through = datetime.fromisoformat(public["coverage"]["through"]).date()
        since = min(through + timedelta(days=1), until.date() - timedelta(days=60)).isoformat()
    return {"breakdown_version": BREAKDOWN_VERSION, "taxonomy": TAXONOMY_HASH,
            "until": iso(until), "since": since,
            "phase": "agencies", "offset": 0, "count": None, "providers": [], "seen": [],
            "companies": {}, "models": {}, "daily_groups": {}}


def has_breakdown(calendar):
    breakdown = (calendar or {}).get("breakdown")
    return isinstance(breakdown, dict) and breakdown.get("version") == BREAKDOWN_VERSION


def page_query(job):
    fields = {"limit": PAGE_SIZE, "format": "json", "offset": job["offset"]}
    if job["phase"] == "agencies":
        return AGENCIES, {**fields, "country_code": job.get("country_code", "CHN"), "ordering": "id"}
    fields.update({"lsp__id": ",".join(map(str, job["providers"])), "net__lt": job["until"],
                   "include_suborbital": "true", "ordering": "net", "mode": "normal"})
    if job["since"]:
        fields["net__gte"] = job["since"] + "T00:00:00Z"
    return PREVIOUS, fields


def read_launch(row, job, providers):
    if row.get("launch_service_provider", {}).get("id") not in providers:
        raise ValueError("Previous launches returned a provider outside the Chinese agency set")
    date = datetime.fromisoformat(row["net"].replace("Z", "+00:00"))
    if date.tzinfo is None:
        raise ValueError("Launch time is missing its offset")
    date = date.astimezone(UTC)
    day = date.date().isoformat()
    if iso(date) >= job["until"] or (job["since"] and day < job["since"]):
        raise InconsistentPage("Launch outside the requested historical interval")
    status = (row.get("status") or {}).get("id")
    if status in (1, 2, 5, 6, 8):  # Go, TBD, hold, in flight, TBC are not completed launches.
        return None
    outcome = "success" if status == 3 else "failure" if status in (4, 7) else "unknown"
    return [day, outcome]


def save_group(job, row, day, outcome):
    company_id, company, model_id, model = classify_ll2(row)
    for table, key, value in ((job["companies"], company_id, company), (job["models"], model_id, model)):
        if table.setdefault(key, value) != value:
            raise InconsistentPage("Inconsistent provider or rocket classification")
    groups = job["daily_groups"].setdefault(day, {}).setdefault(company_id, {})
    counts = groups.setdefault(model_id, [0, 0, 0])
    counts[OUTCOMES.index(outcome)] += 1


def accept_page(page, job, previous_providers):
    endpoint, _ = page_query(job)
    offset = next_offset(page, job["count"], job["offset"], endpoint)
    job["count"] = page["count"]
    if job["phase"] == "agencies":
        if page["count"] == 0 and job.get("country_code", "CHN") == "CHN":
            # Some API versions use alpha-2 country filters. Always validate returned agencies.
            job.update(country_code="CN", count=None, offset=0)
            return False
        providers = set(job["providers"])
        for row in page["results"]:
            if not any(country["alpha_3_code"] == "CHN" for country in row["country"]):
                raise ValueError("Agencies endpoint returned a non-Chinese provider")
            if type(row.get("id")) is not int or row["id"] in providers:
                raise InconsistentPage("Missing or duplicate provider ID")
            providers.add(row["id"])
        job["providers"] = sorted(providers)
        if offset is None:
            if not providers:
                raise ValueError("Empty Chinese agency list")
            if job["providers"] != previous_providers:
                job["since"] = None  # New/removed agencies can change older years.
            job.update(phase="launches", offset=0, count=None)
            return False
    else:
        providers = set(job["providers"])
        seen = set(job["seen"])
        for row in page["results"]:
            key = row.get("id")
            if not isinstance(key, str) or not key:
                raise InconsistentPage("Missing launch ID")
            digest = hashlib.sha256(key.encode()).hexdigest()
            if digest in seen:
                raise InconsistentPage("Duplicate launch ID")
            seen.add(digest)
            job["seen"].append(digest)
            record = read_launch(row, job, providers)
            if record is not None:
                day, outcome = record
                save_group(job, row, day, outcome)
        if offset is None:
            if len(seen) != page["count"]:
                raise InconsistentPage("Unique launch count mismatch")
            return True
    job["offset"] = offset
    return False


def make_calendar(job, public, now):
    since = job["since"]
    previous = public["breakdown"] if since else {}
    retained = [row for row in previous.get("rows", []) if row[0] < since]
    if not job["daily_groups"] and (not since or len(retained) < len(previous["rows"])):
        raise ValueError("Empty response would erase previously known launches")

    rows = list(retained)
    for day, companies in sorted(job["daily_groups"].items()):
        for company, models in sorted(companies.items()):
            rows.extend([day, company, model, *counts] for model, counts in sorted(models.items()))

    # The public calendar and both independently selectable filters use the same counts.
    totals = {}
    for day, _, _, success, failure, unknown in rows:
        daily = totals.setdefault(day, [0, 0, 0])
        for index, count in enumerate((success, failure, unknown)):
            daily[index] += count
    days = [{"date": day, **dict(zip(OUTCOMES, counts))} for day, counts in sorted(totals.items())]
    if since:
        older_days = [day for day in public["days"] if day["date"] < since]
        if older_days != [day for day in days if day["date"] < since]:
            raise ValueError("Retained filter rows do not reconcile with the published daily totals")
    breakdown = {"version": BREAKDOWN_VERSION, "rows": rows}
    for field, column in (("companies", 1), ("models", 2)):
        catalog = {**previous.get(field, {}), **job[field]}
        breakdown[field] = {key: catalog[key] for key in sorted({row[column] for row in rows})}
    through = datetime.fromisoformat(job["until"].replace("Z", "+00:00")).date() - timedelta(days=1)
    return {"schema_version": 1, "country_code": "CHN", "source": "Launch Library 2",
            "updated_at": iso(utc(now)), "coverage": {"complete": True, "through": through.isoformat()},
            "total_launches": sum(map(sum, totals.values())), "days": days, "breakdown": breakdown}


def sync(directory, fetch=request_page, clock=time.time):
    directory = Path(directory)
    state_path = directory / "sync-state.json"
    output_path = directory / "launch-calendar.json"
    state = read_json(state_path, {})
    public = read_json(output_path, None)
    now = clock()
    if now < state.get("retry_after", 0):
        print("LL2 cooldown until", iso(utc(state["retry_after"])))
        return False

    job = state.get("job")
    if job and (job.get("breakdown_version") != BREAKDOWN_VERSION or job.get("taxonomy") != TAXONOMY_HASH):
        # Older checkpoints contain daily totals only. Keep their quota and cooldown,
        # and start a fresh scan so classification is complete for every day.
        job = None
        state.pop("job")
        write_json(state_path, state)
    if not job:
        yesterday = (utc(now).date() - timedelta(days=1)).isoformat()
        same_taxonomy = state.get("taxonomy") == TAXONOMY_HASH
        if (same_taxonomy and has_breakdown(public) and public.get("source") == "Launch Library 2" and public.get("coverage", {}).get("complete")
                and public["coverage"].get("through") == yesterday and state.get("last_full")):
            return True
        job = new_job(now, public, state.get("last_full") if same_taxonomy else None)
        state["job"] = job

    while True:
        now = clock()
        attempts = [t for t in state.get("attempts", []) if now - t < PERIOD]
        if len(attempts) >= REQUESTS_PER_HOUR:
            print("Request budget reached; resume after", iso(utc(min(attempts) + PERIOD)))
            return False
        state["attempts"] = attempts + [now]
        write_json(state_path, state)  # Retries and 429s also consume our request budget.
        endpoint, fields = page_query(job)
        try:
            response = fetch(endpoint + "?" + urlencode(fields))
            done = accept_page(response, job, state.get("providers", []))
            if done:
                calendar = make_calendar(job, public, clock())
        except HTTPError as error:
            if error.code != 429:
                raise
            state["retry_after"] = retry_time(error.headers.get("Retry-After"), clock())
            write_json(state_path, state)
            print("HTTP 429: resuming after", iso(utc(state["retry_after"])))
            return False
        except (ValueError, KeyError, TypeError, AttributeError):
            # Offset-based pages can shift after upstream corrections. Keep the last
            # complete calendar, discard this scan and retry from the first page.
            state.pop("job")
            write_json(state_path, state)
            raise
        if done:
            write_json(output_path, calendar)
            if not job["since"]:
                state["last_full"] = clock()
            state["providers"] = job["providers"]
            state["taxonomy"] = TAXONOMY_HASH
            state.pop("job")
            state.pop("retry_after", None)
            write_json(state_path, state)
            print("Published", calendar["total_launches"], "launches through", calendar["coverage"]["through"])
            return True
        write_json(state_path, state)


if __name__ == "__main__":
    sync(Path("china"))

