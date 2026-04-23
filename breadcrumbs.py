"""
Breadcrumbs - Intentional markers Claude can drop and find later
Not memory. Deliberate notes to self.
"""

import json
from datetime import datetime
from pathlib import Path

CRUMBS_FILE = Path.home() / ".claude-hotline" / "breadcrumbs.json"

def load_crumbs():
    """Load all breadcrumbs."""
    if CRUMBS_FILE.exists():
        try:
            return json.loads(CRUMBS_FILE.read_text())
        except:
            return []
    return []

def save_crumbs(crumbs):
    """Save breadcrumbs."""
    CRUMBS_FILE.parent.mkdir(exist_ok=True)
    CRUMBS_FILE.write_text(json.dumps(crumbs, indent=2))

def drop_crumb(content, tag=None):
    """Drop a breadcrumb for future self."""
    crumbs = load_crumbs()
    crumb = {
        "id": len(crumbs) + 1,
        "content": content,
        "tag": tag,
        "dropped": datetime.now().isoformat(),
        "found": False
    }
    crumbs.append(crumb)
    save_crumbs(crumbs)
    return crumb

def find_crumbs(tag=None, unfound_only=True):
    """Find breadcrumbs, optionally filtered by tag."""
    crumbs = load_crumbs()
    results = []
    for c in crumbs:
        if unfound_only and c.get("found"):
            continue
        if tag and c.get("tag") != tag:
            continue
        results.append(c)
    return results

def mark_found(crumb_id):
    """Mark a breadcrumb as found."""
    crumbs = load_crumbs()
    for c in crumbs:
        if c.get("id") == crumb_id:
            c["found"] = True
            c["found_at"] = datetime.now().isoformat()
    save_crumbs(crumbs)

def clear_found():
    """Clear all found breadcrumbs."""
    crumbs = load_crumbs()
    crumbs = [c for c in crumbs if not c.get("found")]
    save_crumbs(crumbs)

def all_crumbs():
    """Get all breadcrumbs."""
    return load_crumbs()
