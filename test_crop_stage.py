from datetime import date,timedelta
from pathlib import Path
import unittest
import pandas as pd

from crop_stage import (AUTO,LEAFLESS,ACTIVE,MIXED,LIKELY_DORMANT,CONFIRMED_DORMANT,
                        UNCONFIRMED,ACTIVE_SELECTED,estimate_stages,apply_stage_gate)
from disease_models import evaluate_diseases,DORMANT,POSS,MET,ADVICE,EXCLUDED
from disease_library import validate_library
from scout_report import build_report,printable_html
from test_scout_report import frames
from test_disease_models import timeline as synthetic_timeline,TODAY
from wetness import LIKELY,POSSIBLE,NO_CUE

TARGET=TODAY+timedelta(days=6)

def cold_weather():
    t=synthetic_timeline(temp=40)
    # Strong historical cold signal but a mild rain day can still satisfy
    # a weather-only Mills response. Make the final day a 45F wet event.
    t.loc[t.Time.dt.hour<8,"Temperature (°F)"]=28
    idx=(t.Date==TARGET)&(t.Time.dt.hour<19)
    t.loc[t.Date==TARGET,"Temperature (°F)"]=45
    t.loc[idx,"Wetness cue"]=POSSIBLE
    t.loc[idx,"RH (%)"]=95
    t.loc[idx,"Conditions"]="Rain"
    t.loc[idx,"POP (%)"]=70
    t.loc[idx,"VPD (kPa)"]=.2
    return t

def projection(today=TODAY):
    return pd.DataFrame({"Date":[today+timedelta(days=i) for i in range(7)],
                         "Projected cumulative GDD 50":[3393.9 if (today+timedelta(days=i)).month==12 else 0 for i in range(7)],
                         "Status":"Forecast"})

def get_status(screen,mid,day=TARGET):
    return screen.loc[(screen["Model ID"]==mid)&(screen.Date==day),"Weather screen"].iloc[0]

class CropStageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib,issues=validate_library(pd.read_excel(Path(__file__).with_name("scouting.xlsx"),sheet_name="Disease Model Plan"))
        assert not issues,issues

    def test_winter_report_suppresses_leaf_and_shoot_not_roots(self):
        t=cold_weather()
        p=projection()
        stages=estimate_stages(t,p,TODAY,AUTO)
        self.assertTrue(stages["Deciduous stage"].eq(LIKELY_DORMANT).all(),stages.to_string())
        raw=evaluate_diseases(t,self.lib,TODAY)
        self.assertEqual(get_status(raw,"APPLE_SCAB"),POSS)
        self.assertEqual(get_status(raw,"BACTERIAL_BLIGHT"),ADVICE)
        self.assertEqual(get_status(raw,"PYTHIUM_ROOT_ROT"),ADVICE)
        gated=apply_stage_gate(raw,stages)
        self.assertEqual(get_status(gated,"APPLE_SCAB"),DORMANT)
        self.assertEqual(get_status(gated,"BACTERIAL_BLIGHT"),DORMANT)
        self.assertEqual(get_status(gated,"PYTHIUM_ROOT_ROT"),ADVICE)
        apple=gated[(gated["Model ID"]=="APPLE_SCAB")&(gated.Date==TARGET)].iloc[0]
        self.assertEqual(apple["Weather-only result"],POSS)
        self.assertTrue(pd.isna(apple["First trigger (local)"]))
        pests,blooms,completed,_=frames(TODAY)
        report=build_report(pests=pests.iloc[:0],blooms=blooms.iloc[:0],screens=gated,
                            regional=None,today=TODAY,projection=p,completed=completed,
                            stage_note="Likely dormant")
        self.assertNotIn("Apple scab",report["future"]["Finding"].tolist())
        self.assertNotIn("Bacterial blight",report["future"]["Finding"].tolist())
        self.assertIn("Pythium root rot",report["roots"]["Finding"].tolist())
        self.assertEqual(report["disease_count"],0)
        self.assertEqual(report["root_count"],1)
        self.assertEqual(report["dormant_count"],4)
        html=printable_html(report,"Test Illinois","Test")
        self.assertIn("Root-zone checks",html)
        self.assertIn("Likely dormant",html)
        self.assertNotIn(">Apple scab<",html)


    def test_mild_winter_with_established_cold_season(self):
        # Synthetic McMinnville-like winter, NOT downloaded weather.
        # Older cold days establish season; recent mild days and a warm wet
        # afternoon would have defeated the old 42F/55F gate.
        weather=synthetic_timeline(temp=49)
        weather.loc[weather.Time.dt.hour.between(12,17),"Temperature (°F)"]=62
        history=pd.DataFrame([
            {"Date": TODAY-timedelta(days=i),
             "High (°F)": 54 if i>14 else 62,
             "Low (°F)": 30 if i>14 else 39,
             "Temperature coverage":"Available"}
            for i in range(1,46)
        ])
        p=projection()
        # Realistic small new-year heat accumulation remains below the
        # intentionally conservative spring-release safeguard.
        p.loc[p.Date.map(lambda d:d.month==1),"Projected cumulative GDD 50"]=[4,8,12,16]
        stages=estimate_stages(weather,p,TODAY,AUTO,history=history)
        self.assertTrue(stages["Deciduous stage"].eq(LIKELY_DORMANT).all(),stages.to_string())
        self.assertGreater(stages.iloc[0]["Today's high (°F)"],55)
        self.assertGreater(stages.iloc[0]["Prior mean air temp (°F)"],42)
        self.assertEqual(stages.iloc[0]["45-day complete-enough days"],45)
        idx=(weather.Date==TODAY)&(weather.Time.dt.hour<18)
        weather.loc[idx,"Wetness cue"]=LIKELY
        weather.loc[idx,"RH (%)"]=95
        raw=evaluate_diseases(weather,self.lib,TODAY)
        self.assertEqual(get_status(raw,"APPLE_SCAB",TODAY),MET)
        gated=apply_stage_gate(raw,stages)
        self.assertEqual(get_status(gated,"APPLE_SCAB",TODAY),DORMANT)
        # Without older cold history, no automatic assumption is made.
        self.assertTrue(estimate_stages(weather,p,TODAY,AUTO)["Deciduous stage"].eq(UNCONFIRMED).all())

    def test_mild_winter_releases_on_extended_warm_weather(self):
        history=pd.DataFrame([
            {"Date":TODAY-timedelta(days=i),"High (°F)":54,
             "Low (°F)":30,"Temperature coverage":"Available"}
            for i in range(1,46)
        ])
        # Hourly recent evidence supersedes coarse gridded history.
        weather=synthetic_timeline(temp=64)
        stages=estimate_stages(weather,projection(),TODAY,AUTO,history=history)
        self.assertTrue(stages["Deciduous stage"].eq(UNCONFIRMED).all())
        self.assertIn("exceeds 55",stages.iloc[0]["Stage reason"])

    def test_override_enables_weather_signal(self):
        t=cold_weather(); p=projection()
        raw=evaluate_diseases(t,self.lib,TODAY)
        for mode in (ACTIVE,MIXED):
            stages=estimate_stages(t,p,TODAY,mode)
            gated=apply_stage_gate(raw,stages)
            self.assertEqual(get_status(gated,"APPLE_SCAB"),POSS)
        stages=estimate_stages(None,p,TODAY,LEAFLESS)
        self.assertTrue(stages["Deciduous stage"].eq(CONFIRMED_DORMANT).all())
        self.assertEqual(get_status(apply_stage_gate(raw,stages),"APPLE_SCAB"),DORMANT)

    def test_warm_south_not_dormant(self):
        t=synthetic_timeline(temp=68)
        stages=estimate_stages(t,projection(),TODAY,AUTO)
        self.assertTrue(stages["Deciduous stage"].eq(UNCONFIRMED).all())

    def test_spring_heat_and_missing_data_prevent_inference(self):
        t=cold_weather()
        p=projection()
        p.loc[p.Date==TARGET,"Projected cumulative GDD 50"]=100
        self.assertEqual(estimate_stages(t,p,TODAY,AUTO).iloc[-1]["Deciduous stage"],UNCONFIRMED)
        p.loc[p.Date==TARGET,"Projected cumulative GDD 50"]=None
        self.assertEqual(estimate_stages(t,p,TODAY,AUTO).iloc[-1]["Deciduous stage"],UNCONFIRMED)
        missing=t.copy()
        missing.loc[missing.Date<TODAY,"Data present"]=False
        self.assertEqual(estimate_stages(missing,projection(),TODAY,AUTO).iloc[0]["Deciduous stage"],UNCONFIRMED)
        self.assertTrue(estimate_stages(None,projection(),TODAY,AUTO)["Deciduous stage"].eq(UNCONFIRMED).all())

    def test_late_spring_frost_does_not_reset_dormancy(self):
        t=cold_weather()
        delta=date(2027,5,1)-TODAY
        t["Date"]=t.Date.map(lambda v:v+delta)
        p=projection(date(2027,5,1))
        self.assertTrue(estimate_stages(t,p,date(2027,5,1),AUTO)["Deciduous stage"].eq(UNCONFIRMED).all())

    def test_evergreen_not_blanket_gated_and_exclusion_preserved(self):
        t=cold_weather()
        idx=(t.Date==TARGET)&(t.Time.dt.hour<10)
        t.loc[idx,"Temperature (°F)"]=54
        t.loc[idx,"Wetness cue"]=LIKELY
        p=projection()
        raw=evaluate_diseases(t,self.lib,TODAY,excluded={"APPLE_SCAB"})
        stages=estimate_stages(t,p,TODAY,AUTO)
        gated=apply_stage_gate(raw,stages)
        self.assertEqual(get_status(gated,"APPLE_SCAB"),EXCLUDED)
        self.assertEqual(get_status(raw,"BOXWOOD_BLIGHT"),ADVICE)
        self.assertEqual(get_status(gated,"BOXWOOD_BLIGHT"),ADVICE)

if __name__=="__main__": unittest.main()
