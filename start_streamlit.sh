#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"
streamlit run src/streamlit_app.py
