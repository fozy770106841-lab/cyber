#!/usr/bin/env bash
# build_unix.sh — builds CipherMaster Pro into a standalone executable
# (macOS .app-style folder or Linux binary). Run from the project root.
set -e

echo "Installing PyInstaller if needed..."
pip install pyinstaller

echo "Cleaning previous build artifacts..."
rm -rf build dist

echo "Building CipherMaster Pro..."
pyinstaller build.spec

echo ""
echo "Done! Find your app in: dist/CipherMasterPro/CipherMasterPro"
