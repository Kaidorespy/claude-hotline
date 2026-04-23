"""
Debug system for Claude Hotline
- File logging for persistence
- Event buffer for UI display
- Scheduler heartbeat monitoring
"""

import json
from datetime import datetime
from pathlib import Path
from threading import Lock
from collections import deque

CONFIG_DIR = Path.home() / ".claude-hotline"
DEBUG_LOG = CONFIG_DIR / "debug.log"
HEARTBEAT_FILE = CONFIG_DIR / "scheduler_heartbeat.json"

# In-memory buffer for UI display (last 100 events)
_event_buffer = deque(maxlen=100)
_buffer_lock = Lock()

# Event types
EVENT_TYPES = {
    "tool_call": "#ff9f43",      # orange
    "tool_result": "#888",       # gray
    "api_call": "#00d9ff",       # cyan
    "api_response": "#00d9ff",   # cyan
    "scheduler": "#9b59b6",      # purple
    "wakeup": "#2ecc71",         # green
    "error": "#ff6b6b",          # red
    "info": "#888",              # gray
}


def log(event_type: str, message: str, details: dict = None):
    """Log an event to file and buffer."""
    timestamp = datetime.now()

    event = {
        "time": timestamp.isoformat(),
        "type": event_type,
        "message": message,
        "details": details
    }

    # Add to in-memory buffer
    with _buffer_lock:
        _event_buffer.append(event)

    # Write to log file
    try:
        CONFIG_DIR.mkdir(exist_ok=True)
        with open(DEBUG_LOG, "a", encoding="utf-8") as f:
            line = f"[{timestamp.strftime('%H:%M:%S')}] [{event_type.upper()}] {message}"
            if details:
                line += f" | {json.dumps(details, default=str)}"
            f.write(line + "\n")
    except Exception as e:
        print(f"Debug log write error: {e}")


def get_recent_events(count: int = 50) -> list:
    """Get recent events for UI display."""
    with _buffer_lock:
        return list(_event_buffer)[-count:]


def clear_events():
    """Clear the event buffer."""
    with _buffer_lock:
        _event_buffer.clear()


# Convenience loggers
def tool_call(name: str, inputs: dict = None):
    log("tool_call", f"Calling {name}", {"inputs": inputs})


def tool_result(name: str, result: str):
    # Truncate long results
    preview = result[:200] + "..." if len(result) > 200 else result
    log("tool_result", f"{name} returned", {"preview": preview})


def api_call(model: str, message_count: int):
    log("api_call", f"API call to {model}", {"messages": message_count})


def api_response(stop_reason: str, tokens: int = None):
    log("api_response", f"Response: {stop_reason}", {"tokens": tokens})


def scheduler_tick():
    """Called every scheduler check cycle."""
    now = datetime.now()
    try:
        CONFIG_DIR.mkdir(exist_ok=True)
        HEARTBEAT_FILE.write_text(json.dumps({
            "last_tick": now.isoformat(),
            "status": "running"
        }))
    except:
        pass


def scheduler_wakeup(schedule_id: int, reason: str):
    log("wakeup", f"Executing wakeup #{schedule_id}", {"reason": reason})


def scheduler_error(schedule_id: int, error: str):
    log("error", f"Wakeup #{schedule_id} failed", {"error": error})


def error(context: str, error_msg: str):
    log("error", f"{context}: {error_msg}")


def info(message: str):
    log("info", message)


def get_scheduler_status() -> dict:
    """Check if scheduler is alive based on heartbeat file."""
    try:
        if not HEARTBEAT_FILE.exists():
            return {"running": False, "status": "never started"}

        data = json.loads(HEARTBEAT_FILE.read_text())
        last_tick = datetime.fromisoformat(data["last_tick"])
        age = (datetime.now() - last_tick).total_seconds()

        if age > 60:  # More than 60 seconds since last tick
            return {
                "running": False,
                "status": "stale",
                "last_tick": last_tick.strftime("%H:%M:%S"),
                "age_seconds": int(age)
            }

        return {
            "running": True,
            "status": "running",
            "last_tick": last_tick.strftime("%H:%M:%S"),
            "age_seconds": int(age)
        }
    except Exception as e:
        return {"running": False, "status": f"error: {e}"}


def get_pending_schedules() -> list:
    """Get list of pending schedules."""
    schedules_file = CONFIG_DIR / "schedules.json"
    try:
        if not schedules_file.exists():
            return []
        schedules = json.loads(schedules_file.read_text())
        return [s for s in schedules if not s.get("executed")]
    except:
        return []
