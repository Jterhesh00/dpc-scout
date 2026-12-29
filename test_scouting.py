from pathlib import Path
import unittest
import pandas as pd
from scouting import load_calendar, calendar_window
from disease_library import validate_library, EXPECTED_IDS

class ScoutTests(unittest.TestCase):
    def test_workbook(self):
        data = load_calendar(Path(__file__).with_name("scouting.xlsx"))
        self.assertEqual(len(data["Phenology_Table"]), 237)
        self.assertEqual(data["Phenology_Table"]["Event Type"].value_counts().to_dict(),
                         {"Bloom": 173, "Insect / mite": 62, "Weed": 2})
        self.assertEqual(len(data["Regional Models"]), 27)
        self.assertEqual(len(data["Regional Scouting"]), 43)
        library, issues = validate_library(data["Disease Model Plan"])
        self.assertEqual(issues, [])
        self.assertTrue(EXPECTED_IDS.issubset(set(library["Model ID"])))
        result = calendar_window(data["Phenology_Table"], 300, 100, 50)
        self.assertTrue(result["Day"].between(250, 400).all())
        self.assertTrue((result["Event Type"] == "Insect / mite").any())
        self.assertTrue((result["Event Type"] == "Bloom").any())

    def test_inclusive_window(self):
        events = pd.DataFrame({"Day": [249, 250, 300, 301, 400, 401]})
        result = calendar_window(events, 300, 100, 50)
        self.assertEqual(list(result["Day"]), [250, 300, 301, 400])
        self.assertEqual(list(result["Window"]), ["Reference milestone reached"] * 2
                         + ["Upcoming reference milestone"] * 2)

    def test_invalid_gdd(self):
        with self.assertRaises(ValueError):
            calendar_window(pd.DataFrame({"Day": [100]}), -1, 50)

if __name__ == "__main__":
    unittest.main()
