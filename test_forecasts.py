import unittest
from pathlib import Path
from datetime import date,timedelta
import pandas as pd
from forecasts import calendar_crossings, regional_advisories, host_filter, next_reference_threshold
from scouting import load_calendar

def evs():
    return pd.DataFrame([
        {"Name":"Insect A","Latin":"A","Event":"Hatch","Day":84,"Host Plant":"Maple","Event Type":"Insect / mite"},
        {"Name":"Bloom A","Latin":"A plant","Event":"First bloom","Day":84,"Host Plant":None,"Event Type":"Bloom"},
        {"Name":"Insect B","Latin":"B","Event":"Emergence","Day":100,"Host Plant":"Pine","Event Type":"Insect / mite"},
        {"Name":"Early bloom","Latin":"Another plant","Event":"First bloom","Day":34,"Host Plant":None,"Event Type":"Bloom"},
    ])

def frames(today, past, future):
    completed=pd.DataFrame({"Date":[today-timedelta(days=len(past)-i) for i in range(len(past))],
                            "Cumulative GDD 50":past})
    projection=pd.DataFrame({"Date":[today+timedelta(days=i) for i in range(len(future))],
                             "Projected cumulative GDD 50":future})
    return completed, projection

class ForecastTests(unittest.TestCase):
    def test_same_timeline_recent_and_future(self):
        d=date(2027,4,15)
        past,future=frames(d,[70,83,84,84],[85,90,100,101,101,101,101])
        r=calendar_crossings(evs(),past,future,d)
        self.assertEqual(len(r),3)
        b=r[r.Name=="Bloom A"].iloc[0]
        a=r[r.Name=="Insect A"].iloc[0]
        self.assertEqual(a["Milestone date"],b["Milestone date"])
        self.assertEqual(a["Timing"],"Recently crossed")
        self.assertEqual(r[r.Name=="Insect B"].iloc[0]["Milestone date"],d+timedelta(days=2))

    def test_no_stalled_alert(self):
        d=date(2027,12,29)
        past,future=frames(d,[80,84]+[84]*20,[84,84,84,0,0,0,0])
        r=calendar_crossings(evs(),past,future,d)
        self.assertTrue(r.empty)
        self.assertEqual(next_reference_threshold(evs(),future,"Bloom").iloc[0]["Day"],34)

    def test_new_year_and_missing(self):
        d=date(2026,12,30)
        past,future=frames(d,[80,None],[None,None,40,85,85,85,85])
        r=calendar_crossings(evs(),past,future,d)
        self.assertEqual(len(r),3)
        self.assertEqual(r[r.Name=="Early bloom"].iloc[0]["Milestone date"],date(2027,1,1))
        self.assertEqual(r[r.Name=="Insect A"].iloc[0]["Milestone date"],date(2027,1,2))

    def test_no_invented_crossing_when_baseline_missing(self):
        d=date(2027,7,10)
        past,future=frames(d,[70,None],[95,95,95,95,95,95,95])
        self.assertTrue(calendar_crossings(evs(),past,future,d).empty)

    def test_host_text(self):
        r=host_filter(evs(),"MAPLE","Host Plant")
        self.assertEqual(list(r.Name),["Insect A"])
        self.assertEqual(len(host_filter(evs(),"","Host Plant")),4)

    def test_regional_state_routing(self):
        # Exact selected workbook (copied unchanged into test folder by runner).
        path=Path(__file__).with_name("scouting.xlsx")
        if not path.exists():
            path=Path(__file__).resolve().parent.parent/"dpc-scout-step1"/"scouting.xlsx"
        regional=load_calendar(path)["Regional Scouting"]
        d=date(2027,5,15)
        self.assertTrue(regional_advisories(regional,"IL",d).empty)
        ga=regional_advisories(regional,"GA",d)
        self.assertIn("Cottony Camellia Scale",set(ga.Pest))
        self.assertNotIn("Gloomy Scale",set(ga.Pest))
        wa=regional_advisories(regional,"WA",d,"Inland / east of Cascades")
        self.assertNotIn("Pacific Flatheaded Borer",set(wa.Pest))
        self.assertIn("Western Cherry Fruit Fly",set(wa.Pest))
        winter=regional_advisories(regional,"GA",date(2026,12,29))
        self.assertEqual(winter[winter.Pest=="Oak Lecanium"].iloc[0]["Advisory status"],"Outside approximate seasonal window")
        self.assertEqual(ga[ga.Pest=="Cottony Camellia Scale"].iloc[0]["Advisory status"],"Seasonal watch • approximate month")

if __name__=="__main__":
    unittest.main()
