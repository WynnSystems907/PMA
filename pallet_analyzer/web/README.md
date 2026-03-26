# PMA Web (Streamlit MVP)

## Install
From Scout repo root:
```bash
cd pallet_analyzer
python -m pip install -e ".[web]"
```

## Ensure Scout imports work (monorepo PYTHONPATH)
Linux/macOS:
```bash
export PYTHONPATH="$(pwd)/.."
```

Windows PowerShell:
```powershell
$env:PYTHONPATH = (Resolve-Path ..).Path
```

## Run
```bash
streamlit run web/app_streamlit.py
```