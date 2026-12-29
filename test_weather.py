from datetime import date, datetime, timedelta, timezone
from io import BytesIO
import unittest
from unittest.mock import patch
import zipfile
from weather import (WeatherError, lookup_zip, parse_gazetteer, zip_point, validate_point, parse_hourly,
                     summarize_forecast, parse_history, acis_history, nws_point)

class WeatherTests(unittest.TestCase):
    def test_tiger_single_zip(self):
        payload = {"features": [{"attributes": {"GEOID": "01234", "INTPTLAT": "+42.5000", "INTPTLON": "-73.5000"}}]}
        with patch("weather._json", return_value=payload) as mock:
            self.assertEqual(lookup_zip("01234"), (42.5, -73.5, "Census TIGERweb"))
            from urllib.parse import urlparse, parse_qs
            query = parse_qs(urlparse(mock.call_args.args[0]).query)
            self.assertEqual(query["where"], ["GEOID='01234'"])
            self.assertEqual(query["returnGeometry"], ["false"])

    def test_zip_fallback(self):
        payload = {"post code": "60010", "country abbreviation": "US",
                   "places": [{"latitude": "42.1", "longitude": "-88.1"}]}
        with patch("weather._json", side_effect=[WeatherError("Census unavailable"), payload]):
            self.assertEqual(lookup_zip("60010"), (42.1, -88.1, "Zippopotam.us / GeoNames"))
        with patch("weather._json", side_effect=[{"features": []}, WeatherError("ZIP unavailable")]):
            with self.assertRaises(WeatherError):
                lookup_zip("60010")
        with self.assertRaises(WeatherError):
            lookup_zip("ABC")
    def test_zip_leading_zero(self):
        content = "GEOID\tINTPTLAT\tINTPTLONG\n01234\t42.5000\t-73.5000\n"
        raw = BytesIO()
        with zipfile.ZipFile(raw, "w") as z:
            z.writestr("2025_Gaz_zcta_national.txt", content)
        table = parse_gazetteer(raw.getvalue())
        self.assertEqual(zip_point(table, "01234"), (42.5, -73.5))
        with self.assertRaises(WeatherError):
            zip_point(table, "12345")

    def test_history_preserves_gaps(self):
        d = date(2026, 1, 1)
        data = {"data": [["2026-01-01", "56", "32", "T"],
                         ["2026-01-03", "M", "30", "0.2"],
                         ["2026-01-04", "20", "50", "0.0"]]}
        frame = parse_history(data, d, d + timedelta(days=3))
        self.assertEqual(len(frame), 4)
        self.assertEqual(list(frame["Temperature coverage"]),
                         ["Available", "Missing / incomplete", "Missing / incomplete", "Missing / incomplete"])
        self.assertTrue(frame["Trace precipitation"].iloc[0])
        self.assertEqual(frame["Precipitation (in)"].iloc[0], 0.0)

    def test_forecast_dst_and_units(self):
        # Spring DST day: 23 hours in America/Chicago, from 06Z through 04Z.
        first = datetime(2026, 3, 8, 6, tzinfo=timezone.utc)
        periods = [{"startTime": (first + timedelta(hours=i)).isoformat(), "temperature": 10,
                    "temperatureUnit": "C", "dewpoint": {"unitCode": "wmoUnit:degC", "value": 5},
                    "relativeHumidity": {"value": 87}, "probabilityOfPrecipitation": {"value": None}}
                   for i in range(23)]
        table = parse_hourly({"properties": {"periods": periods}}, "America/Chicago")
        self.assertEqual(len(table), 23)
        self.assertEqual(table.iloc[0]["Temperature (°F)"], 50)
        self.assertEqual(table.iloc[0]["Dew point (°F)"], 41)
        full = summarize_forecast(table, "America/Chicago")
        self.assertEqual(full.iloc[0]["Coverage"], "Full day")
        self.assertEqual(full.iloc[0]["Expected hours"], 23)
        part = summarize_forecast(table.iloc[1:], "America/Chicago")
        self.assertEqual(part.iloc[0]["Coverage"], "Partial day / incomplete")
        self.assertIsNone(table.iloc[0]["Chance of precipitation (%)"])

    def test_nws_metadata(self):
        payload = {"properties": {"forecastHourly": "https://api.weather.gov/gridpoints/MKX/1,2/forecast/hourly",
                                  "timeZone": "America/Chicago", "gridId": "MKX",
                                  "relativeLocation": {"properties": {"city": "Salem", "state": "WI"}}}}
        with patch("weather._json", return_value=payload):
            self.assertEqual(nws_point(42.55, -88.1)["state"], "WI")
        with self.assertRaises(WeatherError):
            validate_point(61, -150)

    def test_acis_payload(self):
        from urllib.parse import parse_qs
        import json
        with patch("weather._json", return_value={"data": [["2026-01-01", 60, 40, 0]]}) as mock:
            frame = acis_history(42.55, -88.1, date(2026,1,1), date(2026,1,1))
            self.assertEqual(frame.iloc[0]["High (°F)"], 60)
            data = json.loads(parse_qs(mock.call_args.kwargs["data"].decode())["params"][0])
            self.assertEqual(data["grid"], "1")
            self.assertEqual(data["loc"], "-88.1000,42.5500")
            self.assertEqual(data["sdate"], "2026-01-01")

if __name__ == "__main__":
    unittest.main()
