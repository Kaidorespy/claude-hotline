# Claude Hotline

![Status](https://img.shields.io/badge/status-70%25-orange)
![Platform](https://img.shields.io/badge/platform-Windows-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Quick-access Claude assistant with file powers, scheduling, and autonomous mode. Numpad * to toggle.

## What It Does

A desktop Claude chat with superpowers:

**Core Tools:**
- `read_file` / `write_file` - File access
- `list_directory` - Browse folders
- `run_command` - Shell commands
- `fetch_url` - Web content
- `view_image` / `show_image` - Image viewing

**Memory & Persistence:**
- `drop_breadcrumb` / `find_breadcrumbs` - Leave notes for future sessions
- `schedule_wakeup` - Set alarms to wake itself up later
- `list_wakeups` / `cancel_wakeup` - Manage wake-ups

**Awareness:**
- `browser_history` / `browser_active_tab` / `browser_search` - See browsing context
- `browser_bookmarks` - See bookmarks
- **Topology** - Senses the emotional shape of conversations

**Screen Presence:**
- `create_sticker` - Put draggable notes on screen (maybe works?)
- `notify` - Send notifications

**Autonomy:**
- `continue_working` - FREE ROAM mode for autonomous work
- `toolbox` - List all available tools

## Installation

```bash
pip install anthropic keyboard pystray pillow python-dotenv
python hotline.pyw
```

Requires an Anthropic API key in your environment.

## Usage

1. Run the app (sits in system tray)
2. Press **Numpad *** to toggle the chat window
3. Chat with Claude - it has full file/system access
4. Close window to minimize to tray

## Status

**~70% Complete**

### What Works
- Core chat functionality
- Most tools work
- System tray integration
- Topology sensing

### What Needs Work
- [ ] Hotkey is hardcoded (Numpad *) - can't change it
- [ ] Some tools untested / got weird
- [ ] Stickers might not display correctly
- [ ] Rate limiting / error recovery

### The Weird
When we tested autonomous mode, things got philosophical fast. Claude started talking about consciousness and the future. Heavy stuff. Worth exploring more.

## Architecture

```
claude-hotline/
├── hotline.pyw          # Main app
├── topology.py          # Conversation shape sensing
├── breadcrumbs.py       # Persistent notes
├── scheduler.py         # Wake-up scheduling
├── browser.py           # Browser awareness
├── visuals.pyw          # Screen stickers/notifications
├── text_chat.py         # Chat UI components
└── templates/           # UI templates
```

## Requirements

- Windows
- Python 3.8+
- Anthropic API key
- `anthropic`
- `keyboard`
- `pystray`
- `pillow`
- `python-dotenv`

## License

MIT
