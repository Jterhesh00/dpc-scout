# DPC Scout — Step 6 daily scouting report

## Install
Extract this update and upload all four files into the root of the existing
`dpc-scout` GitHub repository. Commit to the deployed branch (normally main).

Replace:
- `app.py`
- `README.md`

Add:
- `scout_report.py`
- `test_scout_report.py`

Keep the current `scouting.xlsx` and all existing modules, including
`disease_models.py`, `disease_library.py`, `wetness.py`, and
`moisture_weather.py`. This update assumes Step 5B is already installed.
No new packages, subscriptions, database or paid AI API are required.

## Use
1. Enter a ZIP or exact coordinates.
2. Choose **Generate scouting report**. The existing GDD, recent
   disease-weather, and forecast services load together. The extra request
   for disease weather can take a little longer on the first run; weather
   caching remains in place.
3. The first scouting tab is **Daily scouting report**.
4. Optional: filter by host (literal workbook text; blooms are intentionally
   unfiltered), adjust exclusions in Diseases and Pacific Northwest
   production area in Regional guidance.
5. Click **Download printable scouting report** for a self-contained
   HTML file. Open it in a browser and print it or use Print > Save as PDF.

The report includes GDD metrics, recent/estimated-today insect reference
crossings, upcoming crossings, disease weather cues with exact dates and
status, bloom indicators from the same GDD calendar, and regional guidance.
All detailed tabs remain available.

## How to interpret
The forecast is seven local calendar days, including today. Recent
insect/bloom milestones include the previous seven days when data are
available; a recently crossed milestone is not proof that the stage is
still active. Disease status today includes past airport observation hours
and the remaining forecast. Future disease rows group only matching
statuses and retain qualifying dates. Regional advice is not date-specific.

The summary uses the existing Step 5B calculations, not a new independent
risk score or generative AI. Threshold met means the working temperature/
wetness threshold was reached by estimated weather; not a confirmed infection.
Weather advisories are provisional. Incomplete and reference-only models
are not treated as cleared. Pests, bloom timing and disease screens still
require local validation, susceptible host presence and scouting; no
spray or pesticide recommendation is generated.

If a source fails, the report warns about affected coverage while other
available data remain useful. A report with no triggered findings is not
proof that insects or disease are absent.

## Tests
From the full repository run `python -m unittest discover -v`.
The report tests check exact milestone dates, today vs future, grouping
without overstating daily disease status, host filtering, unavailable data
and January resets, safe HTML export, and integration with the real workbook.
The prior weather, GDD and disease tests still run unchanged.
