import json
import unittest
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from scripts.update_china import AGENCIES, PREVIOUS, PERIOD, sync, write_json, read_json
from scripts.china_taxonomy import classify_ll2

NOW = datetime(2024, 4, 2, 12, tzinfo=timezone.utc).timestamp()


def page(rows, count=None, more=None):
    return {"count": len(rows) if count is None else count, "next": more, "results": rows}


def agencies():
    return page([{"id": 3, "country": [{"alpha_3_code": "CHN"}]}])


def row(key, net="2024-04-01T03:01:00Z", status=3, provider=3):
    return {"id": str(key), "net": net, "status": {"id": status}, "launch_service_provider": {"id": provider}}


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.output = self.root / "launch-calendar.json"
        self.state = self.root / "sync-state.json"

    def test_country_cutoff_and_utc_outcomes(self):
        launch_page = page([row(1, "2024-04-01T00:20:00+08:00"), row(2, status=4),
                            row(3, status=7), row(4, status=9), row(5, status=1), row(6, status=6)])
        request = Mock(side_effect=[agencies(), launch_page])
        self.assertTrue(sync(self.root, request, lambda: NOW))
        urls = [call.args[0] for call in request.call_args_list]
        agency_query, launch_query = [parse_qs(urlsplit(url).query) for url in urls]
        self.assertEqual(agency_query["country_code"], ["CHN"])
        self.assertEqual(launch_query["lsp__id"], ["3"])
        self.assertEqual(launch_query["limit"], ["100"])
        self.assertEqual(launch_query["net__lt"], ["2024-04-02T00:00:00Z"])
        self.assertEqual(launch_query["include_suborbital"], ["true"])
        result = read_json(self.output, None)
        self.assertEqual(result["days"], [
            {"date": "2024-03-31", "success": 1, "failure": 0, "unknown": 0},
            {"date": "2024-04-01", "success": 0, "failure": 2, "unknown": 1}])
        self.assertEqual(result["total_launches"], 4)
        self.assertEqual(result["coverage"], {"complete": True, "through": "2024-04-01"})
        self.assertTrue(sync(self.root, Mock(side_effect=AssertionError), lambda: NOW + 120))

    def test_short_or_duplicate_pages_cannot_replace_existing_snapshot(self):
        existing = {"days": [{"date": "1970-01-01", "success": 1, "failure": 0, "unknown": 0}],
                    "source": "GCAT", "coverage": {"complete": False}}
        write_json(self.output, existing)
        for pages in ([page([row(1)], 3)],
                      [page([row(1)], 2, PREVIOUS + "?offset=1"), page([row(1)], 2)],
                      [page([row(1)], 2, PREVIOUS + "?offset=1"), page([row(2)], 3)],
                      [page([row(1)], 2, PREVIOUS + "?offset=0")]):
            with self.subTest(pages=pages):
                self.state.unlink(missing_ok=True)
                with self.assertRaises(ValueError):
                    sync(self.root, Mock(side_effect=[agencies(), *pages]), lambda: NOW)
                self.assertEqual(read_json(self.output, None), existing)
                self.assertNotIn("job", read_json(self.state, {}))

    def test_details_use_source_names_utc_precision_and_available_sites(self):
        precise = dict(row(1, "2024-04-01T00:20:14+08:00"), name="Vehicle | Flight 1",
                       mission={"name": "Flight 1"}, net_precision={"abbrev": "SEC"},
                       pad={"name": "Pad 3", "location": {"name": "Jiuquan"}})
        minute = dict(row(2, status=7), name="Named launch", net_precision={"abbrev": "MIN"}, pad={"name": "Pad 3"})
        day_only = dict(row(3, status=9), net_precision={"abbrev": "DAY"}, pad=None, mission=None)
        request = Mock(side_effect=[agencies(), page([day_only, minute, precise])])
        self.assertTrue(sync(self.root, request, lambda: NOW))
        details = read_json(self.output, {})["launches"]
        company, _, model, _ = classify_ll2(precise)
        self.assertEqual(details[0], {"id": "1", "date": "2024-03-31", "company": company, "model": model,
                                      "outcome": "success", "name": "Flight 1", "time": "16:20:14", "site": "Jiuquan"})
        self.assertEqual((details[1]["name"], details[1]["time"], details[1]["site"], details[1]["outcome"]),
                         ("Named launch", "03:01", "Pad 3", "failure"))
        self.assertEqual(details[2], {"id": "3", "date": "2024-04-01", "company": company,
                                      "model": classify_ll2(day_only)[2], "outcome": "unknown"})
        self.assertEqual(request.call_count, 2)

    def test_old_classified_snapshot_and_checkpoint_refetch_all_launch_details(self):
        self.assertTrue(sync(self.root, Mock(side_effect=[agencies(), page([row(1)])]), lambda: NOW))
        old = read_json(self.output, {})
        old.pop("launches")
        write_json(self.output, old)
        state = read_json(self.state, {})
        state.update(attempts=[NOW] * 6, job={"phase": "launches", "breakdown_version": 1,
                                              "taxonomy": state["taxonomy"], "daily_groups": {}})
        write_json(self.state, state)
        self.assertFalse(sync(self.root, Mock(side_effect=AssertionError), lambda: NOW + 1))
        self.assertEqual(read_json(self.output, {}), old)
        request = Mock(side_effect=[agencies(), page([row(1)])])
        self.assertTrue(sync(self.root, request, lambda: NOW + PERIOD))
        self.assertNotIn("net__gte", request.call_args.args[0])
        self.assertEqual([r["id"] for r in read_json(self.output, {})["launches"]], ["1"])

    def test_date_correction_across_incremental_boundary_replaces_the_original_launch(self):
        old = row(1, "2020-03-01T02:00:00Z")
        self.assertTrue(sync(self.root, Mock(side_effect=[agencies(), page([old, row(2)])]), lambda: NOW))
        corrected = dict(row(1, status=7), name="Corrected name")
        request = Mock(side_effect=[agencies(), page([corrected, row(2)])])
        self.assertTrue(sync(self.root, request, lambda: NOW + 86400))
        current = read_json(self.output, {})
        self.assertIn("net__gte", request.call_args.args[0])
        self.assertEqual([r["id"] for r in current["launches"]], ["1", "2"])
        self.assertEqual(current["launches"][0]["name"], "Corrected name")
        self.assertEqual(current["days"], [{"date": "2024-04-01", "success": 1, "failure": 1, "unknown": 0}])

    def test_resumes_under_rolling_budget_preserving_seed_until_complete(self):
        existing = {"source": "GCAT", "days": [], "coverage": {"complete": False}}
        write_json(self.output, existing)
        def response(url):
            if url.startswith(AGENCIES):
                return agencies()
            offset = int(parse_qs(urlsplit(url).query)["offset"][0])
            more = PREVIOUS + "?offset=" + str(offset + 100) if offset < 600 else None
            return page([row(i) for i in range(offset, min(offset + 100, 601))], 601, more)
        fetch = Mock(side_effect=response)
        self.assertFalse(sync(self.root, fetch, lambda: NOW))
        self.assertEqual(fetch.call_count, 6)
        self.assertEqual(read_json(self.output, None), existing)
        self.assertFalse(sync(self.root, fetch, lambda: NOW + 3600))
        self.assertEqual(fetch.call_count, 6)
        self.assertTrue(sync(self.root, fetch, lambda: NOW + PERIOD))
        self.assertEqual(fetch.call_count, 8)
        self.assertIn("offset=500", fetch.call_args_list[6].args[0])
        self.assertEqual(read_json(self.output, None)["total_launches"], 601)
        self.assertNotIn("job", read_json(self.state, {}))

    def test_429_obeys_both_retry_after_forms_and_keeps_cursor(self):
        for header in ["7200", format_datetime(datetime.fromtimestamp(NOW + 7200, timezone.utc), usegmt=True)]:
            with self.subTest(header=header):
                self.state.unlink(missing_ok=True)
                self.output.unlink(missing_ok=True)
                get = Mock(side_effect=[agencies(), HTTPError(PREVIOUS, 429, "throttled", {"Retry-After": header}, None)])
                self.assertFalse(sync(self.root, get, lambda: NOW))
                self.assertEqual(read_json(self.state, {})["retry_after"], NOW + 7200)
                self.assertFalse(sync(self.root, get, lambda: NOW + 7199))
                self.assertEqual(get.call_count, 2)
                resume = Mock(side_effect=[page([row(1)])])
                self.assertTrue(sync(self.root, resume, lambda: NOW + 7200))
                self.assertTrue(resume.call_args.args[0].startswith(PREVIOUS))

    def test_recent_replacement_and_monthly_reconciliation(self):
        first = Mock(side_effect=[agencies(), page([row(1, "1970-01-01T00:00:00Z"), row(2)])])
        self.assertTrue(sync(self.root, first, lambda: NOW))
        revised = Mock(side_effect=[agencies(), page([row(2, "2024-04-02T12:00:00Z", 4)])])
        self.assertTrue(sync(self.root, revised, lambda: NOW + 86400))
        self.assertIn("net__gte=", revised.call_args.args[0])
        self.assertEqual(read_json(self.output, {})["days"], [
            {"date": "1970-01-01", "success": 1, "failure": 0, "unknown": 0},
            {"date": "2024-04-02", "success": 0, "failure": 1, "unknown": 0}])
        monthly = Mock(side_effect=[agencies(), page([row(1, "1970-01-02T00:00:00Z", 7)])])
        self.assertTrue(sync(self.root, monthly, lambda: NOW + 32 * 86400))
        self.assertNotIn("net__gte", monthly.call_args.args[0])
        self.assertEqual(read_json(self.output, {})["days"][0]["date"], "1970-01-02")
        self.assertEqual(read_json(self.output, {})["total_launches"], 1)

    def test_cannot_publish_future_launch_or_unrelated_provider(self):
        for record in [row(1, provider=20), row(2, "2024-04-02T20:00:00Z")]:
            with self.subTest(record=record):
                with self.assertRaises(ValueError):
                    sync(self.root, Mock(side_effect=[agencies(), page([record])]), lambda: NOW)
                self.assertFalse(self.output.exists())

    def test_empty_country_filter_can_try_the_two_letter_code(self):
        get = Mock(side_effect=[page([]), agencies(), page([row(1)])])
        self.assertTrue(sync(self.root, get, lambda: NOW))
        self.assertIn("country_code=CN", get.call_args_list[1].args[0])

    def test_legacy_checkpoint_restarts_with_persisted_quota_and_refreshes_current_legacy_snapshot(self):
        old = {"source": "Launch Library 2", "coverage": {"complete": True, "through": "2024-04-01"},
               "days": [{"date": "1970-01-01", "success": 61, "failure": 0, "unknown": 0}]}
        write_json(self.output, old)
        write_json(self.state, {"last_full": NOW - 10, "attempts": [NOW] * 6,
                                "job": {"phase": "launches", "offset": 500, "days": {"1970-01-01": {"success": 61}}}})
        no_requests = Mock(side_effect=AssertionError)
        self.assertFalse(sync(self.root, no_requests, lambda: NOW + 2))
        no_requests.assert_not_called()
        self.assertEqual(read_json(self.output, {}), old)
        fetched = Mock(side_effect=[agencies(), page([row(1), row(2)])])
        self.assertTrue(sync(self.root, fetched, lambda: NOW + PERIOD))
        self.assertTrue(fetched.call_args_list[0].args[0].startswith(AGENCIES))
        self.assertIn("offset=0", fetched.call_args.args[0])
        self.assertNotIn("net__gte", fetched.call_args.args[0])
        new = read_json(self.output, {})
        self.assertEqual(new["total_launches"], 2)
        self.assertEqual(new["breakdown"]["rows"][0][3:], [2, 0, 0])

    def test_correlated_groups_and_incremental_reclassification(self):
        def mission(key, provider, model, when, result):
            launch = row(key, when + "T10:00:00Z", status=result)
            launch["launch_service_provider"]["name"] = provider
            launch["rocket"] = {"configuration": {"full_name": model, "name": model}}
            return launch

        first = mission(1, "China Aerospace Science and Technology Corporation", "Long March 5",
                        "2023-04-01", 3)
        private = mission(2, "LandSpace", "Zhuque-2", "2024-04-01", 4)
        state = mission(3, "China Aerospace Science and Technology Corporation", "Long March 5B",
                        "2024-04-01", 3)
        get = Mock(side_effect=[agencies(), page([first, private, state])])
        self.assertTrue(sync(self.root, get, lambda: NOW))
        before = read_json(self.output, {})["breakdown"]
        state_company, _, state_model, _ = classify_ll2(state)
        private_company, _, private_model, _ = classify_ll2(private)
        self.assertNotEqual(state_company, private_company)
        self.assertNotEqual(state_model, private_model)
        self.assertIn(["2024-04-01", state_company, state_model, 1, 0, 0], before["rows"])
        self.assertIn(["2024-04-01", private_company, private_model, 0, 1, 0], before["rows"])
        revised = Mock(side_effect=[agencies(), page([state])])
        self.assertTrue(sync(self.root, revised, lambda: NOW + 86400))
        after = read_json(self.output, {})
        self.assertEqual(after["breakdown"]["rows"][0], before["rows"][0])
        self.assertNotIn(private_model, after["breakdown"]["models"])
        self.assertNotIn(private_company, after["breakdown"]["companies"])
        self.assertEqual(after["total_launches"], 2)

    def test_taxonomy_change_reconciles_history_even_when_current_through_yesterday(self):
        original = Mock(side_effect=[agencies(), page([row(1, "1970-01-01T00:00:00Z")])])
        self.assertTrue(sync(self.root, original, lambda: NOW))
        state = read_json(self.state, {})
        state["taxonomy"] = "earlier classifier"
        write_json(self.state, state)
        get = Mock(side_effect=[agencies(), page([row(1, "1970-01-01T00:00:00Z", 7)])])
        self.assertTrue(sync(self.root, get, lambda: NOW + 30))
        self.assertNotIn("net__gte", get.call_args.args[0])
        after = read_json(self.output, {})
        self.assertEqual(after["breakdown"]["rows"][0][3:], [0, 1, 0])


if __name__ == "__main__":
    unittest.main()

