#!/bin/bash

# Quick Start Script for Hybrid AI Engine (macOS/Linux)
# Run this file to start the development server

echo ""
echo "========================================"
echo "  Hybrid AI Engine - Quick Start"
echo "========================================"
echo ""

# Check if Python is installed
if command -v python3 &> /dev/null; then
    echo "[✓] Python found! Starting server..."
    echo ""
    echo "Server running at: http://localhost:8000"
    echo ""
    echo "Press Ctrl+C to stop the server"
    echo ""
    python3 -m http.server 8000
    exit 0
fi

# If Python not found, try Node.js
if command -v node &> /dev/null; then
    echo "[✓] Node.js found! Starting http-server..."
    echo ""
    echo "Please wait (first run may be slow)..."
    echo ""
    npx http-server
    exit 0
fi

# If neither found, provide instructions
echo "[!] Error: Neither Python nor Node.js found!"
echo ""
echo "Please install one of:"
echo "  - Python: brew install python3 (macOS) or apt install python3 (Linux)"
echo "  - Node.js: https://nodejs.org/"
echo ""
echo "After installation, run this script again."
exit 1
