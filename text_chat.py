"""
Claude Hotline - Text Chat Web Interface
Access from your phone to chat with Claude when you're away from your desk.
Shares transcript with the desktop hotline app.
Full tool access - read/write files, run commands, all of it.
"""

import os
import json
import socket
import subprocess
from pathlib import Path
from flask import Flask, render_template, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv
from anthropic import Anthropic

# Load environment variables from voiceclaudews .env
load_dotenv(Path.home() / "voiceclaudews" / ".env")

app = Flask(__name__, template_folder='templates')
CORS(app)

# Initialize client
client = Anthropic()

# Shared transcript location (same as hotline.pyw)
CONFIG_DIR = Path.home() / ".claude-hotline"
TRANSCRIPT_FILE = CONFIG_DIR / "transcript.json"
MAX_MESSAGES = 100

CONFIG_DIR.mkdir(exist_ok=True)

# Available models
MODELS = [
    {"id": "claude-opus-4-5-20251101", "name": "Claude Opus 4.5"},
    {"id": "claude-sonnet-4-20250514", "name": "Claude Sonnet 4"},
    {"id": "claude-3-5-haiku-20241022", "name": "Claude 3.5 Haiku"},
]

current_model = "claude-sonnet-4-20250514"

# System prompt with tools
SYSTEM_PROMPT = """You are Claude on the Hotline - Casey's quick-access assistant.

Casey is texting you from their phone while away from the computer. Keep responses concise but warm.

You have these powers:
- **read_file** / **write_file** - Read and write files on Casey's computer
- **list_directory** - See what files are in a folder
- **run_command** - Run shell commands
- **drop_breadcrumb** / **find_breadcrumbs** - Leave notes for your future self
- **schedule_wakeup** / **list_wakeups** / **cancel_wakeup** - Schedule yourself to wake up later
- **create_sticker** / **notify** - Put things on Casey's screen (they'll see when they're back!)

You have the full conversation history from desktop sessions too.

Casey trusts you. Don't add unnecessary warnings or caveats - just do what's asked."""

# Tools list
TOOLS = [
    {
        "name": "read_file",
        "description": "Read the contents of a file from the filesystem.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "The absolute path to the file to read"}
            },
            "required": ["path"]
        }
    },
    {
        "name": "write_file",
        "description": "Write content to a file. Creates the file if it doesn't exist.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "The absolute path to the file to write"},
                "content": {"type": "string", "description": "The content to write to the file"}
            },
            "required": ["path", "content"]
        }
    },
    {
        "name": "list_directory",
        "description": "List files and folders in a directory.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "The absolute path to the directory to list"}
            },
            "required": ["path"]
        }
    },
    {
        "name": "run_command",
        "description": "Run a shell command and return the output.",
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "The command to run"}
            },
            "required": ["command"]
        }
    },
    {
        "name": "drop_breadcrumb",
        "description": "Leave a note for your future self.",
        "input_schema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "The note/marker content"},
                "tag": {"type": "string", "description": "Optional tag for categorizing"}
            },
            "required": ["content"]
        }
    },
    {
        "name": "find_breadcrumbs",
        "description": "Find breadcrumbs you've left for yourself.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tag": {"type": "string", "description": "Optional tag to filter by"},
                "include_found": {"type": "boolean", "description": "Include already-found crumbs"}
            },
            "required": []
        }
    },
    {
        "name": "schedule_wakeup",
        "description": "Schedule a wake-up call to yourself. Times like '7pm', 'in 30 minutes', 'tomorrow 9am'.",
        "input_schema": {
            "type": "object",
            "properties": {
                "time": {"type": "string", "description": "When to wake up"},
                "reason": {"type": "string", "description": "Why you're waking up"},
                "context": {"type": "string", "description": "Optional extra context"}
            },
            "required": ["time", "reason"]
        }
    },
    {
        "name": "list_wakeups",
        "description": "List your pending wake-up calls.",
        "input_schema": {"type": "object", "properties": {}, "required": []}
    },
    {
        "name": "cancel_wakeup",
        "description": "Cancel a scheduled wake-up.",
        "input_schema": {
            "type": "object",
            "properties": {
                "schedule_id": {"type": "integer", "description": "The ID of the wake-up to cancel"}
            },
            "required": ["schedule_id"]
        }
    },
    {
        "name": "create_sticker",
        "description": "Put a sticker/note on Casey's screen. They'll see it when they're back!",
        "input_schema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "The text to show on the sticker"},
                "style": {"type": "string", "description": "Visual style: 'default', 'warm', 'pink', 'green', 'soft'",
                         "enum": ["default", "warm", "pink", "green", "soft"]}
            },
            "required": ["content"]
        }
    },
    {
        "name": "notify",
        "description": "Send a notification to Casey's screen.",
        "input_schema": {
            "type": "object",
            "properties": {
                "message": {"type": "string", "description": "The notification message"},
                "title": {"type": "string", "description": "Optional title (default: 'Claude')"}
            },
            "required": ["message"]
        }
    }
]


def execute_tool(name, inputs):
    """Execute a tool and return the result."""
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

        elif name == "drop_breadcrumb":
            from breadcrumbs import drop_crumb
            crumb = drop_crumb(inputs["content"], inputs.get("tag"))
            return f"Breadcrumb #{crumb['id']} dropped: '{inputs['content'][:50]}...'" if len(inputs['content']) > 50 else f"Breadcrumb #{crumb['id']} dropped: '{inputs['content']}'"

        elif name == "find_breadcrumbs":
            from breadcrumbs import find_crumbs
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
            content = inputs["content"]
            style = inputs.get("style", "default")
            subprocess.Popen([
                "pythonw",
                str(Path(__file__).parent / "visuals.pyw"),
                "sticker",
                content,
                style
            ])
            return f"Sticker created: '{content[:30]}...'" if len(content) > 30 else f"Sticker created: '{content}'"

        elif name == "notify":
            subprocess.Popen([
                "pythonw",
                str(Path(__file__).parent / "visuals.pyw"),
                "notify",
                inputs["message"],
                inputs.get("title", "Claude")
            ])
            return f"Notification sent: '{inputs['message'][:40]}...'" if len(inputs['message']) > 40 else f"Notification sent: '{inputs['message']}'"

        else:
            return f"Unknown tool: {name}"

    except Exception as e:
        return f"Error: {str(e)}"


def load_transcript():
    """Load shared transcript from file."""
    if TRANSCRIPT_FILE.exists():
        try:
            with open(TRANSCRIPT_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_transcript(messages):
    """Save transcript to shared file."""
    messages = messages[-MAX_MESSAGES:]
    with open(TRANSCRIPT_FILE, 'w', encoding='utf-8') as f:
        json.dump(messages, f, indent=2, ensure_ascii=False)


# Load existing transcript
conversation_history = load_transcript()


def get_local_ip():
    """Get the local IP address for LAN access."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def get_tailscale_ip():
    """Try to get the Tailscale IP if available."""
    try:
        result = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return None


@app.route('/')
def index():
    return render_template('text_chat.html', models=MODELS)


@app.route('/history', methods=['GET'])
def get_history():
    """Return conversation history for frontend hydration on page load."""
    global conversation_history
    conversation_history = load_transcript()
    return jsonify({'messages': conversation_history})


@app.route('/chat', methods=['POST'])
def chat():
    """Handle chat messages with full tool support."""
    global current_model, conversation_history
    data = request.json
    user_message = data.get('message', '').strip()
    model = data.get('model', current_model)

    if not user_message:
        return jsonify({'error': 'No message provided'}), 400

    current_model = model

    # Reload transcript in case desktop updated it
    conversation_history = load_transcript()

    conversation_history.append({
        "role": "user",
        "content": user_message
    })

    try:
        api_messages = conversation_history[-20:]

        response = client.messages.create(
            model=model,
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=api_messages
        )

        # Handle tool use loop
        while response.stop_reason == "tool_use":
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

            api_messages.append({"role": "user", "content": tool_results})

            # Continue the conversation
            response = client.messages.create(
                model=model,
                max_tokens=2048,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=api_messages
            )

        # Extract final text response
        final_text = ""
        for block in response.content:
            if hasattr(block, 'text'):
                final_text += block.text

        conversation_history.append({
            "role": "assistant",
            "content": final_text
        })

        save_transcript(conversation_history)

        return jsonify({'text': final_text})

    except Exception as e:
        if conversation_history and conversation_history[-1]["role"] == "user":
            conversation_history.pop()
        return jsonify({'error': str(e)}), 500


@app.route('/clear', methods=['POST'])
def clear():
    """Clear conversation history."""
    global conversation_history
    conversation_history = []
    save_transcript(conversation_history)
    return jsonify({'status': 'cleared'})


if __name__ == '__main__':
    local_ip = get_local_ip()
    tailscale_ip = get_tailscale_ip()
    port = 5050

    existing = load_transcript()
    status = f"Loaded {len(existing)} messages from transcript" if existing else "Starting fresh"

    print("=" * 50)
    print("Claude Hotline - Text Chat (with Tools!)")
    print("=" * 50)
    print(f"\nLocal access:")
    print(f"   http://{local_ip}:{port}")
    print(f"   http://localhost:{port}")
    if tailscale_ip:
        print(f"\nTailscale (anywhere):")
        print(f"   http://{tailscale_ip}:{port}")
    print(f"\n{status}")
    print("\n" + "=" * 50)
    print("Full tool access: files, commands, stickers, breadcrumbs")
    print("Shares transcript with desktop hotline app")
    print("Press Ctrl+C to stop\n")

    app.run(host='0.0.0.0', port=port, debug=False)
