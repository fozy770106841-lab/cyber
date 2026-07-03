"""
mobile_ui/main_mobile.py
=========================
Entry point for Flet — run this file directly.
Usage: flet run mobile_ui/main_mobile.py
"""
import sys
import os

# Make sure imports from core/ and mobile_ui/ work
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mobile_ui.app import run_mobile_app

if __name__ == "__main__":
    run_mobile_app()
