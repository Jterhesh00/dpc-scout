# DPC Scout — Step 7.2 disease advisory and coverage update

Extract the ZIP and upload every file to the root of the existing GitHub
repository. Replace app.py, crop_stage.py, disease_models.py,
scout_report.py, dashboard_ui.py, test_crop_stage.py,
test_disease_models.py, test_scout_report.py and README.md.
Add research_advisories.py and test_research_advisories.py.
Leave scouting.xlsx, the theme, the logo, requirements and all weather/GDD
modules unchanged. crop_stage.py is included to prevent an earlier import
mismatch; it is the same winter-stage implementation as Step 7.1.

Boxwood blight continues to use the Oregon State model V3 temperature
curve (minimum 44 F, six dry hours reset), distinguishing the default
56 DH highly susceptible cultivar watch and 160 DH susceptible cultivar
threshold. Possible wetting remains explicitly uncertain.

Research advisories are provided for fire blight (apple/pear blossoms),
brown rot (Prunus blossoms), early sycamore anthracnose, maple tar spot,
ornamental Alternaria and Septoria leaf spots, and Sclerotinia canopy
checks. Open Host filter and crop stage and confirm the crops/stages
actually present. Unconfirmed stages are not forecasted or cleared.
The confirmation is specific to a location and applies to the shown
reporting window; recheck daily. General fungal leaf spots remain
reference-only to avoid a non-specific duplicated infection score.
The additional research and provisional DPC operational screening filters
are in research_advisories.py; runtime metadata overlays the original
workbook without editing the user's existing spreadsheet.
These seven are scouting advisories only, not validated infection or
spray models. No on-site leaf wetness, irrigation, canopy, substrate,
pathogen, or cultivar measurements are available.

Normal January 1 reset, the count of dormancy-gated screens versus actual
withheld signals, and model readiness are shown as model/seasonal notes.
Data gaps stay in a separate data-coverage issues section; no caveats are
hidden. The annual insect/bloom GDD calendar still resets January 1.

Verification: assemble on the complete Step 7.1 repository, then run
python -m unittest discover -v. 66 local tests passed, including new
research advisory cues, stage confirmations, missing weather, dry/frozen
conditions, boxwood confidence bands, printed report labels and model notes.
The deployed private Streamlit app still needs live review after upload.
