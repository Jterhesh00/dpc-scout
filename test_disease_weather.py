from datetime import datetime, timedelta, timezone, date
import unittest
from unittest.mock import patch
from pathlib import Path
import pandas as pd
from moisture_weather import (grid_endpoint,parse_qpf,qpf_at,parse_iem,station_candidates,iem_history)
from wetness import (solar_times,windows,make_timeline,summarize_days,wet_episodes,LIKELY,POSSIBLE,UNKNOWN,FROZEN,NO_CUE)
from disease_library import validate_library,EXPECTED_IDS
from scouting import load_calendar
from weather import WeatherError

POINT={"lat":42.1466,"lon":-88.1648,"timezone":"America/Chicago",
       "hourly_url":"https://api.weather.gov/gridpoints/LOT/63,77/forecast/hourly",
       "stations_url":"https://api.weather.gov/gridpoints/LOT/63,77/stations"}
UTC=timezone.utc

def fc(h,t=68,dew=67,rh=95,wind="3 mph",pop=10,c="Cloudy"):
    return {"UTC":h,"Temperature (°F)":t,"Dew point (°F)":dew,
            "Relative humidity (%)":rh,"Wind":wind,"Chance of precipitation (%)":pop,"Conditions":c}

class MoistureWeatherTests(unittest.TestCase):
    def test_qpf_native_intervals_and_units(self):
        payload={"properties":{"quantitativePrecipitation":{"uom":"wmoUnit:mm","values":[
            {"validTime":"2027-06-21T12:00:00+00:00/PT6H","value":25.4},
            {"validTime":"2027-06-21T18:00:00+00:00/PT1H","value":None},
            {"validTime":"2027-06-21T19:00:00+00:00/PT1H","value":0}]}}}
        intervals=parse_qpf(payload)
        self.assertEqual(grid_endpoint(POINT),"https://api.weather.gov/gridpoints/LOT/63,77")
        self.assertEqual(len(intervals),3)
        self.assertAlmostEqual(intervals[0]["inches"],1)
        amount,duration=qpf_at(intervals,datetime(2027,6,21,13,tzinfo=UTC))
        self.assertAlmostEqual(amount,1)
        self.assertEqual(duration,6)
        self.assertEqual(qpf_at(intervals,datetime(2027,6,21,18,tzinfo=UTC)),(None,1))
        self.assertEqual(qpf_at(intervals,datetime(2027,6,21,19,tzinfo=UTC)),(0,1))
        self.assertEqual(qpf_at(intervals,datetime(2027,6,21,11,tzinfo=UTC)),(None,None))
        with self.assertRaises(WeatherError):
            grid_endpoint(dict(POINT,hourly_url="https://example.com/gridpoints/LOT/63,77/forecast/hourly"))

    def test_station_distance_and_coverage_selection(self):
        data={"features":[{"properties":{"stationIdentifier":"KPWK"},"geometry":{"coordinates":[-87.90,42.11]}},
                           {"properties":{"stationIdentifier":"KORD"},"geometry":{"coordinates":[-87.90,41.98]}},
                           {"properties":{"stationIdentifier":"KSEA"},"geometry":{"coordinates":[-122.30,47.45]}}]}
        stations=station_candidates(data,POINT)
        self.assertEqual([s["id"] for s in stations],["KPWK","KORD"])
        start=datetime(2027,6,21,0,tzinfo=UTC); end=start+timedelta(hours=3)
        csv=("station,valid,lon,lat,tmpf,dwpf,relh,sknt,gust,p01i,wxcodes\n"
             "PWK,2027-06-21 00:53,-87.90,42.11,65,64,96,4,M,0,M\n"
             "ORD,2027-06-21 00:51,-87.90,41.98,67,66,96,5,M,T,RA\n"
             "ORD,2027-06-21 01:51,-87.90,41.98,68,65,90,6,10,M,M\n"
             "ORD,2027-06-21 01:57,-87.90,41.98,69,65,89,6,10,M,M\n"
             "ORD,2027-06-21 02:51,-122.3,47.45,72,65,89,6,10,0,M\n")
        h,st=parse_iem(csv,stations,start,end)
        self.assertEqual(st["id"],"KORD")
        self.assertEqual(len(h),2)
        self.assertEqual(h.iloc[0]["Station rain (in)"],0.0001)
        self.assertTrue(pd.isna(h.iloc[1]["Station rain (in)"]))
        self.assertEqual(h.iloc[1]["Temperature (°F)"],69)
        self.assertAlmostEqual(h.iloc[1]["Wind (mph)"],6*1.15077945)
        with patch("moisture_weather._fetch",return_value=csv.encode()) as f:
            out,chosen=iem_history(POINT,start,end,stations)
            self.assertEqual(chosen["id"],"KORD")
            url=f.call_args[0][0]
            self.assertIn("station=PWK",url)
            self.assertIn("station=ORD",url)
            self.assertIn("report_type=3",url)
            self.assertIn("latlon=yes",url)

class WetnessTests(unittest.TestCase):
    def test_daytime_rain_and_cross_midnight(self):
        now=datetime(2027,6,21,5,tzinfo=UTC)
        # 6 pm local through 7 am next day, spanning midnight and sunrise.
        start=datetime(2027,6,21,23,tzinfo=UTC)
        forecast=pd.DataFrame([fc(start+timedelta(hours=i),pop=80,c="Rain") for i in range(14)])
        result=make_timeline(forecast,None,[],POINT,now,history_days=0,forecast_days=2)
        ep=wet_episodes(result)
        self.assertEqual(len(ep),1)
        self.assertEqual(ep.iloc[0]["Likely wet hours"],14)
        self.assertGreater(ep.iloc[0]["Daytime hours"],0)
        self.assertGreater(len(result[result["Wetness cue"]==UNKNOWN]),0)
        self.assertEqual(sum(result["Wetness cue"]==LIKELY),14)

    def test_dew_vs_humid_wind_and_missing(self):
        now=datetime(2027,6,22,5,tzinfo=UTC)
        hs=[now+timedelta(hours=i) for i in range(7)]
        forecast=pd.DataFrame([fc(hs[0],wind="10 mph"),fc(hs[1]),fc(hs[2]),fc(hs[3],t=71,dew=65,rh=82),
                               fc(hs[4],t=70,dew=63,rh=74),fc(hs[6],t=29,dew=28,rh=96)])
        result=make_timeline(forecast,None,[],POINT,now,0,1)
        by=result.set_index("UTC")
        self.assertEqual(by.loc[hs[0],"Wetness cue"],POSSIBLE)
        self.assertEqual(by.loc[hs[1],"Wetness cue"],LIKELY)
        self.assertEqual(by.loc[hs[2],"Likely wet run (h)"],2)
        self.assertEqual(by.loc[hs[3],"Wetness cue"],POSSIBLE)
        self.assertEqual(by.loc[hs[4],"Wetness cue"],NO_CUE)
        self.assertEqual(by.loc[hs[5],"Wetness cue"],UNKNOWN)
        self.assertEqual(by.loc[hs[6],"Wetness cue"],FROZEN)
        self.assertEqual(len(wet_episodes(result)),1)

    def test_multihour_qpf_not_hourly_rain(self):
        now=datetime(2027,6,21,5,tzinfo=UTC)
        start=now+timedelta(hours=9)
        data=pd.DataFrame([fc(start+timedelta(hours=i),t=75,dew=60,rh=60,pop=10,c="Cloudy") for i in range(6)])
        intervals=[{"start":start,"end":start+timedelta(hours=6),"inches":1}]
        tl=make_timeline(data,None,intervals,POINT,now,0,1)
        present=tl[tl["Data present"]]
        self.assertEqual(present["Wetness cue"].tolist(),[POSSIBLE]*6)
        self.assertEqual(present["QPF interval (h)"].tolist(),[6]*6)
        self.assertEqual(present["QPF interval (in)"].tolist(),[1]*6)
        # No sixfold accumulation or likely rain inferred from the total.
        self.assertEqual(len(wet_episodes(tl)),0)

    def test_historical_slots_and_forecast_boundary(self):
        now=datetime(2027,6,21,15,20,tzinfo=UTC)
        h=datetime(2027,6,21,14,tzinfo=UTC)
        obs=pd.DataFrame([{"UTC":h,"Temperature (°F)":68,"Dew point (°F)":65,"Relative humidity (%)":90,
                           "Wind (mph)":7,"Station rain (in)":0.1,"Weather code":"RA"}])
        data=pd.DataFrame([fc(h,pop=0,c="Sunny"),fc(h+timedelta(hours=1),pop=80,c="Rain")])
        tl=make_timeline(data,obs,[],POINT,now,0,1)
        by=tl.set_index("UTC")
        self.assertEqual(by.loc[h,"Source"],"Observed station")
        self.assertEqual(by.loc[h+timedelta(hours=1),"Source"],"NWS forecast")
        self.assertEqual(by.loc[h+timedelta(hours=1),"Likely wet run (h)"],2)
        day=summarize_days(tl,now.astimezone(__import__('zoneinfo').ZoneInfo(POINT["timezone"])).date())
        self.assertEqual(day.iloc[0]["Station rain (in; reported hours)"],0.1)
        self.assertGreater(day.iloc[0]["Unknown hours"],0)

    def test_dst_hours(self):
        now=datetime(2027,11,7,5,tzinfo=UTC)
        start,cut,end=windows(POINT,now,0,1)
        self.assertEqual((end-start).total_seconds()/3600,25)
        tl=make_timeline(None,None,[],POINT,now,0,1)
        self.assertEqual(len(tl),25)
        self.assertEqual(tl["UTC"].nunique(),25)
        self.assertEqual(sum(tl["Wetness cue"]==UNKNOWN),25)

class LibraryTests(unittest.TestCase):
    def test_workbook_parameter_checks_and_invalid_edit(self):
        p=Path(__file__).with_name("scouting.xlsx")
        data=load_calendar(p)["Disease Model Plan"]
        clean,issues=validate_library(data)
        self.assertEqual(issues,[])
        self.assertEqual(len(EXPECTED_IDS),21)
        copy=data.copy()
        idx=copy.index[copy["Model ID"]=="ROSE_BLACK_SPOT"][0]
        copy.loc[idx,"RH min (%)"]=105
        copy.loc[idx,"Air temp min (°F)"]=95
        _,issues=validate_library(copy)
        self.assertTrue(any("RH min" in i for i in issues))
        self.assertTrue(any("exceeds" in i for i in issues))

if __name__=="__main__":
    unittest.main()
