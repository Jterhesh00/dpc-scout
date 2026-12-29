from pathlib import Path
from datetime import date,timedelta
import unittest
import tomllib
import pandas as pd
from dashboard_ui import (CSS,logo_uri,brand_header,metric_grid,forecast_grid,report_cards,empty_state)
from scout_report import build_report,printable_html
from test_scout_report import frames,disease,region,TODAY

ROOT=Path(__file__).resolve().parent
class DashboardTests(unittest.TestCase):
    def test_brand_exact_palette_and_logo(self):
        uri=logo_uri(ROOT/"dpc_logo.webp")
        self.assertTrue(uri.startswith("data:image/webp;base64,"))
        self.assertIn("DPC Horticulture logo",brand_header(uri))
        self.assertIn("DPC Scout",brand_header(""))
        theme=tomllib.loads((ROOT/".streamlit/config.toml").read_text())["theme"]
        self.assertEqual(theme["backgroundColor"],"#DDD6C8")
        self.assertEqual(theme["textColor"],"#272727")
        self.assertEqual(theme["primaryColor"],"#272727")
        for v in [CSS,(ROOT/"app.py").read_text(),(ROOT/"scout_report.py").read_text(),str(theme)]:
            self.assertNotIn("#00758c",v.lower())
            self.assertNotIn("#6a2b42",v.lower())
            self.assertNotIn("#17655e",v.lower())
    def test_all_action_rows_render_and_safe(self):
        p,b,c,f=frames()
        r=build_report(pests=p,blooms=b,screens=disease(),regional=region(),today=TODAY,projection=f,completed=c)
        for key in ["now","future","roots","blooms","regional"]:
            cards=report_cards(r[key],key)
            self.assertEqual(cards.count("<article "),len(r[key]))
        self.assertIn("Weather trigger",report_cards(r["future"],"future"))
        attack=r["now"].copy()
        attack.iloc[0,attack.columns.get_loc("Finding")]="<script>alert(1)</script>"
        attack.iloc[0,attack.columns.get_loc("Source")]="javascript:alert(1)"
        cards=report_cards(attack,"now")
        self.assertIn("&lt;script&gt;",cards)
        self.assertNotIn("<script>",cards)
        self.assertNotIn('href="javascript:',cards)
        self.assertIn("DPC Horticulture logo",printable_html(r,"Test","Test",logo_data_uri=logo_uri(ROOT/"dpc_logo.webp")))
    def test_missing_weather_not_zero(self):
        p=pd.DataFrame([{"Date":TODAY,"Forecast high (°F)":None,"Forecast low (°F)":None,
                         "Daily GDD 50":None,"Projected cumulative GDD 50":None,"Status":"Incomplete"}])
        h=forecast_grid(p,TODAY)
        self.assertIn("—",h)
        self.assertIn("Incomplete",h)
        self.assertNotIn("0.0",h)
    def test_mobile_css_and_metric_escaping(self):
        self.assertIn("@media(max-width:530px)",CSS)
        self.assertIn("grid-template-columns:1fr",CSS)
        g=metric_grid([("Test",42,"",True),("<x>","Unavailable","Missing input",False)])
        self.assertIn("42",g)
        self.assertIn("&lt;x&gt;",g)
        self.assertIn("Unavailable",g)
        self.assertIn("Missing input",g)
        self.assertIn("&lt;script&gt;",empty_state("<script>"))

if __name__=="__main__": unittest.main()
