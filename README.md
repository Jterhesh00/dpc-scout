# DPC Scout — Step 4: location-based scouting forecast

Upload all four extracted files to the existing dpc-scout GitHub repository:
replace app.py and README.md; add forecasts.py and test_forecasts.py.
Keep the existing scouting.xlsx, weather.py, gdd.py, scouting.py, requirements.txt,
and all previous tests unchanged. Refresh the existing Streamlit app, load a ZIP
or coordinates, and view Scouting outlook below the GDD metrics.

## Forecast logic
- Historic completed GDD and seven-day projected GDD use the same Ohio State
  single-sine base-50 calculation (no upper cap; Jan 1 annual reset).
- Insects and blooms are selected when cumulative GDD **first crosses** their
  source-reference threshold, during the prior seven days or today's seven-day
  forecast window. Unknown or nonconsecutive totals do not trigger events; stale
  winter thresholds do not reappear. Forecasts are reference milestones, not
  confirmation of an active infestation, flowering, or a treatment requirement.
- Date coverage gaps are shown. Bloom indicators share the identical timeline.
- Optional host text filter matches literal workbook host-list text, not all
  botanical synonyms; it filters insect milestones and regional advisory rows,
  not bloom indicators.
- Ohio's calendar is unvalidated outside its study region. Outside temperate
  Midwest states, the app clearly labels it an Ohio-derived reference.
- State-level routing selects regional advisory entries with source applicability
  shown. PNW east/west selection is optional; Gulf Coast and Southern Appalachian
  entries require local climate/host confirmation. Broad month buckets are
  conservative implementation estimates from workbook wording, not predictive
  phenology. Routine/host-stage checks and weather cues are shown separately
  without automatic weather alert claims.
- The 27 quantitative regional research records are still disabled because
  they need method and regional validation or biofix; do not compare alternate
  GDD clocks to the Ohio GDD 50 clock.
- Disease forecasts are not implemented yet. No new subscriptions or dependencies.

## Test
A late December northern location like ZIP 60010 should show no recent or
upcoming reference milestones with the cold seven-day projection, plus the
next available threshold (no fabricated date). The manual GDD calendar test
remains available. Try other regions to verify regional guidance and host search.
Run all tests: python -m unittest test_forecasts test_gdd test_weather test_scouting
