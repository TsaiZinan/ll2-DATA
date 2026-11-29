import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from china_taxonomy import classify_gcat, classify_ll2


class ChinaTaxonomyTests(unittest.TestCase):
    def test_base_and_b_keep_their_identity_with_upper_stages(self):
        def model(value):
            return classify_gcat("CALT", value)[2:]
        self.assertEqual(model("Chang Zheng 5"), model("Chang Zheng 5/YZ-2"))
        self.assertEqual(model("Long March 5B"), model("CZ-5B/YZ-2"))
        self.assertEqual(model("长征五号B/远征二号"), model("CZ-5B"))
        self.assertNotEqual(model("Long March 5")[0], model("Long March 5B")[0])
        self.assertEqual(model("Long March 5B")[1], {"name": "长征五号B", "family": "长征五号"})
        self.assertEqual(model("Long March 6C")[1]["family"], "长征六号")
        self.assertEqual(model("Long March 3B/YZ-1")[0], model("Long March 3B")[0])
        self.assertNotEqual(model("Long March 3B/E")[0], model("Long March 3B")[0])
        self.assertNotEqual(model("Long March 2F/G")[0], model("Long March 2F")[0])

    def test_provider_controls_sector_and_compound_credits_count_once(self):
        self.assertEqual(classify_gcat("XIDO", "Kuaizhou-1A")[1], {"name": "星河动力", "sector": "private"})
        self.assertEqual(classify_gcat("EXPACE", "Kuaizhou-1A")[1]["sector"], "state")
        self.assertEqual(classify_gcat("CGWIC/CALT", "Chang Zheng 3B")[0], "cgwic")
        self.assertEqual(classify_gcat("CALT", "Chang Zheng 3B")[0], "calt")
        self.assertEqual(classify_gcat("ZHSH/SAST", "Chang Zheng 4B")[0], "cas-commercial")
        self.assertEqual(classify_gcat("ZKYT", "Lijian-1")[1]["sector"], "private")
        self.assertEqual(classify_gcat("New provider", "Long March 6")[1],
                         {"name": "New provider", "sector": "unknown"})

    def test_private_vehicle_aliases_keep_meaningful_variants(self):
        for a, b in [("Gushenxing 1", "Ceres-1"), ("Shuang Quxian 1", "Hyperbola-1"),
                     ("Lijian-1", "Kinetica 1"), ("Jielong-3", "Smart Dragon 3"),
                     ("Zhishenxing-1", "Pallas-1"), ("KT-1", "Kaituozhe-1")]:
            with self.subTest(a=a):
                self.assertEqual(classify_gcat("", a)[2:], classify_gcat("", b)[2:])
        self.assertEqual(classify_gcat("", "Zhuque-2E Block 2")[3]["family"], "朱雀系列")
        self.assertNotEqual(classify_gcat("", "Ceres-1S")[2], classify_gcat("", "Ceres-1")[2])

    def test_real_ll2_fields_and_conservative_family_fallback(self):
        launch = {"launch_service_provider": {"name": "China Aerospace Science and Technology Corporation"},
                  "rocket": {"configuration": {"name": "Long March 5", "full_name": "Long March 5B/YZ-2",
                      "families": [{"name": "Long March"}, {"name": "Long March 5"}]}}}
        company, info, _, vehicle = classify_ll2(launch)
        self.assertEqual((company, info["sector"]), ("casc", "state"))
        self.assertEqual(vehicle, {"name": "长征五号B", "family": "长征五号"})
        launch["rocket"]["configuration"]["full_name"] = "Experimental variant Q"
        self.assertEqual(classify_ll2(launch)[3], {"name": "Experimental variant Q", "family": "长征五号"})
        launch["rocket"]["configuration"]["families"].pop()
        self.assertEqual(classify_ll2(launch)[3]["family"], "未归类火箭")
        self.assertEqual(classify_ll2({})[3], {"name": "型号未注明", "family": "型号未注明"})

if __name__ == "__main__":
    unittest.main()

