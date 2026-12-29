# DPC Scout — Step 3: automatic GDD 50

Extract the update ZIP and upload all six files into the **existing** dpc-scout
GitHub repository root. Replace app.py, weather.py, README.md, test_weather.py;
add gdd.py and test_gdd.py. Keep scouting.xlsx, scouting.py, requirements.txt,
test_scouting.py and all other existing files.

After GitHub commits, refresh the existing Streamlit app. Enter a ZIP code or
coordinates; the first panel now shows completed annual GDD, today's estimated
annual GDD, projected daily/annual GDD for today + next six calendar days.

Calculation: Ohio State phenology calendar, base 50°F, single sine, no upper
cutoff, Jan 1 annual restart. https://weather.cfaes.osu.edu/gdd/glossary.asp
The displayed historical total is through yesterday. ACIS Grid 1 daily highs/lows
are interpolated (~5 km). The app does not replace missing history with zero.
Today's daily extrema combine NWS hourly forecast with available nearby station
temperature observations. One station is used (best missing-hour coverage among
up to three nearest). Today's estimate requires at least 90% local-hour coverage;
partial estimates are clearly flagged. Future days require all forecast hours.
If a day is unknown, cumulative GDD remains unknown until a new calendar year.
January 1 starts a new total before adding that day's GDD, including when the
seven-day projection crosses New Year's Day. Dates follow the local time zone.
NWS future temperatures and station measurements are approximations, not nursery
sensor data. No new dependencies or subscriptions.

ZIP lookup: Census TIGERweb with backup Zippopotam.us / GeoNames (approximate
postal coordinates, ODbL / DBCL). Historical data: ACIS Grid 1. NWS hourly and
station observations. Sources linked in app. Caches preserve API demand limits.

Run tests locally in the repo root: python -m unittest test_gdd test_weather test_scouting
The existing manual insect/bloom test and regional reference are unchanged in
logic. Automated location-based insect scouting and disease logic are future
stages; the formulas and data handling have been tested on fixtures. Live
weather history and hourly forecast were verified in Step 2.1; the new station
observation feature still needs live deployment verification.
