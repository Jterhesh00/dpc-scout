from pathlib import Path
import unittest
import pandas as pd
from disease_models import evaluate_diseases,ADVICE,CLEAR,INCOMPLETE,REFERENCE,EXCLUDED
from disease_library import validate_library
from research_advisories import PROFILES,STAGE_REQUIRED,enrich_library
from test_disease_models import timeline,TODAY
from wetness import LIKELY,POSSIBLE,NO_CUE,UNKNOWN,FROZEN

class ResearchAdvisoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib,issues=validate_library(pd.read_excel(Path(__file__).with_name("scouting.xlsx"),sheet_name="Disease Model Plan"))
        assert not issues
    def status(self,r,mid):
        return r.loc[(r["Model ID"]==mid)&(r.Date==TODAY),"Weather screen"].iloc[0]
    def test_each_profile_needs_confirmed_stage(self):
        t=timeline(temp=72,cue=LIKELY,rh=98)
        r=evaluate_diseases(t,self.lib,TODAY)
        for mid in PROFILES:
            self.assertEqual(self.status(r,mid),STAGE_REQUIRED)
        self.assertEqual(self.status(r,"FUNGAL_LEAF_SPOTS"),REFERENCE)
    def test_all_seven_produce_conditional_advisories(self):
        for mid,temp,hours in [
            ("FIRE_BLIGHT",74,1),("BROWN_ROT",74,5),
            ("ANTHRACNOSE",52,1),("TAR_SPOT",55,4),
            ("ALTERNARIA",75,6),("SEPTORIA",62,2),("SCLEROTINIA",65,6),
        ]:
            with self.subTest(mid=mid):
                t=timeline(temp=temp,rh=95)
                idx=(t.Date==TODAY)&(t.Time.dt.hour<hours)
                t.loc[idx,"Wetness cue"]=LIKELY
                if mid=="SEPTORIA":
                    t.loc[idx,"Conditions"]="Rain";t.loc[idx,"POP (%)"]=100
                r=evaluate_diseases(t,self.lib,TODAY,confirmed_stages={mid})
                self.assertEqual(self.status(r,mid),ADVICE)
                self.assertEqual(self.status(r,"FUNGAL_LEAF_SPOTS"),REFERENCE)
                for other in set(PROFILES)-{mid}:
                    self.assertEqual(self.status(r,other),STAGE_REQUIRED)
    def test_frozen_dry_and_missing_do_not_produce_advisories(self):
        for temp,cue,expected in [(25,FROZEN,CLEAR),(74,NO_CUE,CLEAR),(float("nan"),UNKNOWN,INCOMPLETE)]:
            with self.subTest(temp=temp,cue=cue):
                t=timeline(temp=temp,cue=cue)
                if cue==UNKNOWN:t["Data present"]=False
                r=evaluate_diseases(t,self.lib,TODAY,confirmed_stages=PROFILES)
                for mid in PROFILES:self.assertEqual(self.status(r,mid),expected)
    def test_brown_rot_duration_and_exclusion(self):
        t=timeline(temp=74)
        idx=(t.Date==TODAY)&(t.Time.dt.hour<4)
        t.loc[idx,"Wetness cue"]=LIKELY
        self.assertEqual(self.status(evaluate_diseases(t,self.lib,TODAY,confirmed_stages={"BROWN_ROT"}),"BROWN_ROT"),CLEAR)
        idx=(t.Date==TODAY)&(t.Time.dt.hour<5)
        t.loc[idx,"Wetness cue"]=POSSIBLE
        r=evaluate_diseases(t,self.lib,TODAY,confirmed_stages={"BROWN_ROT"})
        self.assertEqual(self.status(r,"BROWN_ROT"),ADVICE)
        self.assertIn("includes possible wetting",r.loc[(r["Model ID"]=="BROWN_ROT")&(r.Date==TODAY),"Reason"].iloc[0])
        self.assertEqual(self.status(evaluate_diseases(t,self.lib,TODAY,confirmed_stages={"BROWN_ROT"},excluded={"BROWN_ROT"}),"BROWN_ROT"),EXCLUDED)
    def test_source_overlay_is_scoped_and_preserves_workbook(self):
        original=self.lib.copy(deep=True)
        lib=enrich_library(self.lib)
        pd.testing.assert_frame_equal(self.lib,original)
        changed_ids=set(PROFILES)|{"FUNGAL_LEAF_SPOTS","DOWNY_MILDEW"}
        pd.testing.assert_frame_equal(lib.loc[~lib["Model ID"].isin(changed_ids)],original.loc[~original["Model ID"].isin(changed_ids)])
        for mid,p in PROFILES.items():
            row=lib.loc[lib["Model ID"]==mid].iloc[0]
            self.assertEqual(row["Research source"],p["source"])
            self.assertEqual(row["Model-specific rule / limitations"],p["rule"])

if __name__=="__main__": unittest.main()
