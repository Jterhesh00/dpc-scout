# DPC Scout — Stage 1

A reference-calendar test using the updated scouting workbook. No external API,
paid service, database, or login is required by the application itself.

## GitHub / Streamlit

1. Create a repository named `dpc-scout`. Keep it **private** during testing.
2. Upload the extracted files to the repository root (not the ZIP file).
3. In Streamlit Community Cloud choose **Create app**, select the repository
   and branch (typically `main`), then choose `app.py` as the main file.
4. Deploy. If the repository is private, make sure Streamlit has access.
5. Test with current GDD 300, additional GDD 100, and lookback 50.

The workbook is an unchanged copy of the uploaded report, renamed
`scouting.xlsx`. The main calendar and regional tables are intentionally separate.
This prototype is not a live forecast; the manual GDD numbers are test values.

## Optional local test

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

To run the data and window tests:

```bash
python -m unittest test_scouting.py
```

## Next stage

Location handling, weather history since January 1, seven-day NWS forecast,
and validation of the base-50 modified-sine method. Only after these are verified
will we generate daily scouting forecasts. Regional and disease models require
separate validation.
