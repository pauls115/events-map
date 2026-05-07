# Special Events Hub

Event management, cost forecasting, and workflow tool for the North Operations team.

## Quick Start

1. **Open the folder** in Cursor (or any terminal)
2. **Double-click** `Start Event Tools.command`  
   - First run: creates a Python virtual environment and installs dependencies (~30 seconds)
   - Subsequent runs: starts immediately
3. **Browser opens** to `http://localhost:8766/forecaster.html`
4. **Log in** with your `@wolt.com` email — Snowflake SSO will open in a new tab

That's it. The tool is now running.

## Requirements

- macOS
- Python 3.9+ (pre-installed on Mac)
- Snowflake access (SSO via your Wolt account)
- Google account logged in (same browser) for Sheets integration

## What This Does

### Calendar View
- Live events from Google Sheets (auto-syncs)
- Filter by country, severity, type, month
- Add/edit/delete events (writes back to the shared spreadsheet)

### Workflow View
- Click any event to open its workflow
- **Ops Lane** (Pauls): Severity Assessment → Cost Forecast → Activation Decision
- **Commercial Lane** (Shafei): Comms Planning → City States → Support Prep
- Both lanes merge into a Pre-Event Plan and Post-Mortem

### Forecaster View
- Predict activation costs for upcoming events
- Uses historical Snowflake data + seasonal trajectory modeling
- Outputs: KPI projections, hourly demand heatmap, boost timeframes, cost estimate

## Files

| File | Purpose |
|------|---------|
| `forecaster.html` | The entire frontend (single-page app) |
| `app.py` | Python server — Snowflake proxy + static file server |
| `volume_data.csv` | Hourly volume profiles for cost calculation |
| `Start Event Tools.command` | Double-click to launch |
| `SHEETS_INTEGRATION.md` | Technical docs on the Google Sheets connection |

## Troubleshooting

| Issue | Fix |
|-------|-----|
| "Server not running" error in browser | Double-click `Start Event Tools.command` |
| Port already in use | The start script auto-kills previous instances |
| "CSV (read-only)" badge in Calendar | Your Google/Okta session expired — log in to any Google service and reload |
| Snowflake connection fails | Make sure you're on VPN / corporate network |

## For Shafei

The Commercial & Support lane in the Workflow view has placeholder steps ready for you to configure. Coordinate with Pauls on what fields and logic each step needs — the framework is in place, just needs your content.
