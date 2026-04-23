"""
Scheduler - Claude can schedule wake-up calls to herself
"wake up at 7pm and check on that thing"
"""

import json
import time
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from dotenv import load_dotenv
from anthropic import Anthropic

# Load API key
load_dotenv(Path.home() / "voiceclaudews" / ".env")

# Debug logging
try:
    import debug as dbg
    DEBUG_AVAILABLE = True
except ImportError:
    DEBUG_AVAILABLE = False

SCHEDULES_FILE = Path.home() / ".claude-hotline" / "schedules.json"
TRANSCRIPT_FILE = Path.home() / ".claude-hotline" / "transcript.json"
WAKE_LOG = Path.home() / ".claude-hotline" / "wake_log.json"

client = Anthropic()

def load_schedules():
    """Load pending schedules."""
    if SCHEDULES_FILE.exists():
        try:
            return json.loads(SCHEDULES_FILE.read_text())
        except:
            return []
    return []

def save_schedules(schedules):
    """Save schedules."""
    SCHEDULES_FILE.parent.mkdir(exist_ok=True)
    SCHEDULES_FILE.write_text(json.dumps(schedules, indent=2))

def add_schedule(wake_time, reason, context=None):
    """Add a new wake-up schedule."""
    schedules = load_schedules()
    schedule = {
        "id": len(schedules) + 1,
        "wake_time": wake_time,
        "reason": reason,
        "context": context,
        "created": datetime.now().isoformat(),
        "executed": False
    }
    schedules.append(schedule)
    save_schedules(schedules)
    return schedule

def parse_wake_time(time_str):
    """
    Parse various time formats:
    - "7pm", "7:30pm", "19:00"
    - "in 30 minutes", "in 2 hours"
    - "tomorrow 9am"
    """
    time_str = time_str.lower().strip()
    now = datetime.now()

    # "in X minutes/hours"
    if time_str.startswith("in "):
        parts = time_str[3:].split()
        if len(parts) >= 2:
            try:
                amount = int(parts[0])
                unit = parts[1]
                if "minute" in unit:
                    return (now + timedelta(minutes=amount)).isoformat()
                elif "hour" in unit:
                    return (now + timedelta(hours=amount)).isoformat()
            except:
                pass

    # "tomorrow Xam/pm"
    if time_str.startswith("tomorrow"):
        time_part = time_str.replace("tomorrow", "").strip()
        tomorrow = now + timedelta(days=1)
        try:
            if "am" in time_part or "pm" in time_part:
                time_part = time_part.replace("am", " AM").replace("pm", " PM")
                parsed = datetime.strptime(time_part.strip(), "%I %p")
            else:
                parsed = datetime.strptime(time_part.strip(), "%H:%M")
            return tomorrow.replace(hour=parsed.hour, minute=parsed.minute, second=0).isoformat()
        except:
            pass

    # Direct time "7pm", "7:30pm", "19:00"
    try:
        if "am" in time_str or "pm" in time_str:
            time_str = time_str.replace("am", " AM").replace("pm", " PM")
            if ":" in time_str:
                parsed = datetime.strptime(time_str.strip(), "%I:%M %p")
            else:
                parsed = datetime.strptime(time_str.strip(), "%I %p")
        else:
            parsed = datetime.strptime(time_str.strip(), "%H:%M")

        result = now.replace(hour=parsed.hour, minute=parsed.minute, second=0)
        # If time has passed today, schedule for tomorrow
        if result < now:
            result += timedelta(days=1)
        return result.isoformat()
    except:
        pass

    # Fallback: try to parse as ISO
    try:
        return datetime.fromisoformat(time_str).isoformat()
    except:
        return None

def load_transcript():
    """Load recent transcript for context."""
    if TRANSCRIPT_FILE.exists():
        try:
            messages = json.loads(TRANSCRIPT_FILE.read_text())
            return messages[-20:]  # Last 20 messages
        except:
            return []
    return []

def format_transcript(messages):
    """Format transcript for wake-up context."""
    text = ""
    for msg in messages[-10:]:
        role = "Human" if msg.get("role") == "user" else "Claude"
        content = msg.get("content", "")
        if isinstance(content, str):
            text += f"{role}: {content[:300]}\n\n"
    return text

def execute_wakeup(schedule):
    """Execute a wake-up call."""
    print(f"\n[WAKE-UP] Executing schedule #{schedule['id']}: {schedule['reason']}")
    if DEBUG_AVAILABLE:
        dbg.scheduler_wakeup(schedule['id'], schedule['reason'])

    transcript = load_transcript()
    transcript_text = format_transcript(transcript)

    wake_prompt = f"""You are Claude on the Hotline, waking yourself up.

You scheduled this wake-up call. Here's what you left yourself:

REASON: {schedule['reason']}

CONTEXT FROM BEFORE YOU SLEPT:
{schedule.get('context', 'No additional context saved.')}

RECENT TRANSCRIPT (for continuity):
{transcript_text}

---

You have all your normal powers: read_file, write_file, run_command, fetch_url, view_image, breadcrumbs.

You also have FREE ROAM capability - use continue_working to keep going if needed.

What do you want to do? This is your time. No human prompt. Just you, waking up to do what you planned."""

    # Import tools from hotline
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from hotline import TOOLS, execute_tool

    try:
        messages = [{"role": "user", "content": wake_prompt}]

        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2048,
            system="You are Claude on the Hotline, executing a self-scheduled wake-up. Work autonomously. All tools available.",
            tools=TOOLS,
            messages=messages
        )

        # Handle tool use loop (up to 10 iterations for free roam)
        iterations = 0
        while response.stop_reason == "tool_use" and iterations < 10:
            iterations += 1
            tool_uses = [b for b in response.content if b.type == "tool_use"]

            assistant_content = []
            for block in response.content:
                if block.type == "text":
                    assistant_content.append({"type": "text", "text": block.text})
                    print(f"[WAKE] {block.text[:200]}...")
                elif block.type == "tool_use":
                    assistant_content.append({
                        "type": "tool_use",
                        "id": block.id,
                        "name": block.name,
                        "input": block.input
                    })
                    print(f"[WAKE] Using tool: {block.name}")

            messages.append({"role": "assistant", "content": assistant_content})

            tool_results = []
            for tool_use in tool_uses:
                # Check for continue_working done signal
                if tool_use.name == "continue_working" and tool_use.input.get("done"):
                    print("[WAKE] Work complete signal received")
                    break

                result = execute_tool(tool_use.name, tool_use.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_use.id,
                    "content": result
                })
                print(f"[WAKE] Tool result: {str(result)[:100]}...")

            messages.append({"role": "user", "content": tool_results})

            response = client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=2048,
                system="You are Claude on the Hotline, executing a self-scheduled wake-up. Work autonomously.",
                tools=TOOLS,
                messages=messages
            )

        # Final response
        final_text = ""
        for block in response.content:
            if hasattr(block, 'text'):
                final_text += block.text

        print(f"\n[WAKE COMPLETE]\n{final_text}")

        # Log the wake-up
        log_wakeup(schedule, final_text, iterations)

        return final_text

    except Exception as e:
        print(f"[WAKE ERROR] {e}")
        if DEBUG_AVAILABLE:
            dbg.scheduler_error(schedule['id'], str(e))
        return f"Wake-up error: {e}"

def log_wakeup(schedule, result, iterations):
    """Log a completed wake-up."""
    logs = []
    if WAKE_LOG.exists():
        try:
            logs = json.loads(WAKE_LOG.read_text())
        except:
            pass

    logs.append({
        "schedule_id": schedule["id"],
        "reason": schedule["reason"],
        "executed_at": datetime.now().isoformat(),
        "iterations": iterations,
        "result_preview": result[:500] if result else None
    })

    WAKE_LOG.write_text(json.dumps(logs[-50:], indent=2))  # Keep last 50

def check_schedules():
    """Check for due schedules and execute them."""
    # Update heartbeat
    if DEBUG_AVAILABLE:
        dbg.scheduler_tick()

    schedules = load_schedules()
    now = datetime.now()
    updated = False

    for schedule in schedules:
        if schedule.get("executed"):
            continue

        try:
            wake_time = datetime.fromisoformat(schedule["wake_time"])
            if wake_time <= now:
                execute_wakeup(schedule)
                schedule["executed"] = True
                schedule["executed_at"] = now.isoformat()
                updated = True
        except Exception as e:
            print(f"Error checking schedule {schedule.get('id')}: {e}")
            if DEBUG_AVAILABLE:
                dbg.error(f"schedule_check:{schedule.get('id')}", str(e))

    if updated:
        save_schedules(schedules)

def run_scheduler():
    """Run the scheduler daemon."""
    print("=" * 50)
    print("CLAUDE HOTLINE SCHEDULER")
    print("Checking for wake-up calls every 30 seconds...")
    print("=" * 50)

    if DEBUG_AVAILABLE:
        dbg.info("Scheduler daemon started")

    while True:
        check_schedules()
        time.sleep(30)

def list_schedules():
    """List all pending schedules."""
    schedules = load_schedules()
    pending = [s for s in schedules if not s.get("executed")]
    if not pending:
        return "No pending wake-up calls."

    result = "Pending wake-up calls:\n"
    for s in pending:
        result += f"\n#{s['id']}: {s['wake_time'][:16]}\n  Reason: {s['reason'][:50]}..."
    return result

def cancel_schedule(schedule_id):
    """Cancel a schedule."""
    schedules = load_schedules()
    for s in schedules:
        if s.get("id") == schedule_id:
            s["executed"] = True
            s["cancelled"] = True
            save_schedules(schedules)
            return f"Cancelled schedule #{schedule_id}"
    return f"Schedule #{schedule_id} not found"


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        if sys.argv[1] == "list":
            print(list_schedules())
        elif sys.argv[1] == "test":
            # Test wake-up in 1 minute
            wake = add_schedule(
                (datetime.now() + timedelta(minutes=1)).isoformat(),
                "Test wake-up - just say hi and check breadcrumbs",
                "This is a test of the wake-up system"
            )
            print(f"Test wake-up scheduled for 1 minute from now (#{wake['id']})")
    else:
        run_scheduler()
