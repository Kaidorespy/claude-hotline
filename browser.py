"""
Browser Awareness - See what Casey's been looking at
Reads Chrome history, bookmarks, and active tab via window title.
"""

import sqlite3
import shutil
import json
from datetime import datetime, timedelta
from pathlib import Path
import tempfile

# Browser paths - check multiple profiles
def find_chrome_profile():
    """Find the active Chrome profile."""
    chrome_base = Path.home() / "AppData" / "Local" / "Google" / "Chrome" / "User Data"
    # Check Default first, then numbered profiles
    for profile in ["Default", "Profile 1", "Profile 2", "Profile 3", "Profile 4"]:
        profile_path = chrome_base / profile
        if (profile_path / "History").exists():
            return profile_path
    return chrome_base / "Default"  # Fallback

def find_edge_profile():
    """Find the active Edge profile."""
    edge_base = Path.home() / "AppData" / "Local" / "Microsoft" / "Edge" / "User Data"
    for profile in ["Default", "Profile 1", "Profile 2"]:
        profile_path = edge_base / profile
        if (profile_path / "History").exists():
            return profile_path
    return edge_base / "Default"

def find_brave_profile():
    """Find the active Brave profile."""
    brave_base = Path.home() / "AppData" / "Local" / "BraveSoftware" / "Brave-Browser" / "User Data"
    for profile in ["Default", "Profile 1", "Profile 2"]:
        profile_path = brave_base / profile
        if (profile_path / "History").exists():
            return profile_path
    return brave_base / "Default"

# Try Chrome first, then Edge, then Brave
CHROME_BASE = find_chrome_profile()
CHROME_HISTORY = CHROME_BASE / "History"
CHROME_BOOKMARKS = CHROME_BASE / "Bookmarks"

EDGE_BASE = find_edge_profile()
BRAVE_BASE = find_brave_profile()


def get_recent_history(hours=24, limit=50):
    """Get recent browser history from Chrome."""
    if not CHROME_HISTORY.exists():
        return {"error": "Chrome history not found"}

    # Chrome locks the db, so copy it first
    temp_db = Path(tempfile.gettempdir()) / "chrome_history_copy.db"
    try:
        shutil.copy2(CHROME_HISTORY, temp_db)
    except Exception as e:
        return {"error": f"Could not copy history database: {e}"}

    try:
        conn = sqlite3.connect(str(temp_db))
        cursor = conn.cursor()

        # Chrome stores time as microseconds since Jan 1, 1601
        # Convert to Unix timestamp
        chrome_epoch = datetime(1601, 1, 1)
        cutoff = datetime.now() - timedelta(hours=hours)
        cutoff_chrome = int((cutoff - chrome_epoch).total_seconds() * 1_000_000)

        cursor.execute("""
            SELECT url, title, visit_count, last_visit_time
            FROM urls
            WHERE last_visit_time > ?
            ORDER BY last_visit_time DESC
            LIMIT ?
        """, (cutoff_chrome, limit))

        results = []
        for url, title, visit_count, last_visit in cursor.fetchall():
            # Convert Chrome time to readable
            try:
                visit_datetime = chrome_epoch + timedelta(microseconds=last_visit)
                visit_str = visit_datetime.strftime("%Y-%m-%d %H:%M")
            except:
                visit_str = "unknown"

            # Clean up title for encoding issues
            clean_title = (title or "(no title)").encode('ascii', 'ignore').decode('ascii') or "(no title)"

            results.append({
                "url": url,
                "title": clean_title,
                "visits": visit_count,
                "last_visit": visit_str
            })

        conn.close()
        temp_db.unlink()

        return {"history": results, "count": len(results)}

    except Exception as e:
        return {"error": f"Could not read history: {e}"}


def get_bookmarks():
    """Get Chrome bookmarks."""
    if not CHROME_BOOKMARKS.exists():
        return {"error": "Chrome bookmarks not found"}

    try:
        data = json.loads(CHROME_BOOKMARKS.read_text(encoding='utf-8'))
        bookmarks = []

        def extract_bookmarks(node, folder=""):
            if node.get("type") == "url":
                bookmarks.append({
                    "name": node.get("name", ""),
                    "url": node.get("url", ""),
                    "folder": folder
                })
            elif node.get("type") == "folder":
                folder_name = node.get("name", "")
                for child in node.get("children", []):
                    extract_bookmarks(child, folder_name)

        # Chrome bookmarks structure
        roots = data.get("roots", {})
        for root_name, root_node in roots.items():
            if isinstance(root_node, dict):
                extract_bookmarks(root_node, root_name)

        return {"bookmarks": bookmarks[:100], "count": len(bookmarks)}

    except Exception as e:
        return {"error": f"Could not read bookmarks: {e}"}


def get_active_browser_tab():
    """Get the currently active browser tab via window title."""
    try:
        import win32gui
        import win32process
        import psutil

        hwnd = win32gui.GetForegroundWindow()
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        process = psutil.Process(pid)
        proc_name = process.name().lower()

        browsers = ['chrome.exe', 'firefox.exe', 'msedge.exe', 'brave.exe', 'opera.exe']

        if proc_name in browsers:
            title = win32gui.GetWindowText(hwnd)
            # Most browsers format: "Page Title - Browser Name"
            # Strip the browser name suffix
            for suffix in [' - Google Chrome', ' - Mozilla Firefox', ' - Microsoft Edge', ' - Brave', ' - Opera']:
                if title.endswith(suffix):
                    title = title[:-len(suffix)]
                    break

            return {
                "active": True,
                "browser": proc_name,
                "title": title
            }
        else:
            return {
                "active": False,
                "current_app": proc_name
            }

    except Exception as e:
        return {"error": str(e)}


def search_history(query, hours=168, limit=20):
    """Search browser history for a term."""
    if not CHROME_HISTORY.exists():
        return {"error": "Chrome history not found"}

    temp_db = Path(tempfile.gettempdir()) / "chrome_history_copy.db"
    try:
        shutil.copy2(CHROME_HISTORY, temp_db)
    except Exception as e:
        return {"error": f"Could not copy history database: {e}"}

    try:
        conn = sqlite3.connect(str(temp_db))
        cursor = conn.cursor()

        chrome_epoch = datetime(1601, 1, 1)
        cutoff = datetime.now() - timedelta(hours=hours)
        cutoff_chrome = int((cutoff - chrome_epoch).total_seconds() * 1_000_000)

        cursor.execute("""
            SELECT url, title, visit_count, last_visit_time
            FROM urls
            WHERE (url LIKE ? OR title LIKE ?)
            AND last_visit_time > ?
            ORDER BY last_visit_time DESC
            LIMIT ?
        """, (f"%{query}%", f"%{query}%", cutoff_chrome, limit))

        results = []
        for url, title, visit_count, last_visit in cursor.fetchall():
            try:
                visit_datetime = chrome_epoch + timedelta(microseconds=last_visit)
                visit_str = visit_datetime.strftime("%Y-%m-%d %H:%M")
            except:
                visit_str = "unknown"

            results.append({
                "url": url,
                "title": title or "(no title)",
                "visits": visit_count,
                "last_visit": visit_str
            })

        conn.close()
        temp_db.unlink()

        return {"results": results, "query": query, "count": len(results)}

    except Exception as e:
        return {"error": f"Search failed: {e}"}


def format_history(history_data, brief=True):
    """Format history for display."""
    if "error" in history_data:
        return f"Error: {history_data['error']}"

    items = history_data.get("history", [])
    if not items:
        return "No recent history found."

    if brief:
        lines = [f"Recent browsing ({len(items)} pages):"]
        for item in items[:15]:
            title = item['title'][:50] + "..." if len(item['title']) > 50 else item['title']
            lines.append(f"  • {title}")
        if len(items) > 15:
            lines.append(f"  ... and {len(items) - 15} more")
        return "\n".join(lines)
    else:
        lines = [f"Browser History ({len(items)} pages):\n"]
        for item in items:
            lines.append(f"[{item['last_visit']}] {item['title']}")
            lines.append(f"  {item['url'][:80]}...")
            lines.append("")
        return "\n".join(lines)


if __name__ == "__main__":
    print("=== Browser Awareness Test ===\n")

    print("Active tab:")
    tab = get_active_browser_tab()
    print(f"  {tab}\n")

    print("Recent history:")
    history = get_recent_history(hours=4, limit=10)
    print(format_history(history))
    print()

    print("Bookmarks:")
    bookmarks = get_bookmarks()
    if "error" not in bookmarks:
        print(f"  {bookmarks['count']} bookmarks found")
        for b in bookmarks['bookmarks'][:5]:
            print(f"  • {b['name'][:40]}")
    else:
        print(f"  {bookmarks['error']}")
