from datetime import date,timedelta
from pathlib import Path
import unittest
import pandas as pd
from scouting import load_calendar
from disease_library import validate_library
from crop_stage import estimate_stages,AUTO,LEAFLESS,ACTIVE,MIXED
from host_stage import (estimate_host_stages,apply_host_stages,PRESENT,ABSENT,UNCERTAIN,
                        BLOOM_EST,OUTSIDE_BLOOM)
from disease_models import evaluate_diseases,ADVICE,MET,POSS,DORMANT,STAGE_CHECK,EXCLUDED,INCOMPLETE,REFERENCE
from wetness import LIKELY,NO_CUE
from test_disease_models import timeline as synthetic_timeline,TODAY as WINTER
from test_crop_stage import cold_weather,projection as winter_projection
from test_scout_report import frames
from scout_report import build_report,printable_html
from dashboard_ui import report_cards

class HostStageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ds=load_calendar(Path(__file__).with_name("scouting.xlsx"))
        cls.events=ds["Phenology_Table"]
        cls.lib,issues=validate_library(ds["Disease Model Plan"])
        assert not issues

    def scenario(self,day,heat,temp=65,cold_anchor=True,freeze=False,mode=AUTO,confirmed=(),events=None):
        t=synthetic_timeline(temp=temp,cue=LIKELY,rh=98)
        delta=day-WINTER
        t["Date"]=t.Date.map(lambda v:v+delta)
        t["Time"]=t.Time+pd.Timedelta(delta)
        t["UTC"]=t.UTC+pd.Timedelta(delta)
        if freeze:
            t.loc[(t.Date==day)&(t.Time.dt.hour<2),"Temperature (°F)"]=29
        # Construct a continuous known annual timeline with a simulated 
        # steadily increasing cumulative heat total and an observed cold season.
        start=date(day.year,1,1)
        count=(day-start).days
        completed=pd.DataFrame({"Date":[start+timedelta(days=i) for i in range(count)],
             "Cumulative GDD 50":[heat*i/max(count,1) for i in range(count)]})
        p=pd.DataFrame({"Date":[day+timedelta(days=i) for i in range(7)],
                        "Projected cumulative GDD 50":[heat+i*5 for i in range(7)],
                        "Status":"Forecast"})
        history=pd.DataFrame([{"Date":start+timedelta(days=i),
                  "High (°F)":42 if cold_anchor and i<45 else 70,
                  "Low (°F)":25 if cold_anchor and i<45 else 55,
                  "Temperature coverage":"Available"} for i in range(count)])
        base=estimate_stages(t,p,day,mode,history=history)
        stage=estimate_host_stages(self.events if events is None else events,completed,p,history,t,base,day,mode,confirmed)
        raw=evaluate_diseases(t,self.lib,day,weather_only_profiles=True)
        return stage,apply_host_stages(raw,stage),p,completed

    def row(self,df,mid,day):
        return df.loc[(df["Model ID"]==mid)&(df.Date==day)].iloc[0]

    def test_winter_all_stage_dependent_woody_alerts_withheld(self):
        t=cold_weather();p=winter_projection()
        base=estimate_stages(t,p,WINTER)
        stages=estimate_host_stages(self.events,None,p,None,t,base,WINTER)
        raw=evaluate_diseases(t,self.lib,WINTER,weather_only_profiles=True)
        result=apply_host_stages(raw,stages)
        for mid in {"APPLE_SCAB","BACTERIAL_BLIGHT","FIRE_BLIGHT","BROWN_ROT","TAR_SPOT","ANTHRACNOSE","ALTERNARIA","SEPTORIA"}:
            self.assertEqual(self.row(result,mid,WINTER)["Weather screen"],DORMANT)
        for mid in {"BOXWOOD_BLIGHT","PYTHIUM_ROOT_ROT","PHYTOPHTHORA_ROOT_ROT"}:
            self.assertEqual(self.row(result,mid,WINTER)["Weather screen"],self.row(raw,mid,WINTER)["Weather screen"])
        self.assertEqual(self.row(result,"FUNGAL_LEAF_SPOTS",WINTER)["Weather screen"],REFERENCE)

    def test_bloom_window_is_per_host_and_freeze_does_not_reset(self):
        d=date(2027,4,15)
        stages,screens,_,_=self.scenario(d,170,temp=74,freeze=True)
        for mid in {"FIRE_BLIGHT","BROWN_ROT"}:
            r=self.row(stages,mid,d)
            self.assertEqual(r["Crop stage"],BLOOM_EST)
            self.assertEqual(r["Stage eligibility"],PRESENT)
            self.assertIn("≤32",r["Air freeze cue"])
            self.assertEqual(self.row(screens,mid,d)["Weather screen"],ADVICE)
        self.assertEqual(self.row(stages,"TAR_SPOT",d)["Stage eligibility"],UNCERTAIN)

    def test_late_after_bloom_window_stage_gate_and_override(self):
        d=date(2027,7,1)
        normal,output,_,_=self.scenario(d,1100,temp=74)
        self.assertEqual(self.row(normal,"FIRE_BLIGHT",d)["Crop stage"],OUTSIDE_BLOOM)
        self.assertEqual(self.row(output,"FIRE_BLIGHT",d)["Weather screen"],DORMANT)
        _,overridden,_,_=self.scenario(d,1100,temp=74,confirmed={"FIRE_BLIGHT"})
        self.assertEqual(self.row(overridden,"FIRE_BLIGHT",d)["Weather screen"],ADVICE)

    def test_cool_season_can_anchor_without_a_freeze(self):
        from host_stage import _cold_anchor
        start=date(2027,1,1)
        daily={start+timedelta(days=i):{"mean":42,"low":36,"high":48} for i in range(45)}
        self.assertTrue(_cold_anchor(daily,2027,date(2027,3,1)))
        warm={d:{"mean":65,"low":55,"high":75} for d in daily}
        self.assertFalse(_cold_anchor(warm,2027,date(2027,3,1)))

    def test_reference_bloom_windows_are_distinct_by_host(self):
        day=date(2027,7,1)
        stages,screens,_,_=self.scenario(day,350,temp=74)
        self.assertEqual(self.row(stages,"FIRE_BLIGHT",day)["Crop stage"],OUTSIDE_BLOOM)
        self.assertEqual(self.row(stages,"BROWN_ROT",day)["Crop stage"],BLOOM_EST)
        self.assertEqual(self.row(screens,"FIRE_BLIGHT",day)["Weather screen"],DORMANT)
        self.assertEqual(self.row(screens,"BROWN_ROT",day)["Weather screen"],ADVICE)

    def test_warm_climate_bloom_stage_uncertain_not_dormant(self):
        d=date(2027,3,15)
        stages,screens,_,_=self.scenario(d,170,temp=74,cold_anchor=False)
        self.assertEqual(self.row(stages,"FIRE_BLIGHT",d)["Stage eligibility"],UNCERTAIN)
        self.assertEqual(self.row(screens,"FIRE_BLIGHT",d)["Weather screen"],STAGE_CHECK)
        self.assertEqual(self.row(screens,"ALTERNARIA",d)["Weather screen"],ADVICE)
        self.assertEqual(self.row(stages,"SCLEROTINIA",d)["Stage eligibility"],UNCERTAIN)

    def test_missing_gdd_or_bloom_data_no_false_stage_eligibility(self):
        d=date(2027,4,15)
        for events in [self.events.iloc[:0]]:
            stages,screens,_,_=self.scenario(d,170,temp=74,events=events)
            self.assertEqual(self.row(stages,"FIRE_BLIGHT",d)["Stage eligibility"],UNCERTAIN)
            self.assertEqual(self.row(screens,"FIRE_BLIGHT",d)["Weather screen"],STAGE_CHECK)
        t=synthetic_timeline(temp=74,cue=LIKELY,rh=98)
        p=winter_projection();p["Projected cumulative GDD 50"]=None
        base=estimate_stages(t,p,WINTER)
        stage=estimate_host_stages(self.events,None,p,None,t,base,WINTER)
        self.assertEqual(self.row(stage,"FIRE_BLIGHT",WINTER)["Stage eligibility"],UNCERTAIN)

    def test_grower_stage_override_outranks_general_leafless(self):
        d=date(2027,4,15)
        stages,screens,_,_=self.scenario(d,170,temp=74,mode=LEAFLESS,confirmed={"FIRE_BLIGHT"})
        self.assertEqual(self.row(screens,"FIRE_BLIGHT",d)["Weather screen"],ADVICE)
        self.assertEqual(self.row(screens,"BROWN_ROT",d)["Weather screen"],DORMANT)
        raw=screens.copy()
        raw.loc[raw["Model ID"]=="FIRE_BLIGHT","Weather screen"]=EXCLUDED
        self.assertEqual(self.row(apply_host_stages(raw,stages),"FIRE_BLIGHT",d)["Weather screen"],EXCLUDED)
        raw.loc[raw["Model ID"]=="FIRE_BLIGHT","Weather screen"]=INCOMPLETE
        raw.loc[raw["Model ID"]=="FIRE_BLIGHT","Reason"]="Check model parameters: invalid"
        self.assertEqual(self.row(apply_host_stages(raw,stages),"FIRE_BLIGHT",d)["Weather screen"],INCOMPLETE)

    def test_stage_checks_separate_in_report_and_print(self):
        d=date(2027,4,15)
        _,screens,p,c=self.scenario(d,170,temp=65)
        s=screens[screens["Model ID"]=="SCLEROTINIA"]
        self.assertEqual(self.row(s,"SCLEROTINIA",d)["Weather screen"],STAGE_CHECK)
        pests,blooms,_,_=frames(d)
        report=build_report(pests=pests.iloc[:0],blooms=blooms.iloc[:0],screens=s,
                            regional=None,today=d,projection=p,completed=c)
        self.assertEqual(report["disease_count"],0)
        self.assertEqual(report["stage_check_count"],1)
        self.assertEqual(report["now"].shape[0],0)
        self.assertIn("Sclerotinia",report["stage_checks"].iloc[0]["Finding"])
        self.assertIn("Verify host stage",printable_html(report,"Test","Test"))
        self.assertIn("verify stage",report_cards(report["stage_checks"],"stage_checks"))

if __name__=="__main__":unittest.main()
