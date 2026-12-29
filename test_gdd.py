import math
import unittest
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
import pandas as pd
from gdd import daily_gdd, historical_gdd, historical_total, project_gdd, expected_hours, today_weather
from weather import parse_history, parse_observations

def mock_hourly(day, tz="America/Chicago", value=70, from_hour=0, until_hour=24):
    h = sorted(expected_hours(day, tz))[from_hour:until_hour]
    return pd.DataFrame({"UTC": h, "Temperature (°F)": [value]*len(h)})

class GDDTest(unittest.TestCase):
    def test_osu_examples(self):
        self.assertEqual(daily_gdd(40,30),0)
        self.assertEqual(daily_gdd(70,60),15)
        self.assertAlmostEqual(daily_gdd(80,40),12.18,places=2)
        self.assertEqual(daily_gdd(100,90),45)  # no corn cap
        self.assertEqual(daily_gdd(50,50),0)
        self.assertEqual(daily_gdd(70,50),10)
        self.assertIsNone(daily_gdd(None,40))
        self.assertIsNone(daily_gdd(30,40))

    def test_history_gap(self):
        a = date(2026,1,1)
        hist = parse_history({"data":[["2026-01-01",70,60,0],["2026-01-03",70,60,0]]}, a, a+timedelta(days=2))
        result = historical_gdd(hist)
        self.assertEqual(result.iloc[0]["Cumulative GDD 50"],15)
        self.assertTrue(math.isnan(result.iloc[1]["Cumulative GDD 50"]))
        self.assertEqual(result.iloc[2]["Daily GDD 50"],15)
        self.assertIsNone(historical_total(result))

    def test_new_year(self):
        today=date(2026,12,30)
        hours=pd.concat([mock_hourly(today+timedelta(days=i),value=70) for i in range(7)])
        result=project_gdd(2000,hours,today,"America/Chicago")
        self.assertEqual(list(result["Projected cumulative GDD 50"]), [2020,2040,20,40,60,80,100])

    def test_missing_today_resets_jan1(self):
        today=date(2026,12,31)
        hours=pd.concat([mock_hourly(today+timedelta(days=i),value=70) for i in range(1,7)])
        result=project_gdd(2000,hours,today,"America/Chicago")
        self.assertTrue(math.isnan(result.iloc[0]["Projected cumulative GDD 50"]))
        self.assertEqual(result.iloc[1]["Projected cumulative GDD 50"],20)

    def test_today_observations(self):
        today=date(2026,6,1)
        expected=sorted(expected_hours(today,"America/Chicago"))
        f=mock_hourly(today,value=80,from_hour=12)
        observations=[{"utc":h+timedelta(minutes=40),"temperature_f":60} for h in expected[:12]]
        w=today_weather(f,observations,today,"America/Chicago","TEST")
        self.assertEqual((w["low"],w["high"],w["hours"]),(60,80,24))
        g=project_gdd(100,f,today,"America/Chicago",observations,"TEST")
        self.assertEqual(g.iloc[0]["Projected cumulative GDD 50"],120)
        broke=today_weather(f,observations[:4],today,"America/Chicago","TEST")
        self.assertIsNone(broke["high"])
        partial=today_weather(f,observations[:10],today,"America/Chicago","TEST")
        self.assertEqual(partial["status"],"Estimated • partial hour coverage")
        self.assertIsNotNone(partial["high"])
        self.assertTrue(math.isnan(g.iloc[1]["Projected cumulative GDD 50"]))

    def test_partial_future(self):
        today=date(2026,6,1)
        f=pd.concat([mock_hourly(today),mock_hourly(today+timedelta(days=1),until_hour=23)])
        result=project_gdd(100,f,today,"America/Chicago")
        self.assertTrue(math.isnan(result.iloc[1]["Daily GDD 50"]))
        self.assertTrue(math.isnan(result.iloc[1]["Projected cumulative GDD 50"]))

    def test_dst_and_observation_parser(self):
        d=date(2026,3,8)
        self.assertEqual(len(expected_hours(d,"America/Chicago")),23)
        self.assertEqual(len(expected_hours(date(2026,11,1),"America/Chicago")),25)
        start=datetime(2026,3,8,6,tzinfo=timezone.utc)
        payload={"features":[{"properties":{"timestamp":start.isoformat(),"temperature":{"value":10,"unitCode":"wmoUnit:degC"}}}]}
        obs=parse_observations(payload,start,start+timedelta(hours=1))
        self.assertEqual(obs[0]["temperature_f"],50)

if __name__=="__main__":
    unittest.main()
