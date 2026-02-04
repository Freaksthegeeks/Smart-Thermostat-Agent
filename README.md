# Smart Thermostat Agent

A small Streamlit-based smart thermostat demo that learns simple temperature-setting rules from observations and applies user-defined rules saved in `knowledge.json`.

## Files
- `thermostat_app.py` — main Streamlit application and agent logic
- `knowledge.json` — optional persisted knowledge/rules (created/updated by the app)
- `smart Thermostat Agent.txt` — notes

## Requirements
- Python 3.8+
- See `requirements.txt` for Python packages.

## Install
Create a virtual environment and install dependencies:

```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run
Start the Streamlit app:

```bash
streamlit run thermostat_app.py
```

## Quick usage
- Use the UI to add observations (hour, occupancy, outside temp).
- The agent applies rules from `knowledge.json`, learned rules, or defaults.
- Use the sidebar to generate a random day or reset state.

## Notes
- The app persists learned simple mappings into `knowledge.json` in the repository folder.
