# DPC Scout — Step 5A: disease weather and parameter library

This update supersedes the earlier Step 5 disease ZIP. It intentionally tests
the shared disease weather foundation before disease-specific ratings are
activated.

## Upload to GitHub

Extract the ZIP into a folder. Upload all seven files to the root of the
existing dpc-scout repository, commit, and refresh Streamlit.

- Replace app.py, README.md and test_scouting.py.
- Add moisture_weather.py, wetness.py, disease_library.py and
  test_disease_weather.py.
- Leave the updated scouting.xlsx in place (the 21-record disease library).
- Leave weather.py, gdd.py, forecasts.py, scouting.py, requirements.txt and
  their tests unchanged. No new packages, database, sensors, paid APIs or
  API keys. Earlier disease.py/test_disease.py are not needed.

## Live verification

1. Load ZIP 60010 (or coordinates) in the existing Scouting forecast tab.
2. Under Scouting outlook open **Disease weather**.
3. Confirm the message that 21 disease library records loaded successfully.
   This verifies the headers/IDs/numeric parameter ranges, not biological validity.
4. Click **Load disease weather (14-day history + forecast)**.
5. Check the nearby airport station ID, distance and represented hours.
   The 14 preceding calendar days plus the elapsed hours today should be
   near-complete where the airport archive has routine observations.
   Missing station or forecast hours are explicitly labeled; do not expect
   zero gaps at every location.
6. Expand **NWS precipitation forecast amounts** and verify native time
   intervals and totals, including zero and missing amounts.
7. Check the seven-day moisture outlook, wet periods, recent rainfall and
   hourly detail. In cold weather, no liquid wetness cues is normal.
8. Try a second location, then the insect and bloom tabs; these must continue
   behaving as before.

If an API request fails, the weather screen will keep available inputs
and label missing history or precipitation, rather than failing the rest of
the scouting app. Caches refresh at most hourly for disease weather.

## Data and assumptions

- Historical airport weather: one of up to three verified nearby IEM
  ASOS/METAR stations discovered via NWS. Within 50 miles; favor nearby
  station with adequate coverage when possible. Routine samples are aligned
  to UTC hour buckets and are approximate time-slot observations. Station
  reported one-hour precipitation is not exact nursery rain, may include
  frozen precipitation, and missing amounts remain unavailable. No mixing
  data from different airports. Live station archive performance/coverage
  must still be checked.
- Forecast: NWS hourly temperature, dew point, RH, wind, rain wording and
  precipitation probability. Separate raw NWS quantitative precipitation
  forecast (QPF) intervals in inches. Multi-hour totals never split into
  made-up hourly rainfall. Hourly QPF can corroborate likely rain timing;
  multi-hour amounts only indicate possible precipitation.
- Dew window: two hours before sunset through sunrise; approximate NOAA
  solar times. Dew cue uses separation <=3.6°F, RH >=90% and wind <=6 mph,
  with at least two consecutive cue hours. These are preliminary operational
  rules. Published dew-point depression onset/dry-off ideas motivate the
  cutoff, but the full fuzzy-logic leaf-wetness model is not implemented.
- Daytime likely rain continues counting; no calendar or sunrise wet-period
  reset. After likely wetting, limited possible carry-over up to two hours
  if spread <=6.84°F, RH >=80%, wind <=8 mph. Possible carry-over is NOT
  counted as likely wet; missing or frozen hours break the likely run.
- Every slot is labeled likely, possible, unknown, frozen, or no strong cue.
  These are estimated weather cues, not measured leaf wetness. No disease
  score, pesticide decision, or guarantee of dry leaves. Canopy shade,
  overhead irrigation, wind shielding and root-zone moisture are unobserved.
- Workbook library: all 21 current disease references, including the 20
  requested disease groups and prior general fungal leaf-spot reference.
  Numeric parameters are checked and remain editable in the workbook.
  Disease-specific scores are intentionally not active until the shared
  weather inputs are confirmed. The library does not yet drive wetness
  estimator defaults or disease scores.
- The existing Ohio-based GDD calendar and regional advisory program are
  unchanged; alternate regional GDD models remain under validation.

Sources:
- NWS public API: https://www.weather.gov/documentation/services-web-api
- IEM archive documentation: https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?help
- Dew-point depression approaches: https://www.scielo.br/scielo.php?pid=S0103-90162008000700004&script=sci_arttext
- Leaf wetness estimation research: https://pubmed.ncbi.nlm.nih.gov/30823317/
- NOAA sunrise/sunset equations: https://gml.noaa.gov/grad/solcalc/solareqns.PDF

## Local verification

Run from your GitHub repo root:
`python -m unittest test_disease_weather test_scouting test_weather test_gdd test_forecasts`

Tests cover native QPF intervals, verified station selection and CSV parsing,
missing/trace rain, forecast/observation boundary, midnight and DST,
daytime rain, persistent dew, possible drying, missing data, editable
workbook validation and earlier GDD/forecast behavior. All 31 local tests
passed with the updated workbook. Live APIs and Streamlit cloud deployment
must be checked after upload; no live verification was performed in the
local build environment.
