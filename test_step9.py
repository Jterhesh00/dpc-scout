from datetime import date,timedelta
from pathlib import Path
import threading
import unittest
import pandas as pd
from crop_stage import estimate_stages,LIKELY_DORMANT,UNCONFIRMED,AUTO,ACTIVE
from host_stage import estimate_host_stages,apply_host_stages,ABSENT,UNCERTAIN,PRESENT
from forecasts import regional_advisories,infer_pnw_area,daily_regional
from scouting import load_calendar
from disease_library import validate_library
from disease_models import evaluate_diseases,ADVICE,DORMANT,STAGE_CHECK
from test_disease_models import timeline as synthetic_timeline,TODAY
from test_crop_stage import projection
from wetness import LIKELY
from scout_report import build_report
from test_scout_report import frames,disease
from weather import WeatherError
from weather_batch import WeatherCache

class Step9Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ds=load_calendar(Path(__file__).with_name("scouting.xlsx"))
        cls.events=ds["Phenology_Table"]
        cls.region=ds["Regional Scouting"]
        cls.lib,issues=validate_library(ds["Disease Model Plan"])
        assert not issues

    def mild(self,lat=30.7,recent=54,season=55,earlier=68):
        t=synthetic_timeline(temp=recent)
        hist=pd.DataFrame([{"Date":TODAY-timedelta(days=i),"High (°F)":(season if i<=45 else earlier)+6,
                           "Low (°F)":(season if i<=45 else earlier)-6,"Temperature coverage":"Available"}
                          for i in range(1,91)])
        p=projection()
        base=estimate_stages(t,p,TODAY,history=hist,latitude=lat)
        return t,hist,p,base

    def test_mild_winter_without_freezing(self):
        for kwargs in [dict(lat=30.7,recent=54,season=55,earlier=68),
                       dict(lat=45.5,recent=46,season=47,earlier=55)]:
            t,h,p,base=self.mild(**kwargs)
            self.assertTrue(base["Deciduous stage"].eq(LIKELY_DORMANT).all(),base.to_string())
            self.assertTrue(base["45-day days with freezing air minimum"].eq(0).all())
            st=estimate_host_stages(self.events,None,p,h,t,base,TODAY)
            for mid in ["APPLE_SCAB","ANTHRACNOSE","TAR_SPOT"]:
                self.assertTrue(st.loc[st["Model ID"]==mid,"Stage eligibility"].eq(ABSENT).all())
            self.assertTrue(st.loc[st["Model ID"]=="DOWNY_MILDEW","Stage eligibility"].eq(UNCERTAIN).all())

    def test_warm_subtropical_or_warming_not_dormant(self):
        for kwargs in [dict(lat=25.8,recent=69,season=68,earlier=77),
                       dict(recent=64,season=53,earlier=69),
                       dict(recent=56,season=56,earlier=59)]:
            _,_,_,base=self.mild(**kwargs)
            self.assertTrue(base["Deciduous stage"].eq(UNCONFIRMED).all())

    def test_mild_winter_releases_early_heat_or_manual_override(self):
        t,h,p,base=self.mild()
        p.loc[p.Date.map(lambda d:d.month==1),"Projected cumulative GDD 50"]=100
        after=estimate_stages(t,p,TODAY,history=h,latitude=30.7)
        self.assertTrue(after.loc[after.Date.map(lambda d:d.month==1),"Deciduous stage"].eq(UNCONFIRMED).all())
        st=estimate_host_stages(self.events,None,p,h,t,base,TODAY,confirmed={"APPLE_SCAB"})
        self.assertTrue(st.loc[st["Model ID"]=="APPLE_SCAB","Stage eligibility"].eq(PRESENT).all())

    def test_downy_mildew_weather_cue_requires_host(self):
        t,h,p,base=self.mild(recent=55,season=54)
        t["Wetness cue"]=LIKELY; t["RH (%)"]=98;t["Dew window"]=True
        raw=evaluate_diseases(t,self.lib,TODAY,weather_only_profiles=True)
        selectors=(raw["Model ID"]=="DOWNY_MILDEW")&(raw.Date==TODAY)
        self.assertEqual(raw.loc[selectors,"Weather screen"].iloc[0],ADVICE)
        st=estimate_host_stages(self.events,None,p,h,t,base,TODAY)
        self.assertEqual(apply_host_stages(raw,st).loc[selectors,"Weather screen"].iloc[0],STAGE_CHECK)
        st=estimate_host_stages(self.events,None,p,h,t,base,TODAY,confirmed={"DOWNY_MILDEW"})
        self.assertEqual(apply_host_stages(raw,st).loc[selectors,"Weather screen"].iloc[0],ADVICE)

    def test_regional_winter_portland_and_transition_area(self):
        t,h,p,base=self.mild(lat=45.5,recent=45,season=47,earlier=56)
        area=infer_pnw_area("OR",-122.68)
        self.assertEqual(area,"West of Cascades")
        result=regional_advisories(self.region,"OR",TODAY,area,base,p)
        visible=daily_regional(result)
        self.assertNotIn("Western Cherry Fruit Fly",set(result.Pest))
        for name in ["Balsam Twig Aphid","Douglas-fir Needle Midge","Obliquebanded Leafroller","Peach Twig Borer","Pandemis Leafroller"]:
            self.assertNotIn(name,set(visible.Pest))
        for name in ["San Jose Scale","Silverspotted Tiger Moth"]:
            self.assertIn(name,set(visible.Pest))
        self.assertEqual(infer_pnw_area("OR",-121.5),"Any / not specified")
        transition=regional_advisories(self.region,"OR",TODAY,infer_pnw_area("OR",-121.5),base,p)
        self.assertNotIn("Western Cherry Fruit Fly",set(daily_regional(transition).Pest))

    def test_spring_regional_references_return(self):
        result=daily_regional(regional_advisories(self.region,"OR",date(2027,4,15),"West of Cascades"))
        self.assertIn("Balsam Twig Aphid",set(result.Pest))
        self.assertIn("Douglas-fir Needle Midge",set(result.Pest))
        east=daily_regional(regional_advisories(self.region,"OR",date(2027,5,15),"Inland / east of Cascades"))
        self.assertIn("Western Cherry Fruit Fly",set(east.Pest))

    def test_one_card_per_disease_even_if_status_changes(self):
        day=date(2026,6,10)
        p,b,c,f=frames(day)
        s=disease(day)
        s.loc[(s["Model ID"]=="A")&(s.Date==day+timedelta(days=4)),"Weather screen"]=STAGE_CHECK
        r=build_report(pests=p,blooms=b,screens=s,regional=None,today=day,projection=f,completed=c)
        self.assertEqual(r["now"]["Finding"].tolist().count("A"),1)
        self.assertNotIn("A",r["future"]["Finding"].tolist())
        self.assertNotIn("A",r["stage_checks"]["Finding"].tolist())
        a=r["now"].loc[r["now"]["Finding"]=="A"].iloc[0]
        self.assertIn("Sun Jun 14 — "+STAGE_CHECK,a["Daily outlook"])

    def test_independent_weather_fetch_cache_and_error_retry(self):
        clock=[1.]
        cache=WeatherCache(max_entries=3,clock=lambda:clock[0])
        barrier=threading.Barrier(2,timeout=3)
        def synchronized(x):
            barrier.wait()
            return [x]
        values,errors=cache.batch({"one":(("a",),30,synchronized,(1,)),
                                   "two":(("b",),30,synchronized,(2,))})
        self.assertFalse(errors);self.assertEqual(values,{"one":[1],"two":[2]})
        values["one"].append(99)
        self.assertEqual(cache.get(("a",),30,lambda:[3]),[1])
        def fail():raise WeatherError("simulated outage")
        values,errors=cache.batch({"good":(("a",),30,fail,()),"bad":(("c",),30,fail,())})
        self.assertEqual(values,{"good":[1]});self.assertIn("bad",errors)
        self.assertEqual(cache.get(("c",),30,lambda:[7]),[7])
        clock[0]+=31
        self.assertEqual(cache.get(("a",),30,lambda:[4]),[4])

if __name__=="__main__":unittest.main()
