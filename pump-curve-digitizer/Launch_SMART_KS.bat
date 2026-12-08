@echo off
cd /d "%~dp0"
echo Starting SMART-KS dashboard...
python -m streamlit run app.py --server.address 127.0.0.1
if errorlevel 1 (
  echo If Streamlit is missing, run: python -m pip install -r requirements-ui.txt
  pause
)
