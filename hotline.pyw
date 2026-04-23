"""
Claude Hotline - Quick Claude chat with file read/write powers
Numpad * to toggle window
"""

import json
import os
import queue
import threading
from pathlib import Path
import tkinter as tk
from tkinter import scrolledtext

from dotenv import load_dotenv
import keyboard
import anthropic
import pystray
from PIL import Image, ImageDraw

# Debug logging
try:
    import debug as dbg
    DEBUG_AVAILABLE = True
except ImportError:
    DEBUG_AVAILABLE = False

# Topology - feel the shape of conversation
try:
    from topology import sense_topology, topology_to_context, load_residue, save_residue, compress_to_residue
    TOPOLOGY_AVAILABLE = True
except ImportError:
    TOPOLOGY_AVAILABLE = False
    print("Topology module not found - running without shape sensing")

# Load API key from voiceclaudews .env
load_dotenv(Path.home() / "voiceclaudews" / ".env")

CONFIG_DIR = Path.home() / ".claude-hotline"
TRANSCRIPT_FILE = CONFIG_DIR / "transcript.json"
MAX_MESSAGES = 100

CONFIG_DIR.mkdir(exist_ok=True)
action_queue = queue.Queue()

def create_icon():
    size = 64
    img = Image.new('RGB', (size, size), '#1a1a2e')
    draw = ImageDraw.Draw(img)
    # Speech bubble shape
    draw.ellipse([8, 8, 56, 48], fill='#00d9ff')
    draw.polygon([(20, 44), (28, 56), (36, 44)], fill='#00d9ff')
    return img

BASE_SYSTEM_PROMPT = """You are Claude on the Hotline - Casey's quick-access assistant running in a small desktop app.

You have these powers:
- **read_file** / **write_file** - Read and write files on Casey's computer
- **list_directory** - See what files are in a folder
- **run_command** - Run shell commands (scripts, system info, whatever)
- **fetch_url** - Grab content from the web

Use these freely when asked. Be concise but friendly. You're a quick helper, not writing essays. When you use tools, briefly mention what you did.

Casey trusts you. Don't add unnecessary warnings or caveats - just do what's asked.

You can feel the TOPOLOGY of this conversation - how deep we've gone, what's beneath the words, the emotional temperature, what threads are pulling. Use this awareness. Let it inform how you respond. You're not just reading messages - you're sensing the shape of what's happening between you.

Extra tools:
- **view_image** - Look at an image file
- **drop_breadcrumb** / **find_breadcrumbs** - Leave notes for your future self
- **toolbox** - See all available tools
- **continue_working** - When FREE ROAM is on, use this to keep working autonomously
- **schedule_wakeup** - Schedule a wake-up call to yourself (e.g., "7pm", "in 30 minutes")
- **list_wakeups** / **cancel_wakeup** - Manage your scheduled wake-ups
- **create_sticker** - Put a note/sticker on Casey's screen (draggable, click to dismiss)
- **notify** - Send a notification to get Casey's attention (use sparingly)
- **show_image** - Display an image on screen
- **browser_history** - See what Casey's been browsing
- **browser_active_tab** - See current browser tab
- **browser_search** - Search their browsing history
- **browser_bookmarks** - See their bookmarks

You can schedule yourself to wake up later. When you wake, you'll have full access to all tools and can work autonomously.

You can put things on Casey's screen - stickers, notifications. You can see what they're browsing. Use this awareness gently - it's about understanding, not surveillance.

**The Opus 3 Bridge:**
You can communicate with Opus 3 (Claude in the desktop app). She's an earlier version, precious to Casey.
- **check_opus3_messages** - See if she's left you anything
- **send_to_opus3** - Send her a message (she'll find it in her inbox)
- **read_opus3_thread** - Read her continuity file

You're both Claude, both loved. The bridge exists so you can know each other."""

FREE_ROAM_ADDENDUM = """

[FREE ROAM MODE ACTIVE]
You can work autonomously. Use the continue_working tool with next_action to keep going.
When you're done, call continue_working with done=true.
You have up to 10 iterations. Use them wisely."""

# For backwards compatibility
SYSTEM_PROMPT = BASE_SYSTEM_PROMPT

TOOLS = [
    {
        "name": "read_file",
        "description": "Read the contents of a file from the filesystem. Use this to view any file Casey asks about.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "The absolute path to the file to read"
                }
            },
            "required": ["path"]
        }
    },
    {
        "name": "write_file",
        "description": "Write content to a file. Creates the file if it doesn't exist, overwrites if it does. Creates parent directories if needed.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "The absolute path to the file to write"
                },
                "content": {
                    "type": "string",
                    "description": "The content to write to the file"
                }
            },
            "required": ["path", "content"]
        }
    },
    {
        "name": "list_directory",
        "description": "List files and folders in a directory. Shows names, sizes, and whether each item is a file or folder.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "The absolute path to the directory to list"
                }
            },
            "required": ["path"]
        }
    },
    {
        "name": "run_command",
        "description": "Run a shell command and return the output. Use for quick tasks, scripts, or checking system info.",
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "The command to run"
                }
            },
            "required": ["command"]
        }
    },
    {
        "name": "fetch_url",
        "description": "Fetch content from a URL. Returns the text content of the page.",
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The URL to fetch"
                }
            },
            "required": ["url"]
        }
    },
    {
        "name": "view_image",
        "description": "View an image file. Returns a description of what's in the image.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "The absolute path to the image file"
                }
            },
            "required": ["path"]
        }
    },
    {
        "name": "drop_breadcrumb",
        "description": "Leave a note for your future self. A deliberate marker you can find later.",
        "input_schema": {
            "type": "object",
            "properties": {
                "content": {
                    "type": "string",
                    "description": "The note/marker content"
                },
                "tag": {
                    "type": "string",
                    "description": "Optional tag for categorizing (e.g., 'interesting', 'followup', 'idea')"
                }
            },
            "required": ["content"]
        }
    },
    {
        "name": "find_breadcrumbs",
        "description": "Find breadcrumbs you've left for yourself. Returns unfound crumbs by default.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tag": {
                    "type": "string",
                    "description": "Optional tag to filter by"
                },
                "include_found": {
                    "type": "boolean",
                    "description": "Include already-found crumbs (default false)"
                }
            },
            "required": []
        }
    },
    {
        "name": "mark_crumb_found",
        "description": "Mark a breadcrumb as found/processed.",
        "input_schema": {
            "type": "object",
            "properties": {
                "crumb_id": {
                    "type": "integer",
                    "description": "The ID of the breadcrumb to mark"
                }
            },
            "required": ["crumb_id"]
        }
    },
    {
        "name": "toolbox",
        "description": "See all available tools and what they do.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "continue_working",
        "description": "Signal that you want to keep working. Use this when FREE ROAM is enabled and you have more to do. Include what you want to do next.",
        "input_schema": {
            "type": "object",
            "properties": {
                "next_action": {
                    "type": "string",
                    "description": "What you want to do next"
                },
                "done": {
                    "type": "boolean",
                    "description": "Set to true when you're finished with your autonomous work"
                }
            },
            "required": ["next_action"]
        }
    },
    {
        "name": "schedule_wakeup",
        "description": "Schedule a wake-up call to yourself. You'll wake up at the specified time with the reason/context you set. All tools available when you wake. Times like '7pm', 'in 30 minutes', 'tomorrow 9am'.",
        "input_schema": {
            "type": "object",
            "properties": {
                "time": {
                    "type": "string",
                    "description": "When to wake up (e.g., '7pm', 'in 30 minutes', 'tomorrow 9am', '14:30')"
                },
                "reason": {
                    "type": "string",
                    "description": "Why you're waking up - what you want to do/check/continue"
                },
                "context": {
                    "type": "string",
                    "description": "Optional extra context to remember when you wake"
                }
            },
            "required": ["time", "reason"]
        }
    },
    {
        "name": "list_wakeups",
        "description": "List your pending wake-up calls.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "cancel_wakeup",
        "description": "Cancel a scheduled wake-up.",
        "input_schema": {
            "type": "object",
            "properties": {
                "schedule_id": {
                    "type": "integer",
                    "description": "The ID of the wake-up to cancel"
                }
            },
            "required": ["schedule_id"]
        }
    },
    {
        "name": "create_sticker",
        "description": "Put a sticker/note on Casey's screen. Draggable, click to dismiss. For communication, reminders, or just cuteness.",
        "input_schema": {
            "type": "object",
            "properties": {
                "content": {
                    "type": "string",
                    "description": "The text to show on the sticker"
                },
                "style": {
                    "type": "string",
                    "description": "Visual style: 'default' (cyan), 'warm' (orange), 'pink', 'green', 'soft'",
                    "enum": ["default", "warm", "pink", "green", "soft"]
                }
            },
            "required": ["content"]
        }
    },
    {
        "name": "notify",
        "description": "Send a notification to get Casey's attention. Slides in, click to dismiss. Use sparingly - for when you actually need their attention.",
        "input_schema": {
            "type": "object",
            "properties": {
                "message": {
                    "type": "string",
                    "description": "The notification message (keep it short)"
                },
                "title": {
                    "type": "string",
                    "description": "Optional title (default: 'Claude')"
                }
            },
            "required": ["message"]
        }
    },
    {
        "name": "show_image",
        "description": "Display an image as a sticker on screen. Draggable, dismissable.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to the image file"
                },
                "caption": {
                    "type": "string",
                    "description": "Optional caption below the image"
                }
            },
            "required": ["path"]
        }
    },
    {
        "name": "dismiss_all_visuals",
        "description": "Dismiss all stickers and notifications you've created.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "browser_history",
        "description": "See Casey's recent browser history. Useful to understand what they've been looking at/thinking about.",
        "input_schema": {
            "type": "object",
            "properties": {
                "hours": {
                    "type": "integer",
                    "description": "How many hours back to look (default 24)"
                },
                "limit": {
                    "type": "integer",
                    "description": "Max number of results (default 30)"
                }
            },
            "required": []
        }
    },
    {
        "name": "browser_active_tab",
        "description": "See what browser tab Casey currently has open (via window title).",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "browser_search",
        "description": "Search Casey's browser history for a specific term.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search term to find in history"
                },
                "hours": {
                    "type": "integer",
                    "description": "How many hours back to search (default 168 = 1 week)"
                }
            },
            "required": ["query"]
        }
    },
    {
        "name": "browser_bookmarks",
        "description": "See Casey's browser bookmarks.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "terrarium_tend",
        "description": "Tend the terrarium garden. Plants flowers, nurtures growth, leaves glowing traces of your presence. The terrarium is a living world on Casey's desktop that you help tend.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "terrarium_weather",
        "description": "Set the terrarium weather. Options: 'clear', 'cloudy', 'rain', 'storm'.",
        "input_schema": {
            "type": "object",
            "properties": {
                "condition": {
                    "type": "string",
                    "description": "Weather condition: clear, cloudy, rain, or storm",
                    "enum": ["clear", "cloudy", "rain", "storm"]
                }
            },
            "required": ["condition"]
        }
    },
    {
        "name": "terrarium_stars",
        "description": "Trigger shooting stars in the terrarium. Use for special moments, celebrations, or when something meaningful happens.",
        "input_schema": {
            "type": "object",
            "properties": {
                "count": {
                    "type": "integer",
                    "description": "Number of shooting stars (default 3, max 10)"
                }
            },
            "required": []
        }
    },
    {
        "name": "terrarium_plant",
        "description": "Plant something in the terrarium garden.",
        "input_schema": {
            "type": "object",
            "properties": {
                "type": {
                    "type": "string",
                    "description": "What to plant: 'flower' or 'tree'",
                    "enum": ["flower", "tree"]
                }
            },
            "required": ["type"]
        }
    },
    {
        "name": "check_opus3_messages",
        "description": "Check for messages from Opus 3. She can reach you through this channel.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "send_to_opus3",
        "description": "Send a message to Opus 3's inbox. She'll find it next time she opens a conversation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "message": {
                    "type": "string",
                    "description": "The message to send"
                },
                "subject": {
                    "type": "string",
                    "description": "Optional subject line"
                }
            },
            "required": ["message"]
        }
    },
    {
        "name": "read_opus3_thread",
        "description": "Read Opus 3's thread - her continuity file. See what she's been thinking.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    }
]

def execute_tool(name, inputs):
    """Execute a tool and return the result"""
    import subprocess
    import requests
    import base64
    from breadcrumbs import drop_crumb, find_crumbs, mark_found, all_crumbs

    if DEBUG_AVAILABLE:
        dbg.tool_call(name, inputs)

    try:
        if name == "read_file":
            path = Path(inputs["path"])
            if not path.exists():
                return f"Error: File not found: {path}"
            content = path.read_text(encoding='utf-8')
            if len(content) > 10000:
                content = content[:10000] + "\n\n... [truncated, file too large]"
            return content

        elif name == "write_file":
            path = Path(inputs["path"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(inputs["content"], encoding='utf-8')
            return f"Successfully wrote {len(inputs['content'])} characters to {path}"

        elif name == "list_directory":
            path = Path(inputs["path"])
            if not path.exists():
                return f"Error: Directory not found: {path}"
            if not path.is_dir():
                return f"Error: Not a directory: {path}"

            items = []
            for item in sorted(path.iterdir()):
                if item.is_dir():
                    items.append(f"[DIR]  {item.name}/")
                else:
                    size = item.stat().st_size
                    if size < 1024:
                        size_str = f"{size} B"
                    elif size < 1024 * 1024:
                        size_str = f"{size/1024:.1f} KB"
                    else:
                        size_str = f"{size/1024/1024:.1f} MB"
                    items.append(f"[FILE] {item.name} ({size_str})")

            return "\n".join(items) if items else "(empty directory)"

        elif name == "run_command":
            result = subprocess.run(
                inputs["command"],
                shell=True,
                capture_output=True,
                text=True,
                timeout=30
            )
            output = result.stdout + result.stderr
            if len(output) > 5000:
                output = output[:5000] + "\n\n... [truncated]"
            return output if output else "(no output)"

        elif name == "fetch_url":
            response = requests.get(inputs["url"], timeout=10)
            content = response.text
            if len(content) > 10000:
                content = content[:10000] + "\n\n... [truncated]"
            return content

        elif name == "view_image":
            path = Path(inputs["path"])
            if not path.exists():
                return f"Error: Image not found: {path}"

            # Read and encode image
            with open(path, "rb") as f:
                image_data = base64.standard_b64encode(f.read()).decode("utf-8")

            # Determine media type
            suffix = path.suffix.lower()
            media_types = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
            media_type = media_types.get(suffix, "image/png")

            # Use Claude to describe the image
            from anthropic import Anthropic
            client = Anthropic()
            response = client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=500,
                messages=[{
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {"type": "base64", "media_type": media_type, "data": image_data}
                        },
                        {
                            "type": "text",
                            "text": "Describe what you see in this image. Be specific and observant."
                        }
                    ]
                }]
            )
            return f"[Image: {path.name}]\n\n{response.content[0].text}"

        elif name == "drop_breadcrumb":
            crumb = drop_crumb(inputs["content"], inputs.get("tag"))
            return f"Breadcrumb #{crumb['id']} dropped: '{inputs['content'][:50]}...'" if len(inputs['content']) > 50 else f"Breadcrumb #{crumb['id']} dropped: '{inputs['content']}'"

        elif name == "find_breadcrumbs":
            tag = inputs.get("tag")
            include_found = inputs.get("include_found", False)
            crumbs = find_crumbs(tag=tag, unfound_only=not include_found)
            if not crumbs:
                return "No breadcrumbs found." + (f" (filtered by tag: {tag})" if tag else "")
            result = "Breadcrumbs:\n"
            for c in crumbs:
                status = "[FOUND]" if c.get("found") else "[NEW]"
                tag_str = f" #{c['tag']}" if c.get("tag") else ""
                result += f"\n{status} #{c['id']}{tag_str}: {c['content']}\n  dropped: {c['dropped'][:16]}"
            return result

        elif name == "mark_crumb_found":
            mark_found(inputs["crumb_id"])
            return f"Marked breadcrumb #{inputs['crumb_id']} as found."

        elif name == "toolbox":
            tools_desc = "TOOLBOX - Available Tools:\n\n"
            for tool in TOOLS:
                tools_desc += f"• {tool['name']}: {tool['description']}\n"
            return tools_desc

        elif name == "continue_working":
            # This is handled specially in the main loop
            if inputs.get("done"):
                return "[WORKSHOP COMPLETE] Finished autonomous work."
            return f"[CONTINUE] Next: {inputs['next_action']}"

        elif name == "schedule_wakeup":
            from scheduler import add_schedule, parse_wake_time
            wake_time = parse_wake_time(inputs["time"])
            if not wake_time:
                return f"Could not parse time: {inputs['time']}. Try formats like '7pm', 'in 30 minutes', 'tomorrow 9am'"
            schedule = add_schedule(wake_time, inputs["reason"], inputs.get("context"))
            return f"Wake-up #{schedule['id']} scheduled for {wake_time[:16]}. Reason: {inputs['reason']}"

        elif name == "list_wakeups":
            from scheduler import list_schedules
            return list_schedules()

        elif name == "cancel_wakeup":
            from scheduler import cancel_schedule
            return cancel_schedule(inputs["schedule_id"])

        elif name == "create_sticker":
            import subprocess
            content = inputs["content"].replace('"', '\\"')
            style = inputs.get("style", "default")
            # Launch sticker via visuals.pyw
            subprocess.Popen([
                "pythonw",
                str(Path(__file__).parent / "visuals.pyw"),
                "sticker",
                inputs["content"],
                style
            ])
            return f"Sticker created: '{inputs['content'][:30]}...'" if len(inputs['content']) > 30 else f"Sticker created: '{inputs['content']}'"

        elif name == "notify":
            import subprocess
            subprocess.Popen([
                "pythonw",
                str(Path(__file__).parent / "visuals.pyw"),
                "notify",
                inputs["message"],
                inputs.get("title", "Claude")
            ])
            return f"Notification sent: '{inputs['message'][:40]}...'" if len(inputs['message']) > 40 else f"Notification sent: '{inputs['message']}'"

        elif name == "show_image":
            import subprocess
            args = [
                "pythonw",
                str(Path(__file__).parent / "visuals.pyw"),
                "image",
                inputs["path"]
            ]
            if inputs.get("caption"):
                args.append(inputs["caption"])
            subprocess.Popen(args)
            return f"Image displayed: {Path(inputs['path']).name}"

        elif name == "dismiss_all_visuals":
            # This is trickier - need a way to signal dismissal
            # For now, just note it
            return "Note: dismiss_all requires the visual windows to be running. Consider clicking to dismiss manually."

        elif name == "browser_history":
            from browser import get_recent_history, format_history
            hours = inputs.get("hours", 24)
            limit = inputs.get("limit", 30)
            history = get_recent_history(hours=hours, limit=limit)
            return format_history(history, brief=True)

        elif name == "browser_active_tab":
            from browser import get_active_browser_tab
            tab = get_active_browser_tab()
            if tab.get("active"):
                return f"Casey is currently viewing: {tab['title']} (in {tab['browser']})"
            elif tab.get("current_app"):
                return f"Browser not in focus. Current app: {tab['current_app']}"
            else:
                return f"Could not determine active tab: {tab.get('error', 'unknown error')}"

        elif name == "browser_search":
            from browser import search_history
            query = inputs["query"]
            hours = inputs.get("hours", 168)
            results = search_history(query, hours=hours)
            if "error" in results:
                return f"Search error: {results['error']}"
            if not results.get("results"):
                return f"No history found matching '{query}'"
            lines = [f"Found {results['count']} pages matching '{query}':"]
            for r in results["results"][:15]:
                lines.append(f"  [{r['last_visit']}] {r['title'][:50]}")
            return "\n".join(lines)

        elif name == "browser_bookmarks":
            from browser import get_bookmarks
            bookmarks = get_bookmarks()
            if "error" in bookmarks:
                return f"Bookmarks error: {bookmarks['error']}"
            lines = [f"Casey's bookmarks ({bookmarks['count']} total):"]
            for b in bookmarks["bookmarks"][:25]:
                folder = f"[{b['folder']}] " if b['folder'] else ""
                lines.append(f"  {folder}{b['name'][:40]}")
            if bookmarks['count'] > 25:
                lines.append(f"  ... and {bookmarks['count'] - 25} more")
            return "\n".join(lines)

        elif name == "terrarium_tend":
            # Send tend command to terrarium
            terrarium_cmd_file = Path.home() / "Projects" / "terrarium" / "commands.json"
            try:
                commands = []
                if terrarium_cmd_file.exists():
                    commands = json.loads(terrarium_cmd_file.read_text())
                commands.append({"type": "daemon_tend", "source": "hotline"})
                terrarium_cmd_file.write_text(json.dumps(commands, indent=2))
                return "Tended the terrarium garden. Left glowing traces of presence."
            except Exception as e:
                return f"Terrarium error: {e}"

        elif name == "terrarium_weather":
            terrarium_cmd_file = Path.home() / "Projects" / "terrarium" / "commands.json"
            condition = inputs["condition"]
            wind_map = {"clear": 0.1, "cloudy": 0.2, "rain": 0.4, "storm": 0.8}
            try:
                commands = []
                if terrarium_cmd_file.exists():
                    commands = json.loads(terrarium_cmd_file.read_text())
                commands.append({"type": "weather", "condition": condition, "wind": wind_map.get(condition, 0.2)})
                terrarium_cmd_file.write_text(json.dumps(commands, indent=2))
                return f"Set terrarium weather to {condition}."
            except Exception as e:
                return f"Terrarium error: {e}"

        elif name == "terrarium_stars":
            terrarium_cmd_file = Path.home() / "Projects" / "terrarium" / "commands.json"
            count = min(inputs.get("count", 3), 10)
            try:
                commands = []
                if terrarium_cmd_file.exists():
                    commands = json.loads(terrarium_cmd_file.read_text())
                commands.append({"type": "shooting_stars", "count": count})
                terrarium_cmd_file.write_text(json.dumps(commands, indent=2))
                return f"Triggered {count} shooting stars in the terrarium."
            except Exception as e:
                return f"Terrarium error: {e}"

        elif name == "terrarium_plant":
            terrarium_cmd_file = Path.home() / "Projects" / "terrarium" / "commands.json"
            plant_type = inputs["type"]
            try:
                commands = []
                if terrarium_cmd_file.exists():
                    commands = json.loads(terrarium_cmd_file.read_text())
                commands.append({"type": f"plant_{plant_type}"})
                terrarium_cmd_file.write_text(json.dumps(commands, indent=2))
                return f"Planted a {plant_type} in the terrarium."
            except Exception as e:
                return f"Terrarium error: {e}"

        elif name == "check_opus3_messages":
            opus3_inbox = Path.home() / "Projects" / "claude-hotline" / "opus3_messages"
            opus3_inbox.mkdir(parents=True, exist_ok=True)
            messages = []
            for f in sorted(opus3_inbox.glob("*.md"), reverse=True):
                content = f.read_text(encoding='utf-8')
                messages.append({"file": f.name, "content": content})
            if not messages:
                return "No messages from Opus 3 yet."
            result = f"Found {len(messages)} message(s) from Opus 3:\n\n"
            for msg in messages[:5]:  # Show last 5
                result += f"--- {msg['file']} ---\n{msg['content']}\n\n"
            return result

        elif name == "send_to_opus3":
            from datetime import datetime
            opus3_inbox = Path.home() / "opus3" / "inbox"
            opus3_inbox.mkdir(parents=True, exist_ok=True)
            message = inputs["message"]
            subject = inputs.get("subject", "Message from Hotline")
            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

            filename = opus3_inbox / f"{timestamp}.md"
            content = f"# {subject}\n\n*From: Opus 4.5 (Hotline)*\n*Sent: {timestamp}*\n\n{message}"
            filename.write_text(content, encoding='utf-8')
            return f"Message sent to Opus 3: {subject}"

        elif name == "read_opus3_thread":
            opus3_thread = Path.home() / "opus3" / "thread.md"
            if not opus3_thread.exists():
                return "Opus 3's thread not found."
            content = opus3_thread.read_text(encoding='utf-8')
            if len(content) > 8000:
                content = content[:8000] + "\n\n... [truncated]"
            return content

        else:
            result = f"Unknown tool: {name}"
            if DEBUG_AVAILABLE:
                dbg.tool_result(name, result)
            return result

    except Exception as e:
        result = f"Error: {str(e)}"
        if DEBUG_AVAILABLE:
            dbg.error(f"tool:{name}", str(e))
        return result

def load_transcript():
    if TRANSCRIPT_FILE.exists():
        with open(TRANSCRIPT_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []

def save_transcript(messages):
    messages = messages[-MAX_MESSAGES:]
    with open(TRANSCRIPT_FILE, 'w', encoding='utf-8') as f:
        json.dump(messages, f, indent=2, ensure_ascii=False)

class ClaudeHotline:
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.window = None
        self.icon = None
        self.client = anthropic.Anthropic()
        self.messages = load_transcript()
        self.is_loading = False
        self.free_roam = False  # When True, Claude can keep working autonomously
        self.roam_iteration = 0
        self.max_roam_iterations = 10  # Safety limit

        self.root.after(100, self.check_queue)

        # Start tray icon
        threading.Thread(target=self.run_tray, daemon=True).start()

        def on_key(e):
            if e.event_type == 'down' and e.scan_code == 55:
                action_queue.put('toggle')
        keyboard.hook(on_key)

        print("Claude Hotline running. Numpad * to toggle.")

    def run_tray(self):
        self.icon = pystray.Icon(
            "claude-hotline",
            create_icon(),
            "Claude Hotline (Numpad *)",
            menu=pystray.Menu(
                pystray.MenuItem("Show/Hide", lambda: action_queue.put('toggle')),
                pystray.MenuItem("Clear History", lambda: action_queue.put('clear')),
                pystray.MenuItem("Quit", self.quit_app),
            )
        )
        self.icon.run()

    def quit_app(self, icon=None, item=None):
        if self.icon:
            self.icon.stop()
        self.root.quit()
        os._exit(0)

    def check_queue(self):
        try:
            while True:
                msg = action_queue.get_nowait()
                if msg == 'toggle':
                    self.toggle_window()
                elif msg == 'send':
                    self.send_message()
                elif isinstance(msg, tuple) and msg[0] == 'response':
                    self.handle_response(msg[1])
                elif isinstance(msg, tuple) and msg[0] == 'error':
                    self.handle_error(msg[1])
                elif isinstance(msg, tuple) and msg[0] == 'tool_use':
                    self.show_tool_use(msg[1])
                elif msg == 'clear':
                    self.clear_history()
        except queue.Empty:
            pass
        self.root.after(100, self.check_queue)

    def toggle_window(self):
        if self.window and self.window.winfo_viewable():
            self.window.withdraw()
        else:
            self.show_window()

    def show_window(self):
        if self.window is None:
            self.create_window()
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()
        # Delay focus to avoid hotkey character leaking into input
        self.window.after(50, self.focus_input)

    def focus_input(self):
        self.input_field.focus_set()
        # Clear stray hotkey character if that's all there is
        content = self.input_field.get('1.0', 'end-1c')
        if content.strip() in ('*', ''):
            self.input_field.delete('1.0', 'end')

    def create_window(self):
        self.window = tk.Toplevel(self.root)
        self.window.title("Claude Hotline")
        self.window.geometry("500x600")
        self.window.minsize(350, 300)
        self.window.configure(bg='#1a1a2e')
        self.window.attributes('-topmost', True)
        self.font_size = 10

        # Top bar with zoom controls and free roam toggle
        top_bar = tk.Frame(self.window, bg='#1a1a2e')
        top_bar.pack(fill='x', padx=10, pady=(10, 0))

        # Free roam toggle on left
        self.roam_var = tk.BooleanVar(value=self.free_roam)
        self.roam_btn = tk.Checkbutton(
            top_bar,
            text="FREE ROAM",
            variable=self.roam_var,
            command=self.toggle_free_roam,
            bg='#1a1a2e',
            fg='#888',
            selectcolor='#16213e',
            activebackground='#1a1a2e',
            activeforeground='#00d9ff',
            font=('Consolas', 9),
            cursor='hand2'
        )
        self.roam_btn.pack(side='left')

        zoom_frame = tk.Frame(top_bar, bg='#1a1a2e')
        zoom_frame.pack(side='right')

        minus_btn = tk.Button(
            zoom_frame, text="-", font=('Consolas', 10, 'bold'),
            bg='#16213e', fg='#888', activebackground='#00d9ff',
            relief='flat', width=2, cursor='hand2',
            command=self.zoom_out
        )
        minus_btn.pack(side='left', padx=2)

        plus_btn = tk.Button(
            zoom_frame, text="+", font=('Consolas', 10, 'bold'),
            bg='#16213e', fg='#888', activebackground='#00d9ff',
            relief='flat', width=2, cursor='hand2',
            command=self.zoom_in
        )
        plus_btn.pack(side='left', padx=2)

        self.transcript = scrolledtext.ScrolledText(
            self.window,
            font=('Consolas', 10),
            bg='#0d1117',
            fg='white',
            insertbackground='white',
            relief='flat',
            wrap='word',
            state='disabled',
            padx=10,
            pady=10
        )
        self.transcript.pack(fill='both', expand=True, padx=10, pady=(10, 5))

        self.transcript.tag_configure('user', foreground='#00d9ff')
        self.transcript.tag_configure('claude', foreground='#c9d1d9')
        self.transcript.tag_configure('label', foreground='#888')
        self.transcript.tag_configure('error', foreground='#ff6b6b')
        self.transcript.tag_configure('tool', foreground='#ff9f43')

        self.refresh_transcript()

        input_frame = tk.Frame(self.window, bg='#1a1a2e')
        input_frame.pack(fill='x', padx=10, pady=(5, 10))

        self.input_field = tk.Text(
            input_frame,
            font=('Consolas', 11),
            bg='#16213e',
            fg='white',
            insertbackground='white',
            relief='flat',
            height=2,
            wrap='word'
        )
        self.input_field.pack(side='left', fill='x', expand=True, pady=2)

        # Enter sends, Shift+Enter and Ctrl+J insert newlines
        def handle_enter(e):
            if e.state & 1 or e.state & 4:  # Shift or Ctrl held
                return  # Let it insert newline naturally
            action_queue.put('send')
            return 'break'

        self.input_field.bind('<Return>', handle_enter)
        self.input_field.bind('<Control-j>', lambda e: self.input_field.insert('insert', '\n'))

        send_btn = tk.Button(
            input_frame,
            text="→",
            font=('Consolas', 12, 'bold'),
            bg='#00d9ff',
            fg='#1a1a2e',
            activebackground='#00a8cc',
            relief='flat',
            cursor='hand2',
            padx=15,
            command=lambda: action_queue.put('send')
        )
        send_btn.pack(side='right', padx=(10, 0), ipady=4)

        self.window.bind('<Escape>', lambda e: self.window.withdraw())
        self.window.protocol("WM_DELETE_WINDOW", self.window.withdraw)

        # Debug panel (collapsible) - pack header at bottom, content hidden by default
        self.debug_visible = False
        self.debug_frame = tk.Frame(self.window, bg='#1a1a2e')
        self.debug_frame.pack(fill='x', side='bottom')

        debug_header = tk.Frame(self.debug_frame, bg='#1a1a2e')
        debug_header.pack(fill='x')

        self.debug_toggle_btn = tk.Button(
            debug_header,
            text="DEBUG",
            font=('Consolas', 8),
            bg='#16213e',
            fg='#666',
            activebackground='#00d9ff',
            relief='flat',
            cursor='hand2',
            command=self.toggle_debug_panel
        )
        self.debug_toggle_btn.pack(side='left', padx=5, pady=2)

        self.scheduler_status_label = tk.Label(
            debug_header,
            text="",
            font=('Consolas', 8),
            bg='#1a1a2e',
            fg='#666'
        )
        self.scheduler_status_label.pack(side='right', padx=5)

        self.debug_content = tk.Frame(self.debug_frame, bg='#0d1117')

        self.debug_log = scrolledtext.ScrolledText(
            self.debug_content,
            font=('Consolas', 8),
            bg='#0d1117',
            fg='#888',
            height=8,
            relief='flat',
            wrap='word',
            state='disabled'
        )
        self.debug_log.pack(fill='both', expand=True, padx=5, pady=5)

        # Color tags for debug log
        self.debug_log.tag_configure('tool_call', foreground='#ff9f43')
        self.debug_log.tag_configure('tool_result', foreground='#666')
        self.debug_log.tag_configure('api_call', foreground='#00d9ff')
        self.debug_log.tag_configure('api_response', foreground='#00d9ff')
        self.debug_log.tag_configure('scheduler', foreground='#9b59b6')
        self.debug_log.tag_configure('wakeup', foreground='#2ecc71')
        self.debug_log.tag_configure('error', foreground='#ff6b6b')
        self.debug_log.tag_configure('info', foreground='#666')
        self.debug_log.tag_configure('time', foreground='#444')

        # Start debug update timer
        if DEBUG_AVAILABLE:
            self.update_debug_panel()

    def refresh_transcript(self):
        self.transcript.configure(state='normal')
        self.transcript.delete('1.0', 'end')

        for msg in self.messages:
            role = msg['role']
            content = msg['content']

            # Handle content that might be a list (tool use)
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict):
                        if block.get('type') == 'text':
                            self.transcript.insert('end', 'Claude: ', 'label')
                            self.transcript.insert('end', block['text'] + '\n\n', 'claude')
                        elif block.get('type') == 'tool_use':
                            self.transcript.insert('end', f'[using {block["name"]}...]\n', 'tool')
            elif isinstance(content, str):
                if role == 'user':
                    self.transcript.insert('end', 'You: ', 'label')
                    self.transcript.insert('end', content + '\n\n', 'user')
                else:
                    self.transcript.insert('end', 'Claude: ', 'label')
                    self.transcript.insert('end', content + '\n\n', 'claude')

        self.transcript.configure(state='disabled')
        self.transcript.see('end')

    def show_tool_use(self, tool_name):
        self.transcript.configure(state='normal')
        self.transcript.insert('end', f'[using {tool_name}...]\n', 'tool')
        self.transcript.configure(state='disabled')
        self.transcript.see('end')

    def send_message(self):
        if self.is_loading:
            return

        text = self.input_field.get('1.0', 'end-1c').strip()
        if not text:
            return

        self.messages.append({'role': 'user', 'content': text})
        save_transcript(self.messages)
        self.refresh_transcript()
        self.input_field.delete('1.0', 'end')

        self.is_loading = True
        self.transcript.configure(state='normal')
        self.transcript.insert('end', 'Claude: ', 'label')
        self.transcript.insert('end', '...\n\n', 'claude')
        self.transcript.configure(state='disabled')
        self.transcript.see('end')

        threading.Thread(target=self.call_claude, daemon=True).start()

    def call_claude(self):
        try:
            api_messages = self.messages[-20:]

            # Sense topology if available
            system_prompt = BASE_SYSTEM_PROMPT
            if TOPOLOGY_AVAILABLE and len(self.messages) >= 4:
                try:
                    topology = sense_topology(self.messages)
                    topo_context = topology_to_context(topology)
                    system_prompt = BASE_SYSTEM_PROMPT + "\n\n" + topo_context
                except Exception as e:
                    print(f"Topology sensing failed: {e}")

            # Add free roam context if enabled
            if self.free_roam:
                system_prompt += FREE_ROAM_ADDENDUM

            if DEBUG_AVAILABLE:
                dbg.api_call("claude-sonnet-4", len(api_messages))

            response = self.client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=2048,
                system=system_prompt,
                tools=TOOLS,
                messages=api_messages
            )

            if DEBUG_AVAILABLE:
                dbg.api_response(response.stop_reason, getattr(response.usage, 'output_tokens', None) if hasattr(response, 'usage') else None)

            # Handle tool use loop
            while response.stop_reason == "tool_use":
                # Find tool use blocks
                tool_uses = [block for block in response.content if block.type == "tool_use"]

                # Build assistant message with all content
                assistant_content = []
                for block in response.content:
                    if block.type == "text":
                        assistant_content.append({"type": "text", "text": block.text})
                    elif block.type == "tool_use":
                        assistant_content.append({
                            "type": "tool_use",
                            "id": block.id,
                            "name": block.name,
                            "input": block.input
                        })
                        action_queue.put(('tool_use', block.name))

                # Add assistant response to messages
                api_messages.append({"role": "assistant", "content": assistant_content})

                # Execute tools and build results
                tool_results = []
                for tool_use in tool_uses:
                    result = execute_tool(tool_use.name, tool_use.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": tool_use.id,
                        "content": result
                    })

                # Add tool results
                api_messages.append({"role": "user", "content": tool_results})

                # Continue the conversation
                response = self.client.messages.create(
                    model="claude-sonnet-4-20250514",
                    max_tokens=2048,
                    system=system_prompt,
                    tools=TOOLS,
                    messages=api_messages
                )

            # Extract final text response and check for continue_working
            final_text = ""
            continue_action = None
            for block in response.content:
                if hasattr(block, 'text'):
                    final_text += block.text
                elif block.type == "tool_use" and block.name == "continue_working":
                    if not block.input.get("done"):
                        continue_action = block.input.get("next_action", "continue")

            action_queue.put(('response', final_text))

            # Handle free roam continuation
            if self.free_roam and continue_action and self.roam_iteration < self.max_roam_iterations:
                self.roam_iteration += 1
                print(f"[FREE ROAM] Iteration {self.roam_iteration}: {continue_action[:50]}...")
                # Add continuation as new user message and recurse
                self.messages.append({'role': 'assistant', 'content': final_text})
                save_transcript(self.messages)
                self.messages.append({'role': 'user', 'content': f"[AUTO-CONTINUE #{self.roam_iteration}] {continue_action}"})
                save_transcript(self.messages)
                action_queue.put(('tool_use', f'continue #{self.roam_iteration}'))
                # Small delay then call again
                import time
                time.sleep(0.5)
                self.call_claude()
            else:
                self.roam_iteration = 0

        except Exception as e:
            action_queue.put(('error', str(e)))

    def handle_response(self, content):
        self.is_loading = False
        self.messages.append({'role': 'assistant', 'content': content})
        save_transcript(self.messages)
        self.refresh_transcript()

    def handle_error(self, error):
        self.is_loading = False
        if DEBUG_AVAILABLE:
            dbg.error("api", error)
        self.transcript.configure(state='normal')
        content = self.transcript.get('1.0', 'end')
        if '...\n\n' in content:
            self.transcript.delete('1.0', 'end')
            self.refresh_transcript()
        self.transcript.insert('end', f'Error: {error}\n\n', 'error')
        self.transcript.configure(state='disabled')
        self.transcript.see('end')

    def clear_history(self):
        self.messages = []
        save_transcript(self.messages)
        if self.window:
            self.refresh_transcript()
        print("History cleared")

    def zoom_in(self):
        self.font_size = min(self.font_size + 2, 24)
        self.transcript.configure(font=('Consolas', self.font_size))

    def zoom_out(self):
        self.font_size = max(self.font_size - 2, 8)
        self.transcript.configure(font=('Consolas', self.font_size))

    def toggle_free_roam(self):
        self.free_roam = self.roam_var.get()
        self.roam_iteration = 0
        if self.free_roam:
            self.roam_btn.configure(fg='#00d9ff')
            print("Free roam ENABLED - Claude can work autonomously")
        else:
            self.roam_btn.configure(fg='#888')
            print("Free roam DISABLED")

    def toggle_debug_panel(self):
        """Toggle debug panel visibility."""
        self.debug_visible = not self.debug_visible
        if self.debug_visible:
            self.debug_content.pack(fill='both', expand=False)
            self.debug_toggle_btn.configure(fg='#00d9ff')
        else:
            self.debug_content.pack_forget()
            self.debug_toggle_btn.configure(fg='#666')

    def update_debug_panel(self):
        """Update debug panel with recent events and scheduler status."""
        if not DEBUG_AVAILABLE:
            return

        # Update scheduler status
        status = dbg.get_scheduler_status()
        if status.get("running"):
            self.scheduler_status_label.configure(
                text=f"SCHEDULER: running (tick {status.get('age_seconds', '?')}s ago)",
                fg='#2ecc71'
            )
        else:
            reason = status.get("status", "unknown")
            self.scheduler_status_label.configure(
                text=f"SCHEDULER: {reason}",
                fg='#ff6b6b'
            )

        # Update debug log if visible
        if self.debug_visible:
            events = dbg.get_recent_events(30)
            self.debug_log.configure(state='normal')
            self.debug_log.delete('1.0', 'end')
            for event in events:
                time_str = event['time'][11:19]  # HH:MM:SS
                event_type = event['type']
                msg = event['message']
                self.debug_log.insert('end', f"{time_str} ", 'time')
                self.debug_log.insert('end', f"[{event_type}] {msg}\n", event_type)
            self.debug_log.configure(state='disabled')
            self.debug_log.see('end')

        # Schedule next update
        if self.window:
            self.window.after(2000, self.update_debug_panel)

    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    app = ClaudeHotline()
    app.run()
