"""
Entry point of the PUBLIC DEMO on Streamlit Community Cloud.

Runs the same app as app/streamlit_app.py, in local demo mode: no Snowflake,
data built from the SecuriHome dataset (donnees/). This folder has its own
requirements.txt because app/environment.yml is meant for Snowflake only.
"""
import runpy
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

runpy.run_path(str(APP_DIR / "streamlit_app.py"), run_name="__main__")
