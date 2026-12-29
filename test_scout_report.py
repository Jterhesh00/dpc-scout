from datetime import date,timedelta
from pathlib import Path
import unittest
import pandas as pd
from scout_report import build_report, printable_html, fmt_dates
from disease_models import MET,POSS,ADVICE,CLEAR,REFERENCE,INCOMPLETE,EXCLUDED,evaluate_diseases
from disease_library import validate_library
from forecasts import calendar_crossings, host_filter, regional_advisories
from scouting import load_calendar
from test_disease_models import timeline, TODAY as DISEASE_TODAY

TODAY=date(2026,6,10)
def frames(today=TODAY):
    pestcols=["Milestone date","Name","Latin","Event","Day","Host Plant","Event Type","Timing Source","Host / Guidance Source","Timing","Local check"]
    def pest(delta,name,timing,event_type="Insect / mite"):
        return [today+timedelta(days=delta),name,"Latin","egg hatch" if event_type!="Bloom" else "first bloom",
                400,"Acer",event_type,"https://example.com/timing","",""+timing,"Confirm host and local presence"]
    p=pd.DataFrame([pest(-8,"Stale","Recently crossed"),pest(-7,"Recent","Recently crossed"),
                    pest(0,"Today","Estimated today"),pest(3,"Future","Projected"),pest(7,"Out of range","Projected")],columns=pestcols)
    b=pd.DataFrame([pest(0,"Bloom now","Estimated today","Bloom"),pest(3,"Bloom later","Projected","Bloom")],columns=pestcols)
    completed=pd.DataFrame({"Date":[today-timedelta(days=i) for i in range(1,9)],"Cumulative GDD 50":[390-i for i in range(8)]})
    projection=pd.DataFrame({"Date":[today+timedelta(days=i) for i in range(7)],
                             "Projected cumulative GDD 50":[400+i*5 for i in range(7)],"Status":"Forecast"})
    return p,b,completed,projection

def disease(today=TODAY):
    rows=[]
    def add(mid,status,delta,reason="Weather cue"):
        rows.append({"Model ID":mid,"Disease":mid,"Date":today+timedelta(days=delta),
                     "Weather screen":status,"Scouting action":"Inspect host leaves","Key hosts":"Boxwood",
                     "First trigger (local)":"08:00 CDT","Reason":reason,"Research source":"https://example.com/source"})
    add("A",POSS,0); add("A",MET,2); add("A",MET,3); add("A",POSS,4)
    add("B",ADVICE,1); add("B",ADVICE,3); add("C",REFERENCE,0)
    add("D",INCOMPLETE,6); add("E",EXCLUDED,0); add("F",CLEAR,0)
    add("G",MET,-1); add("G",MET,7)
    return pd.DataFrame(rows)

def region():
    rows=[{"Pest":"Regional pest","Key Host Plants":"Host","Advisory status":"Seasonal watch • approximate month",
           "Timing / Trigger":"Spring","Scouting Action":"Inspect","Applicability / Model Area":"Midwest",
           "Research Source":"https://example.com/region"},
          {"Pest":"Outside","Key Host Plants":"Host","Advisory status":"Outside approximate seasonal window",
           "Timing / Trigger":"Fall","Scouting Action":"Inspect","Applicability / Model Area":"Midwest",
           "Research Source":"https://example.com/region"}]
    return pd.DataFrame(rows)

class ScoutReportTests(unittest.TestCase):
    def report(self,*,screens=True,today=TODAY,missing=False,filter_host=False):
        p,b,c,f=frames(today)
        if missing:
            f.loc[3,"Projected cumulative GDD 50"]=None
            c=None
        return build_report(pests=host_filter(p,"nonmatching","Host Plant") if filter_host else p,
                            blooms=b,screens=disease(today) if screens is True else screens,
                            regional=region(),today=today,projection=f,completed=c,
                            host_query="nonmatching" if filter_host else "",state_note="Ohio-derived reference")

    def test_dates_and_counts(self):
        r=self.report()
        self.assertEqual(r["now_pest_count"],2)
        self.assertEqual(r["future_pest_count"],1)
        self.assertEqual(r["disease_count"],2)
        self.assertEqual(r["reference_count"],1)
        self.assertEqual(r["incomplete_count"],1)
        self.assertEqual(r["excluded_count"],1)
        self.assertEqual(set(r["now"]["Finding"]),{"Recent","Today","A"})
        self.assertEqual(set(r["future"]["Finding"]),{"Future","A","B"})
        self.assertEqual(len(r["blooms"]),2)
        self.assertEqual(list(r["regional"]["Pest"]),["Regional pest"])

    def test_daily_disease_status_preserved(self):
        r=self.report()
        a_now=r["now"].loc[r["now"]["Finding"]=="A"].iloc[0]
        self.assertIn(POSS,a_now["Type / status"])
        a_future=r["future"].loc[r["future"]["Finding"]=="A"]
        self.assertEqual(set(a_future["Type / status"]),{"Disease — "+MET,"Disease — "+POSS})
        met=a_future[a_future["Type / status"]=="Disease — "+MET].iloc[0]
        self.assertIn("Jun 12",met["When"]); self.assertIn("Jun 13",met["When"])
        self.assertNotIn("Jun 14",met["When"])
        b=r["future"].loc[r["future"]["Finding"]=="B"].iloc[0]
        self.assertIn("Jun 11",b["When"]); self.assertIn("Jun 13",b["When"])
        self.assertNotIn("Jun 12",b["When"])

    def test_unavailable_and_filter(self):
        r=self.report(screens=None,missing=True,filter_host=True)
        self.assertIsNone(r["disease_count"])
        self.assertTrue(r["now"].empty); self.assertTrue(r["future"].empty)
        self.assertEqual(len(r["blooms"]),2)
        joined=" ".join(r["warnings"])
        self.assertIn("Disease outlook unavailable",joined)
        self.assertIn("Projected GDD incomplete",joined)
        self.assertIn("Recent historical",joined)
        r=self.report(screens=pd.DataFrame())
        self.assertEqual(r["disease_count"],0)
        self.assertIn("No disease library records", " ".join(r["warnings"]))

    def test_year_boundary_and_print(self):
        r=self.report(today=date(2026,12,29))
        self.assertIn("January 1", " ".join(r["model_notes"]))
        self.assertNotIn("January 1", " ".join(r["warnings"]))
        html=printable_html(r,"<script>bad</script>","2026-12-29 10:00 CST","NWS")
        self.assertIn("&lt;script&gt;bad&lt;/script&gt;",html)
        self.assertNotIn("<script>",html)
        self.assertIn("Scout now",html)
        self.assertIn("Next six days",html)
        self.assertIn("https://example.com/source",html)
        self.assertIn("Coverage and limitations",html)
        self.assertIn("not confirmed disease",html)

    def test_coverage_notes_are_not_data_errors(self):
        from disease_models import DORMANT
        d=disease()
        gated=d.loc[d["Model ID"]=="F"].copy()
        gated["Weather-only result"]=MET
        gated["Weather screen"]=DORMANT
        d=d.loc[d["Model ID"]!="F"].copy()
        d["Weather-only result"]=d["Weather screen"]
        r=self.report(screens=pd.concat([d,gated],ignore_index=True))
        self.assertEqual(r["reference_count"],1)
        self.assertEqual(r["dormant_count"],1)
        self.assertEqual(r["withheld_count"],1)
        self.assertIn("1 had weather-only alerts withheld", " ".join(r["model_notes"]))
        self.assertIn("reference-only diseases", " ".join(r["model_notes"]))
        self.assertNotIn("reference-only", " ".join(r["warnings"]))
        self.assertNotIn("dormant-stage filter", " ".join(r["warnings"]))
        self.assertIn("incomplete inputs", " ".join(r["warnings"]))
        html=printable_html(r,"Test","Test")
        self.assertIn("Data coverage issues",html)
        self.assertIn("reference-only diseases",html)

    def test_boxwood_labels_in_report_and_print(self):
        from dashboard_ui import report_cards
        d=disease()
        boxwood=d.loc[d["Model ID"]=="A"].copy()
        boxwood["Model ID"]="BOXWOOD_BLIGHT"
        boxwood["Disease"]="Boxwood blight"
        boxwood.loc[boxwood["Date"]==TODAY,"Weather screen"]=ADVICE
        r=self.report(screens=boxwood)
        self.assertIn("Watch — highly susceptible cultivars",r["now"].iloc[-1]["Type / status"])
        self.assertIn("Elevated risk — susceptible cultivars"," ".join(r["future"]["Type / status"]))
        self.assertIn("Possible elevated risk"," ".join(r["future"]["Type / status"]))
        self.assertIn('data-tone="advisory"',report_cards(r["now"],"now"))
        self.assertIn('data-tone="threshold"',report_cards(r["future"],"future"))
        self.assertIn("Watch — highly susceptible cultivars",printable_html(r,"Test","Test"))

    def test_full_workbook_integration(self):
        dataset=load_calendar(Path(__file__).with_name("scouting.xlsx"))
        lib,issues=validate_library(dataset["Disease Model Plan"])
        self.assertFalse(issues)
        t=timeline(temp=40)
        screens=evaluate_diseases(t,lib,DISEASE_TODAY)
        p,b,c,f=frames(DISEASE_TODAY)
        # Real GDD event schema and disease results, not independent sample rows.
        crossings=calendar_crossings(dataset["Phenology_Table"],c,f,DISEASE_TODAY)
        local=regional_advisories(dataset["Regional Scouting"],"IL",DISEASE_TODAY)
        r=build_report(pests=crossings[crossings["Event Type"]=="Insect / mite"],
                       blooms=crossings[crossings["Event Type"]=="Bloom"],screens=screens,
                       regional=local,today=DISEASE_TODAY,projection=f,completed=c)
        self.assertEqual(r["reference_count"],1)
        self.assertEqual(r["stage_required_count"],7)
        self.assertEqual(r["screened_count"],13)
        self.assertTrue("DPC Scout" in printable_html(r,"Illinois","Test"))
        self.assertIsNotNone(r["disease_count"])
if __name__=="__main__": unittest.main()
