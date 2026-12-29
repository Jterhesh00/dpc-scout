# DPC Scout — Step 2.1: ZIP and form-state fix

Update the **existing** dpc-scout repository. Upload all four files from this update, replacing app.py, README.md, weather.py and test_weather.py.
Leave scouting.xlsx, scouting.py, requirements.txt and test_scouting.py unchanged.
Streamlit will normally redeploy automatically from the main branch.
No extra dependencies, API keys, or paid weather subscriptions are required.

## Test
1. In the deployed application, choose Live weather.
2. Enter a ZIP code for a nursery, or switch to coordinates.
3. Select Load local weather.
4. Confirm both the NWS hourly forecast and ACIS history appear, and inspect the
   missing-days count and daily coverage.
5. Verify the GDD calendar test still works at 300 current + 100 additional,
   lookback 50 (10 insect/mite milestones and 34 bloom milestones).

## Sources and limitations
- ZIP-area points: U.S. Census TIGERweb single-ZCTA internal-point lookup,
  with Zippopotam.us / GeoNames as a backup. ZIP points are approximate, not
  individual property coordinates. Exact coordinates are always available.
  Zippopotam.us data: Open Database License / Database Contents License; see https://api.zippopotam.us/.
- Forecast: NWS /points and forecastHourly, free public API, hourly values in
  location-local time, up to seven days of available forecast periods.
- History: ACIS Grid 1, daily interpolated max/min temperature and precipitation
  since January 1 through yesterday, contiguous U.S. historical product.
  Missing dates are visible. Recent records may be delayed.
- Cache individual ZIP lookups for 7 days, point metadata for 24 hours, forecast for one hour,
  and history for three hours to reduce API demand.
- Today and the last forecast date may have incomplete hourly coverage. A
  partial day's extrema must not be used as full-day temperatures.
- This release does not yet integrate weather into GDD, disease, or insect
  forecasts. The manual reference calendar and regional research stay separate.
- No live API calls could be tested in the development environment; fixtures
  verify parsing, time zones/DST, missing-day handling, and payload format.
