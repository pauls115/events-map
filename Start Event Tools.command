#!/bin/bash
# Double-click this file to start the Event Cost Forecaster

cd "$(dirname "$0")"

# Kill any previous instance
lsof -ti:8766 | xargs kill -9 2>/dev/null

# First-time setup
if [ ! -d "venv" ]; then
    echo "========================================="
    echo "  First-time setup (takes ~30 seconds)"
    echo "========================================="
    echo ""
    python3 -m venv venv
    venv/bin/pip install --upgrade pip -q
    venv/bin/pip install "snowflake-connector-python[secure-local-storage]" -q
    echo ""
    echo "Setup complete!"
    echo ""
fi

echo "========================================="
echo "  Event Cost Forecaster"
echo "========================================="
echo ""
echo "Opening in your browser..."
echo "Press Ctrl+C or close this window to stop."
echo ""

venv/bin/python app.py
