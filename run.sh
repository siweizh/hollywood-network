#!/bin/bash
# Run the Hollywood Collaboration Network Streamlit app.
# Usage: bash run.sh

cd "$(dirname "$0")"

echo "Installing dependencies..."
pip install -r requirements.txt -q

echo "Starting app..."
streamlit run app.py
