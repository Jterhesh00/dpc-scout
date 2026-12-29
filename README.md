# DPC Scout — Step 5B disease scouting screens

## Install
Extract this update, upload all four files to the root of the existing
`dpc-scout` GitHub repository, and commit to `main`.

- Replace: `app.py`, `README.md`.
- Add: `disease_models.py`, `test_disease_models.py`.

Keep your existing `scouting.xlsx`, Step 5A `disease_library.py`,
`moisture_weather.py`, `wetness.py`, and other existing Python files.
No new dependencies, API key, sensors, or paid service are required.

## Verify in Streamlit
Enter ZIP code 60010 (or exact coordinates), load local weather, open
Diseases under Scouting outlook, and select Load disease weather.
You should see the 7-day matrix, disease details, and supporting wetness
tables. This is not a field-validated decision-support or treatment model.

## Interpretation
- Threshold met: the estimated likely wetness/temperature meets a working
  disease-specific threshold. Conditional on susceptible stock and inoculum.
- Possible threshold: reaches the working threshold only by including
  uncertain wetting/drying hours.
- Weather advisory: provisional nursery cue, not a calibrated model score.
- Not triggered: no implemented cue reached in represented hours; does not
  establish absence of infection or pathogen.
- Incomplete: missing relevant weather inputs or invalid required parameters.
- Reference only: a host-specific model, stage, or other input is necessary.
- Excluded: user selected absent host or no susceptible stage.

The date matrix includes today (observed airport hours plus forecast) and
six following local dates. History seeds events across midnight; only a
currently active wet or other qualifying event produces a trigger. Missing
wetness hours break estimated episodes, so prior missing hours can conceal
a longer event. A first alert is not a diagnosis. Inspect the source and
scouting action in the details expander.

### Implemented (13 of 21)
- Apple scab: revised Mills wet-hour response, mean of wet temperature
  extremes, interpolation between table points and up to eight hours of
  interrupted estimated wetness. No automatic host budbreak or spore
  availability assumption. Source: Penn State Extension,
  https://extension.psu.edu/tree-fruit-disease-an-apple-scab-review
- Boxwood blight: USPest v3 Appendix I temperature response and two
  editable cultivar threshold values (56 / 160 DH), reset after six
  dry-cue hours. Missing or frozen hours break the estimate. DPC wetness
  cues replace the published FLLW/FoxLW method; no lesion prediction.
  https://uspest.org/wea/Boxwood_blight_risk_model_summaryV3.pdf
- Rose black spot: seven consecutive wet hours in editable 65–75°F
  working band. This is a simplified weather screen, not a universal
  response model. https://plantclinic.tamu.edu/factsheets/black-spot-of-roses/
- Provisional advisories: Botrytis, powdery mildew, downy mildew,
  aerial Phytophthora, cedar-apple/quince rust, bacterial leaf spot,
  bacterial blight, Pythium root rot, Phytophthora root rot, and
  Rhizoctonia web blight. No grape index, Wallin score, root-zone
  measurement, or confirmed pathogen risk is implied.
- Rust uses a default 24-hour precipitation window when blank. Bacterial
  blight uses a default 48-hour frost lookback when blank. Sustained wind
  is not substituted for gust; warm rain/splash is advisory only.
  Root-zone warnings do not infer substrate temperature or moisture.
  Native forecast precipitation totals are counted once per rolling
  window, partial intervals are possible amounts only; station hourly
  totals are approximate and forecast precipitation may include snow.

### Reference only (8)
Fire blight, Alternaria, anthracnose, Sclerotinia white mold, brown rot,
Septoria, maple tar spot / leaf blotch, and general fungal leaf spots.
All remain visible with their host requirements, sources, and scouting
guidance. The workbook values for these rows are not silently converted
into generic weather scores. Further host/stage-specific implementation
is needed.

## Parameter editing
Edit the Disease Model Plan tab in the existing workbook; preserve model
IDs and headers. The implemented working thresholds listed above use
the relevant editable numeric cells. Unused/research-only fields are not
automatically activated. The published Mills and boxwood temperature
tables have fixed temperature boundaries. Re-run the app after updating
the workbook.

## Automated tests
In the full repository:
`python -m unittest discover -v`

Tests cover dry/cold weather, warm/cross-midnight events, possible vs likely
wetness, missing hours, editable thresholds, host exclusions, humidity-
independent powdery mildew temperature cue, and non-duplicated rainfall.
Existing weather, GDD, scouting, and library tests are also retained.
