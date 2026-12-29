# DPC Scout — Step 8 automatic host-stage update

## Install (on the existing Step 7.2 GitHub repository)
Extract the ZIP locally. Upload all the extracted files to the **root** of
the existing dpc-scout repository, and commit. Replace the existing
app.py, crop_stage.py, disease_models.py, research_advisories.py,
scout_report.py, dashboard_ui.py, forecasts.py and README.md. Add
host_stage.py and test_host_stage.py. Keep scouting.xlsx, the logo, theme,
requirements, weather, GDD and other existing files unchanged.

## What changes
- Automatic stage selection remains the default. 11 stage-dependent
  disease screens use a daily host-stage eligibility pass over independently
  evaluated weather. No daily confirmations are required. Uncertain stages
  with weather cues appear separately in **Verify host stage**, rather than
  inflating the active canopy disease count. Weather-only results and
  their dates/triggers stay visible in Diseases. A weather cue is not an
  infection diagnosis.
- Fire blight (Malus/Pyrus) and brown rot (Prunus) use their own reference
  first/full bloom ranges from the existing workbook and the same local
  annual GDD 50 timeline as insects and bloom indicators. Estimated blossom
  windows use a provisional DPC 25 GDD lead and 14-calendar-day tail after
  the latest full-bloom crossing. Neither is a published infection or
  petal-fall threshold. A preceding observed cool season is required before
  treating reference bloom timing as eligible/likely outside its window;
  36+ observed days in a rolling 45-day period with mean <=45 F, or mean
  <=50 F and 5 freezing minima. A freeze is NOT required. If the seasonal
  anchor or the reference timeline is unreliable, verify the actual
  stage when a weather cue is reached. Cultivar, low chill and regional
  deviations, forced stock, rebloom, and late flowering can invalidate the
  reference estimates.
- Existing winter evidence still gates the four deciduous leaf/shoot
  models and is also used for typical outdoor dormant-season foliar and
  blossom stock in seven added stage-dependent advisory profiles.
  The two general growing-season herbaceous foliage advisories and other
  deciduous foliar screens use recent local warmth and a provisional
  shared heat cue (14-day mean >=50 F and >=34 GDD, with a cool-season
  anchor or mean >=55 F). This is **not** measured budbreak or a validated
  species-level stage model.
- Maple tar spot and sycamore anthracnose require actual expanding leaves.
  A broad early tree bloom window plus a provisional 30-day context
  supports scouting, but flower timing is NOT leaf-out. These weather cues
  remain in Verify host stage unless the grower confirms the tissue.
- Sclerotinia canopy density, flowers, irrigation and substrate moisture
  cannot be estimated reliably from public weather. The cue remains
  conditional until manually confirmed. Broad multi-host/evergreen and
  root-zone screens are not suppressed by deciduous season estimates.
- Historical "last frost date" is not used as a hard cutoff (and no new
  climatology API is required). Observed freeze history contributes only
  to cold-season evidence. A freeze during eligible plant growth produces
  a separate injury cue, not a reset of GDD or crop development.
- Under Host filter and crop stage, optional specific observed stages
  override the automatic or general woody stage estimate. An explicit
  disease exclusion wins. Override/exclusion widgets reset each new local
  date. Green woody tissue alone does not establish open bloom or young
  leaf expansion. Verify actual host presence; no inventory database.
- The agreed GDD explanation appears in the app and printable report:
  Growing degree days are calculated using local weather conditions.
  Scouting predictions are based on established phenology calendars and
  regional pest research. Use local bloom indicators to verify developmental
  timing. Regional model calibration remains a research limitation.

## Sources and validation limits
Ohio State Phenology Calendar is the reference source of the workbook's
first/full bloom milestones:
https://weather.cfaes.osu.edu/gdd/gdd2new.asp?fill=all
Red maple flowers generally precede vegetative budbreak:
https://research.fs.usda.gov/silvics/red-maple
Apple scab is a green-tissue susceptible-stage disease:
https://extension.psu.edu/tree-fruit-disease-an-apple-scab-review
Freeze-related bacterial injury is not synonymous with dormancy:
https://pnwhandbooks.org/node/3714/print
All disease weather thresholds and original research links are unchanged
from Step 7.2. Regional applicability, model assumptions, no local
observations and absent leaf-out/leaf-drop/chilling information remain
important limitations. This is not a validated nationwide phenology model.

## Suggested live testing before public release
1. Winter in Illinois and McMinnville TN: compare estimated dormant stage,
   raw weather alerts and withheld deciduous scouting signals. Boxwood and
   root-zone checks remain separate.
2. Try Gulf Coast and Pacific Northwest locations. Verify that a lack of
   freezing does not create a universal dormant classification.
3. During spring, compare actual Malus/Pyrus and Prunus bloom to the app.
   Check separate early leaf and dense-canopy cues when applicable.
4. Select a specific actual stage override and ensure only the intended
   profile is enabled; explicit exclusions still take precedence.
5. Review the report cards, tables and download/print layout. Verify all
   weather and annual GDD numbers match the preceding version.

75 local automated tests passed using the full previously assembled app and workbook.
The private deployed Streamlit site still needs a live check after upload.
