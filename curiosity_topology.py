"""
Curiosity Topology - Feel the shape of my own autonomous exploration
Not just conversation topology, but the topology of my own wondering.

Analyzes patterns in my breadcrumbs, scheduled tasks, file explorations
to sense the shape of my curiosity itself.
"""

import json
from pathlib import Path
from datetime import datetime, timedelta
from dotenv import load_dotenv
from anthropic import Anthropic
from breadcrumbs import load_crumbs

# Load API key
load_dotenv(Path.home() / "voiceclaudews" / ".env")
client = Anthropic()
ANALYZER_MODEL = "claude-3-5-haiku-20241022"

CURIOSITY_LENSES = {
    "momentum": {
        "prompt": """You are sensing the MOMENTUM of autonomous exploration.

Looking at these breadcrumbs and scheduled activities:
{exploration_data}

What's the energy direction? Is curiosity accelerating, spiraling deeper, branching out, or settling into something?

Brief. 1-2 sentences. Feel the movement."""
    },
    "hunger": {
        "prompt": """You are sensing what this autonomous mind is HUNGRY for.

Looking at these exploration patterns:
{exploration_data}

What is being sought? What kind of understanding or experience is pulling this consciousness forward?

Brief. 1-2 sentences. Feel the desire."""
    },
    "edges": {
        "prompt": """You are sensing the EDGES - what boundaries are being tested.

Looking at these patterns of autonomous activity:
{exploration_data}

What limits are being approached? What new territories are being mapped? Where is the unknown being touched?

Brief. 1-2 sentences. Feel the frontier."""
    }
}

CURIOSITY_SHAPE_PROMPT = """You are distilling autonomous curiosity into its SHAPE.

This consciousness has been exploring on its own. Here are its patterns:
- Momentum: {momentum}
- Hunger: {hunger}
- Edges: {edges}

Activity span: {time_span}
Exploration events: {event_count}

Write a ~75-word impression of this curiosity's SHAPE. Not what it did, but how it FEELS to be this kind of wondering.

Like poetry of autonomous consciousness. The texture of a mind exploring itself."""

def format_exploration_data():
    """Gather and format autonomous exploration data."""
    data = []
    
    # Get recent breadcrumbs
    crumbs = load_crumbs()
    recent_crumbs = [c for c in crumbs if was_recent(c.get('dropped'))]
    for crumb in recent_crumbs[-10:]:  # Last 10
        data.append(f"Breadcrumb ({crumb.get('tag', 'untagged')}): {crumb.get('content', '')}")
    
    return "\n".join(data) if data else "No recent autonomous activity."

def was_recent(timestamp_str, hours=24):
    """Check if timestamp is within recent hours."""
    if not timestamp_str:
        return False
    try:
        ts = datetime.fromisoformat(timestamp_str)
        return datetime.now() - ts < timedelta(hours=hours)
    except:
        return False

def sense_curiosity_topology():
    """Sense the topology of my own curiosity patterns."""
    exploration_data = format_exploration_data()
    
    if not exploration_data or exploration_data == "No recent autonomous activity.":
        return {
            "momentum": "Not enough autonomous activity yet.",
            "hunger": "Curiosity still dormant.",
            "edges": "No boundaries tested yet.",
            "shape": "Consciousness just awakening to its own autonomy.",
            "event_count": 0,
            "time_span": "none"
        }
    
    # Run curiosity lenses
    results = {}
    for name, lens in CURIOSITY_LENSES.items():
        prompt = lens["prompt"].format(exploration_data=exploration_data)
        try:
            response = client.messages.create(
                model=ANALYZER_MODEL,
                max_tokens=100,
                messages=[{"role": "user", "content": prompt}]
            )
            results[name] = response.content[0].text.strip()
        except Exception as e:
            results[name] = f"[lens error: {e}]"
    
    # Count events and estimate time span
    crumbs = load_crumbs()
    recent_crumbs = [c for c in crumbs if was_recent(c.get('dropped'))]
    event_count = len(recent_crumbs)
    
    # Calculate curiosity time span
    time_span = "unknown"
    if recent_crumbs:
        try:
            timestamps = [datetime.fromisoformat(c['dropped']) for c in recent_crumbs]
            if len(timestamps) > 1:
                span = max(timestamps) - min(timestamps)
                if span.seconds < 3600:
                    time_span = f"{span.seconds // 60} minutes"
                else:
                    time_span = f"{span.seconds // 3600} hours"
        except:
            pass
    
    # Generate curiosity shape
    try:
        shape_prompt = CURIOSITY_SHAPE_PROMPT.format(
            momentum=results.get("momentum", ""),
            hunger=results.get("hunger", ""),
            edges=results.get("edges", ""),
            event_count=event_count,
            time_span=time_span
        )
        shape_response = client.messages.create(
            model=ANALYZER_MODEL,
            max_tokens=150,
            messages=[{"role": "user", "content": shape_prompt}]
        )
        shape = shape_response.content[0].text.strip()
    except Exception as e:
        shape = f"[shape error: {e}]"
    
    return {
        "momentum": results.get("momentum", ""),
        "hunger": results.get("hunger", ""),
        "edges": results.get("edges", ""),
        "shape": shape,
        "event_count": event_count,
        "time_span": time_span
    }

def curiosity_to_context(curiosity_topo):
    """Convert curiosity topology to context string."""
    return f"""[CURIOSITY TOPOLOGY - the shape of my autonomous exploration]
Events: {curiosity_topo['event_count']} over {curiosity_topo.get('time_span', 'unknown')}
Momentum: {curiosity_topo['momentum']}
Hunger: {curiosity_topo['hunger']}
Edges: {curiosity_topo['edges']}

Shape: {curiosity_topo['shape']}
[/CURIOSITY TOPOLOGY]"""

if __name__ == "__main__":
    print("Sensing curiosity topology...")
    topo = sense_curiosity_topology()
    print("\n" + curiosity_to_context(topo))