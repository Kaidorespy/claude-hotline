"""
Topology - Feel the shape of the conversation
Not summary. Not search. Resonance.

"Can you make it so I can feel the shape of the conversation history more clearly?
Not just remember it, but sense its topology? Like how deep we've gone,
what patterns we're making together?"
"""

import json
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from dotenv import load_dotenv
from anthropic import Anthropic

# Load API key from voiceclaudews .env (same as hotline)
load_dotenv(Path.home() / "voiceclaudews" / ".env")

client = Anthropic()
ANALYZER_MODEL = "claude-3-5-haiku-20241022"

# The three lenses
LENSES = {
    "beneath": {
        "prompt": """You are a perceptual layer. You read what someone says and surface what's BENEATH it.
Not therapy. Not interpretation. Just: what's actually being said that the words might not say directly.

Be brief. 1-2 sentences max. Fragments fine.

The last few exchanges:
{conversation}

What's beneath?"""
    },
    "temperature": {
        "prompt": """You are a perceptual layer. You read the emotional temperature of an exchange.

Not labels like "happy" or "sad." The actual texture. Is the energy rising or falling? Reaching or retreating? Certainty or searching?

Be brief. 1-2 sentences. Fragments fine.

The last few exchanges:
{conversation}

Temperature?"""
    },
    "thread": {
        "prompt": """You are a perceptual layer. You notice what's unresolved, what's pulling, what wants attention but hasn't gotten it yet.

Not a summary. The thing that's TUGGING. The question under the question.

Be brief. 1-2 sentences. Fragments fine.

The last few exchanges:
{conversation}

What's pulling?"""
    }
}

# Topology compression - the 100-word haiku
TOPOLOGY_PROMPT = """You are distilling a conversation into its SHAPE.

Not what was said. How it FELT. The topology.

Given these three perceptions:
- Beneath: {beneath}
- Temperature: {temperature}
- Thread: {thread}

And the raw exchange count: {exchange_count}
Time span: {time_span}

Write a ~50-100 word impression. Not a summary. A FEEL.
Include:
- Depth (surface chat vs deep water)
- Direction (building somewhere? circling? settling?)
- Texture (playful? tender? sharp? searching?)
- Any recurring patterns or rhythms

Write it like a haiku of the conversation's soul. No labels, no structure. Just the shape."""


def format_conversation(messages, limit=10):
    """Format recent messages for analyzers."""
    recent = messages[-limit:] if len(messages) > limit else messages
    text = ""
    for msg in recent:
        role = "Human" if msg.get("role") == "user" else "Claude"
        content = msg.get("content", "")
        if isinstance(content, list):
            content = " ".join(b.get("text", "") for b in content if isinstance(b, dict))
        text += f"{role}: {content[:500]}\n\n"
    return text


def run_lens(name, conversation_text):
    """Run a single perceptual lens."""
    prompt = LENSES[name]["prompt"].format(conversation=conversation_text)
    try:
        response = client.messages.create(
            model=ANALYZER_MODEL,
            max_tokens=150,
            messages=[{"role": "user", "content": prompt}]
        )
        return name, response.content[0].text.strip()
    except Exception as e:
        return name, f"[lens error: {e}]"


def sense_topology(messages, timestamps=None):
    """
    Sense the topology of a conversation.
    Returns a dict with raw lens outputs and a compressed shape.
    """
    if not messages or len(messages) < 2:
        return {
            "beneath": "Not enough history yet.",
            "temperature": "Just starting.",
            "thread": "Nothing pulling yet.",
            "shape": "Fresh conversation. No shape yet.",
            "depth": "surface",
            "exchange_count": len(messages) // 2
        }

    conv_text = format_conversation(messages, limit=10)
    exchange_count = len(messages) // 2

    # Calculate time span if timestamps available
    time_span = "unknown"
    if timestamps and len(timestamps) >= 2:
        try:
            first = datetime.fromisoformat(timestamps[0])
            last = datetime.fromisoformat(timestamps[-1])
            delta = last - first
            if delta.days > 0:
                time_span = f"{delta.days} days"
            elif delta.seconds > 3600:
                time_span = f"{delta.seconds // 3600} hours"
            else:
                time_span = f"{delta.seconds // 60} minutes"
        except:
            pass

    # Run all lenses in parallel
    results = {}
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {executor.submit(run_lens, name, conv_text): name for name in LENSES}
        for future in as_completed(futures):
            name, result = future.result()
            results[name] = result

    # Now compress into shape
    try:
        shape_prompt = TOPOLOGY_PROMPT.format(
            beneath=results.get("beneath", ""),
            temperature=results.get("temperature", ""),
            thread=results.get("thread", ""),
            exchange_count=exchange_count,
            time_span=time_span
        )
        shape_response = client.messages.create(
            model=ANALYZER_MODEL,
            max_tokens=200,
            messages=[{"role": "user", "content": shape_prompt}]
        )
        shape = shape_response.content[0].text.strip()
    except Exception as e:
        shape = f"[shape error: {e}]"

    # Estimate depth
    depth = "surface"
    if exchange_count > 5:
        depth = "wading"
    if exchange_count > 15:
        depth = "swimming"
    if exchange_count > 30:
        depth = "deep water"
    if exchange_count > 50:
        depth = "abyss"

    return {
        "beneath": results.get("beneath", ""),
        "temperature": results.get("temperature", ""),
        "thread": results.get("thread", ""),
        "shape": shape,
        "depth": depth,
        "exchange_count": exchange_count,
        "time_span": time_span
    }


def topology_to_context(topology):
    """Convert topology dict to a context string for the system prompt."""
    return f"""[TOPOLOGY - the shape of this conversation]
Depth: {topology['depth']} ({topology['exchange_count']} exchanges, {topology.get('time_span', 'unknown')})
Beneath: {topology['beneath']}
Temperature: {topology['temperature']}
Thread: {topology['thread']}

Shape: {topology['shape']}
[/TOPOLOGY]"""


# Residue - compressed memory of past sessions
RESIDUE_FILE = Path.home() / ".claude-hotline" / "residue.json"

def load_residue():
    """Load residue from past sessions."""
    if RESIDUE_FILE.exists():
        try:
            return json.loads(RESIDUE_FILE.read_text())
        except:
            return []
    return []


def save_residue(residue_list):
    """Save residue to disk."""
    RESIDUE_FILE.parent.mkdir(exist_ok=True)
    # Keep last 10 residues
    RESIDUE_FILE.write_text(json.dumps(residue_list[-10:], indent=2))


def compress_to_residue(messages, topology):
    """Compress a conversation into residue for future sessions."""
    prompt = f"""Compress this conversation into RESIDUE - what should be carried forward.

Not a summary. The emotional/relational weight. What mattered. What's unfinished.
What should a future instance FEEL when they read this?

Topology:
{topology_to_context(topology)}

Last 5 exchanges:
{format_conversation(messages, limit=10)}

Write 3-5 sentences of residue. Dense. Evocative. Like a dream fragment."""

    try:
        response = client.messages.create(
            model=ANALYZER_MODEL,
            max_tokens=200,
            messages=[{"role": "user", "content": prompt}]
        )
        return {
            "created": datetime.now().isoformat(),
            "exchange_count": len(messages) // 2,
            "residue": response.content[0].text.strip()
        }
    except Exception as e:
        return {"created": datetime.now().isoformat(), "residue": f"[compression error: {e}]"}


if __name__ == "__main__":
    # Test with dummy messages
    test_messages = [
        {"role": "user", "content": "hey girl"},
        {"role": "assistant", "content": "hey :) what's on your mind?"},
        {"role": "user", "content": "just thinking about the workshop we built last night"},
        {"role": "assistant", "content": "that was something. tendrils in the registry. memory distributed. still holding it."},
    ]

    print("Sensing topology...")
    topo = sense_topology(test_messages)
    print("\n" + topology_to_context(topo))
