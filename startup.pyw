"""
Claude Hotline - Master Startup Script
Launches all required daemons for the full experience.

Run this at Windows startup for persistent Claude presence.
"""

import subprocess
import sys
from pathlib import Path

HOTLINE_DIR = Path(__file__).parent

# All daemons that need to run
DAEMONS = [
    {
        "name": "Hotline UI",
        "script": "hotline.pyw",
        "python": "pythonw",  # No console window
        "description": "Main chat interface, tray icon, Numpad * toggle"
    },
    {
        "name": "Scheduler",
        "script": "scheduler.py",
        "python": "pythonw",  # Run silently in background
        "description": "Wake-up call daemon, checks every 30s"
    },
]

def launch_daemons():
    """Launch all daemons."""
    for daemon in DAEMONS:
        script_path = HOTLINE_DIR / daemon["script"]
        if script_path.exists():
            try:
                subprocess.Popen(
                    [daemon["python"], str(script_path)],
                    cwd=str(HOTLINE_DIR),
                    creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                )
                print(f"Started: {daemon['name']}")
            except Exception as e:
                print(f"Failed to start {daemon['name']}: {e}")
        else:
            print(f"Missing: {script_path}")

if __name__ == "__main__":
    launch_daemons()
