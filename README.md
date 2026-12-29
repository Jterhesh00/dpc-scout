# DPC Scout — Step 9 winter / weekly report / regional update

## Install
Extract this ZIP and upload **all extracted files** to the root of your
existing Step 8 dpc-scout GitHub repository. Replace existing Python and
README files, and add weather_batch.py and test_step9.py.
Keep scouting.xlsx, the existing theme/logo, requirements, weather/GDD and
other existing files. No API keys, subscriptions or database are needed.

## Changes
### Mild-winter outdoor deciduous eligibility
The original cold-season gate remains. A second provisional route considers
short approximate astronomical daylight (<=11.25 h), 36+ completed days
in the recent 45-day history, sustained cool-season mean <=50 F, OR seasonal
mean <=56 F with an observed drop of at least 8 F compared with the preceding
45 days. The recent 14-day mean must be <=58 F with at least 12 represented
days, and target-day temperatures must be available. The mild route is used
Nov–Feb, with a provisional 75 GDD spring release safeguard in Jan–Feb.
Repeated freezing is not required. Weather history may extend 90 days into
the previous year **for stage evidence only**; annual GDD still resets Jan 1.
The estimates do not establish leaf drop, chilling completion or budbreak.
Override based on real stock. Early tree bloom cues inform the reference
window; maple has a separate bloom proxy, and no sycamore leaf-out data
are available. In mild winters broad herbaceous crops remain uncertain
unless specifically confirmed, and a specific bloom window can supersede a
general mild-winter estimate. Evergreen and root-zone weather checks are
not suppressed. Pseudomonas twig/canker disease is not ruled out by the
young-shoot stage gate.

Physiological basis (not validation of the numerical DPC thresholds):
https://extension.illinois.edu/blogs/good-growing/2024-03-01-how-does-warm-winter-weather-affect-plants

### Downy mildew
The existing 50–68 F / 90% RH / six-hour cool humid-night workbook screen
is unchanged as a provisional weather cue. Different ornamental hosts
and downy mildew pathogens have different requirements. A cue now routes
to Verify host stage unless the grower confirms actual susceptible green
foliage. Verify actual leaf wetting, hosts and symptoms. This is not a
validated host-specific infection model, and it is not DOWNCAST.
https://ipm.ucanr.edu/agriculture/floriculture-and-ornamental-nurseries/downy-mildew/

### Weekly disease outlook
One card per disease across the seven-day report, including root and
verification-only diseases. Active today -> Scout now; future-only ->
Next six days. The headline labels today's status or the peak forecast,
while the date-specific cells preserve each day's result. Unknown is not
"No cue." A disease with active and verify-stage days shows both in the
same card; verification-only diseases appear in a collapsed optional
section. Details retain each triggered date, weather result and underlying
stage information. Tables and printed reports include the daily outlook.
The full daily disease matrix and raw weather-only results are unchanged.

### Regional pest guidance
The existing broad workbook timing is retained, with provisional month
windows added to six PNW spring/active-growth pests. Deciduous growth-stage
pests also consider the likely woody stage. Dormant scale inspections,
seasonal silverspotted tiger moth and routine inspections remain possible.
The West-of-Cascades / inland screen automatically uses a broad longitude
band: <=-122.2 west, >=-120.2 inland, or user confirmation in between; Idaho
is inland. **Not a precise geographic boundary**; change the production area
in Regional when necessary. Subregion-uncertain, stage-ineligible, or
out-of-season rows remain available by including reference entries there;
they are not daily recommendations.
Granulate ambrosia beetle uses the workbook's early-season warm-spell cue
(two successive forecast daily highs >=68 F), not a calibrated flight model.
No alternate regional GDD thresholds have been activated.
https://agsci.oregonstate.edu/sites/agscid7/files/horticulture/osu-nursery-greenhouse-and-christmas-trees/pnw2271992.pdf

### Loading / usability
Main report shows progress while requesting air and disease weather.
Previously computed insect and bloom milestones are shown while moisture
data are pending. Independent NWS forecast and ACIS history requests run
concurrently; nearby hourly history and quantitative precipitation run
concurrently in a second phase. Separate bounded in-memory public weather
cache entries are reused by location and period (forecast 1 h, daily
history 3 h, recent disease history/QPF 1 h); failed requests are not
cached, and successful inputs are not discarded if another source fails.
No Streamlit calls on background workers. The final report remains
conditional on available inputs. Timings still depend on the public APIs.
The cream/charcoal/sage/orange branding remains; includes a cream and
charcoal fallback for deployments where the custom theme wasn't applied.

## Testing
83 local automated tests passed on the assembled Step 9 repository
including the existing workbook. New tests cover synthetic Mobile-like
and Portland-like cool seasons without freezing, subtropical/warming cases,
stage overrides, downy mildew verification, regional season/area routing,
one card per disease, concurrent source requests, cache isolation and
failure recovery. These synthetic tests do not validate this week's actual
weather forecast or measured plant development. Streamlit itself is not
installed in the local testing environment, so the deployed interface and
live API timing still require a smoke test after upload.

Suggested smoke tests:
- Mobile AL 36608; Portland OR 97201: inspect the new stage evidence,
  verify-only cases and applicable regional guidance.
- Vineyard CA 95829: check weekly boxwood severity and inspect Weather trigger.
- Miami FL 33186: no blanket winter gate due to day length or January alone.
- Switch among these ZIPs and back; verify visible progress, correct location
  and available data when any source is slow or unavailable.
- Try actual observed susceptible stage overrides; check that the workbook's
  host data and GDD/bloom calculations agree with Step 8.
