import unittest

from scripts.build_china_seed import gcat_launch
from scripts.china_calendar_details import summarize


class SeedDetailsTest(unittest.TestCase):
    def test_mission_flight_and_catalog_time_precision(self):
        row = {"Launch_Date": "1970 Apr 24 1335:45", "Launch_Tag": "1970-034", "LaunchCode": "OS",
               "Mission": "Dong Fang Hong", "Flight": "DFH-1", "spaceport": "Jiuquan"}
        event = gcat_launch(row, "calt", "cz-1")
        self.assertEqual(event, {"id": "1970-034", "date": "1970-04-24", "time": "13:35:45",
                                 "name": "Dong Fang Hong", "site": "Jiuquan", "company": "calt",
                                 "model": "cz-1", "outcome": "success"})
        for timestamp in ("1971 Mar 3 1202?", "2021 Jul 27?", "1970 Apr 24 1335:45?"):
            incomplete = gcat_launch(dict(row, Launch_Date=timestamp, Mission="-"), "calt", "cz-1")
            self.assertNotIn("time", incomplete)
            self.assertEqual(incomplete["name"], "DFH-1")
        missing = gcat_launch(dict(row, Launch_Date="1973 Sep 18 1212", Mission="-", Flight="-",
                                   spaceport="-", LaunchCode="OF"), "calt", "cz-1")
        self.assertNotIn("name", missing)
        self.assertNotIn("site", missing)
        self.assertEqual((missing["time"], missing["outcome"]), ("12:12", "failure"))
        with self.assertRaises(ValueError):
            summarize([event, event])
