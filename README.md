# DPC Scout — Step 7 cream-first dashboard

## Install

This is a presentation-only update for the Step 6.1 app. Keep the current
scouting.xlsx, forecast and crop-stage modules, requirements.txt, and all
earlier tests. No new API, paid service, library dependency, or database.

Extract the ZIP. Upload these files into the root of the existing dpc-scout
GitHub repo and commit to the deployed branch.

Replace:
- app.py
- scout_report.py
- README.md

Add:
- dashboard_ui.py
- dpc_logo.webp
- test_dashboard_ui.py

Also add the **.streamlit/config.toml** file, preserving the .streamlit folder
at the repo root. This is required for the native Streamlit cream theme.
Do not put config.toml in the repo root. If a folder drag-and-drop upload
is unavailable, choose Add file > Create new file on GitHub, enter the
filename .streamlit/config.toml and paste the contents from the extracted
configuration file. Commit the changes. If the existing app continues to
show its old theme, reboot it in Streamlit Community Cloud after deployment.

## Design

The supplied DPC Horticulture logo is included unchanged. The original
palette's cream (#DDD6C8) is the main background; lighter cream surfaces,
charcoal (#272727), sage (#6B8F71) and orange (#C96C02) form the interface.
Neither teal nor burgundy is used in the app's authored design.

The daily report defaults to responsive scouting cards. Select Table in
Report layout for the full tabular version. The cards show finding, timing,
status, hosts, scouting action and research source, with weather details
expandable where applicable. All rows are rendered; none are silently
excluded. The outlined/dashed and labeled status cues do not depend on color
alone for their meaning.

The consolidated report retains the location, GDD metrics, host filter,
automatic/manual crop stage, insect timing, disease signals, separate
root-zone checks, visual bloom milestones, regional guidance and data
quality notes. Seven-day weather and GDD cards are in an expandable section;
the full detailed forecasts and charts are now in Weather & GDD. Download
the printable HTML report to print or save as PDF; it uses the same branding
and includes the supplied logo.

No underlying disease, wetness, GDD, phenology, dormancy or regional model
thresholds were changed. The Step 6.1 winter host-stage gate remains intact.

## Verification

Run python -m unittest discover -v in the full repository. All 55 unit and
integration tests passed during development, including the previous model
suite, the cream configuration, exact logo file, safe card rendering,
complete rows and missing-weather display. The real private Streamlit
interface could not be visually rendered in the development environment.
After upload, confirm the correct background, logo, responsive card layout,
theme settings, detailed tabs, printable export, and ZIP 60010 winter
scouting results. Also test on a phone; the responsive CSS uses a one-column
card layout at narrow widths.

The optional separate layout preview is illustrative sample data, not the
live deployed weather/scouting report.
