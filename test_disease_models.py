from datetime import date,datetime,timedelta,timezone
from pathlib import Path
import unittest
import pandas as pd
from disease_library import validate_library
from disease_models import (evaluate_diseases,mills_hours,boxwood_units,_rain_window,
                            MET,POSS,ADVICE,CLEAR,INCOMPLETE,EXCLUDED,REFERENCE,display_status)
from wetness import LIKELY,POSSIBLE,NO_CUE,UNKNOWN
from research_advisories import STAGE_REQUIRED, PROFILES

TODAY=date(2026,12,29)
def timeline(temp=40,cue=NO_CUE,rh=60):
    start=datetime.combine(TODAY-timedelta(days=14),datetime.min.time(),timezone.utc)
    rows=[]
    for i in range(21*24):
        dt=start+timedelta(hours=i)
        history=dt.date()<TODAY
        rows.append({"UTC":dt,"Time":dt,"Date":dt.date(),"Period":"History" if history else "Forecast",
                     "Source":"Observed station" if history else "NWS forecast","Data present":True,
                     "Temperature (°F)":temp,"RH (%)":rh,"Wetness cue":cue,
                     "Dew window":dt.hour<7 or dt.hour>=17,"VPD (kPa)":.5,
                     "Station rain (in)":0.0,"POP (%)":0,"QPF interval (in)":0,
                     "QPF interval (h)":1,"Conditions":"Clear"})
    return pd.DataFrame(rows)

class DiseaseModels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib,issues=validate_library(pd.read_excel(Path(__file__).with_name("scouting.xlsx"),sheet_name="Disease Model Plan"))
        assert not issues,issues
    def run_model(self,t,lib=None,intervals=(),excluded=()):
        return evaluate_diseases(t,self.lib if lib is None else lib,TODAY,intervals,excluded)
    def status(self,result,mid,day=TODAY):
        return result.loc[(result["Model ID"]==mid)&(result["Date"]==day),"Weather screen"].iloc[0]
    def test_boxwood_cultivar_thresholds_and_wetness_confidence(self):
        # 55 F yields 11.4 DH per wet hour: 5 hours reaches the watch,
        # 15 reaches the susceptible-cultivar threshold.
        for temp,hours,cue,expected in [
            (43,24,LIKELY,CLEAR),(44,24,LIKELY,CLEAR),
            (55,4,LIKELY,CLEAR),(55,5,LIKELY,ADVICE),
            (55,14,LIKELY,ADVICE),(55,15,LIKELY,MET),
            (55,5,POSSIBLE,ADVICE),(55,15,POSSIBLE,POSS),
        ]:
            with self.subTest(temp=temp,hours=hours,cue=cue):
                t=timeline(temp=temp)
                t.loc[(t.Date==TODAY)&(t.Time.dt.hour<hours),"Wetness cue"]=cue
                r=self.run_model(t)
                self.assertEqual(self.status(r,"BOXWOOD_BLIGHT"),expected)
                why=r.loc[(r["Model ID"]=="BOXWOOD_BLIGHT")&(r.Date==TODAY),"Reason"].iloc[0]
                if expected==ADVICE:
                    self.assertIn("highly susceptible cultivar watch",why)
                    self.assertIn("Watch",display_status("BOXWOOD_BLIGHT",expected))
                    if cue==POSSIBLE:self.assertIn("possible only",why)
                if expected==MET:self.assertIn("Elevated risk",display_status("BOXWOOD_BLIGHT",expected))
    def test_boxwood_drying_resets_episode(self):
        t=timeline(temp=55)
        mask=(t.Date==TODAY)&((t.Time.dt.hour<4)|t.Time.dt.hour.between(10,13))
        t.loc[mask,"Wetness cue"]=LIKELY
        self.assertEqual(self.status(self.run_model(t),"BOXWOOD_BLIGHT"),CLEAR)
        mask=(t.Date==TODAY)&((t.Time.dt.hour<4)|t.Time.dt.hour.between(9,12))
        t["Wetness cue"]=NO_CUE
        t.loc[mask,"Wetness cue"]=LIKELY
        self.assertEqual(self.status(self.run_model(t),"BOXWOOD_BLIGHT"),ADVICE)
    def test_curve(self):
        self.assertEqual(mills_hours(68),6)
        self.assertEqual(mills_hours(39),28)
        self.assertIsNone(mills_hours(33))
        self.assertEqual(boxwood_units(76),31.35)
        self.assertEqual(boxwood_units(79),21.29)
        self.assertEqual(boxwood_units(40),0)
    def test_winter(self):
        t=timeline()
        mask=(t.Date==TODAY)&(t.Time.dt.hour<12)
        t.loc[mask,"Wetness cue"]=LIKELY
        result=self.run_model(t)
        self.assertEqual(len(result),21*7)
        self.assertNotIn(MET,result["Weather screen"].tolist())
        self.assertEqual(self.status(result,"FIRE_BLIGHT"),STAGE_REQUIRED)
    def test_warm_night_cross_midnight(self):
        t=timeline(temp=68,rh=95)
        mask=((t.Date==TODAY)&(t.Time.dt.hour>=20))|((t.Date==TODAY+timedelta(days=1))&(t.Time.dt.hour<7))
        t.loc[mask,"Wetness cue"]=LIKELY
        result=self.run_model(t)
        for mid in ["APPLE_SCAB","BOXWOOD_BLIGHT","ROSE_BLACK_SPOT"]:
            self.assertEqual(self.status(result,mid,TODAY+timedelta(days=1)),MET)
        self.assertEqual(self.status(result,"ROSE_BLACK_SPOT"),CLEAR)
        self.assertEqual(self.status(result,"ROSE_BLACK_SPOT",TODAY+timedelta(days=2)),CLEAR)
    def test_possible_not_confirmed(self):
        t=timeline(temp=68)
        mask=(t.Date==TODAY)&(t.Time.dt.hour<8)
        t.loc[mask,"Wetness cue"]=POSSIBLE
        result=self.run_model(t)
        for mid in ["APPLE_SCAB","BOXWOOD_BLIGHT","ROSE_BLACK_SPOT"]:
            self.assertEqual(self.status(result,mid),POSS)
    def test_missing_break(self):
        t=timeline(temp=68)
        t.loc[(t.Date==TODAY)&(t.Time.dt.hour<10),"Wetness cue"]=LIKELY
        t.loc[(t.Date==TODAY)&(t.Time.dt.hour==5),"Wetness cue"]=UNKNOWN
        result=self.run_model(t)
        self.assertEqual(self.status(result,"ROSE_BLACK_SPOT"),INCOMPLETE)
        self.assertEqual(self.status(result,"APPLE_SCAB"),INCOMPLETE)
    def test_editable_and_excluded(self):
        t=timeline(temp=68,cue=LIKELY)
        lib=self.lib.copy()
        lib.loc[lib["Model ID"]=="ROSE_BLACK_SPOT","Wet hours min"]=20
        t.loc[t.Date<TODAY,"Wetness cue"]=NO_CUE
        t.loc[(t.Date==TODAY)&(t.Time.dt.hour>=8),"Wetness cue"]=NO_CUE
        r=self.run_model(t,lib,excluded={"APPLE_SCAB"})
        self.assertEqual(self.status(r,"APPLE_SCAB"),EXCLUDED)
        self.assertEqual(self.status(r,"ROSE_BLACK_SPOT"),CLEAR)
    def test_powdery_without_wetness(self):
        t=timeline(temp=75,rh=50)
        r=self.run_model(t)
        self.assertEqual(self.status(r,"POWDERY_MILDEW"),ADVICE)
        self.assertEqual(self.status(r,"ROSE_BLACK_SPOT"),CLEAR)
    def test_rain_not_multiplied(self):
        t=timeline(temp=72)
        rows=t.to_dict("records")
        start=datetime.combine(TODAY,datetime.min.time(),timezone.utc)
        intervals=[{"start":start,"end":start+timedelta(hours=6),"inches":.3},
                   {"start":start+timedelta(hours=6),"end":start+timedelta(hours=24),"inches":0}]
        i=14*24+23
        low,upper,complete=_rain_window(rows,intervals,i,24)
        self.assertAlmostEqual(low,.3)
        self.assertAlmostEqual(upper,.3)
        self.assertTrue(complete)
        r=self.run_model(t,intervals=intervals)
        self.assertNotEqual(self.status(r,"PHYTOPHTHORA_ROOT_ROT"),ADVICE)
    def test_rain_large(self):
        t=timeline(temp=72)
        start=datetime.combine(TODAY,datetime.min.time(),timezone.utc)
        intervals=[{"start":start,"end":start+timedelta(hours=6),"inches":1.3},
                   {"start":start+timedelta(hours=6),"end":start+timedelta(hours=24),"inches":0}]
        r=self.run_model(t,intervals=intervals)
        self.assertEqual(self.status(r,"PHYTOPHTHORA_ROOT_ROT"),ADVICE)
if __name__=="__main__": unittest.main()
