#!/bin/bash
cd "$(dirname "$0")"
source .venv/bin/activate
python -m streamlit run src/streamlit_app.py
