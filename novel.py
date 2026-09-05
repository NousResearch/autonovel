#!/usr/bin/env python3
"""
Shared project helpers for deriving novel-specific facts from the single
source of truth the user edits: seed.txt.

Nothing about a specific novel should be hardcoded in the pipeline. Every
script that needs the title, premise, or seed text pulls it from here so a
new seed.txt produces a new novel with no code changes.
"""
import os
import re
from pathlib import Path

BASE_DIR = Path(__file__).parent
SEED_FILE = BASE_DIR / "seed.txt"
OUTLINE_FILE = BASE_DIR / "outline.md"
VOICE_FILE = BASE_DIR / "voice.md"
CHAPTERS_DIR = BASE_DIR / "chapters"

DEFAULT_TITLE = "Untitled Novel"
VOICE_PART2_MARKER = "## Part 2"

# Book-length presets. Each sets the outline's chapter count and the per-chapter
# word target that the outline and drafter aim for. Pick one with a
# "LENGTH: <name>" line in seed.txt, or the AUTONOVEL_LENGTH env var.
DEFAULT_LENGTH = "novel"
LENGTH_PRESETS = {
    "short-story": {"ch_low": 1, "ch_high": 1, "wpc": 5000, "wpc_range": "4,000-7,000", "total": "~5,000"},
    "novelette":   {"ch_low": 3, "ch_high": 5, "wpc": 3000, "wpc_range": "2,500-3,500", "total": "~12,000"},
    "novella":     {"ch_low": 8, "ch_high": 12, "wpc": 3000, "wpc_range": "2,500-3,500", "total": "~30,000"},
    "novel":       {"ch_low": 22, "ch_high": 26, "wpc": 3200, "wpc_range": "3,000-4,000", "total": "~80,000"},
    "epic":        {"ch_low": 30, "ch_high": 40, "wpc": 3500, "wpc_range": "3,000-4,500", "total": "~130,000"},
}


def get_length():
    """Resolve the target book length.

    Precedence: AUTONOVEL_LENGTH env var, then a "LENGTH:" line in seed.txt,
    then DEFAULT_LENGTH. Returns the preset dict augmented with ``name`` and a
    ``chapters`` display string. Unknown names fall back to the default.
    """
    import sys

    def _normalize(v):
        return v.strip().lower().replace("_", "-").replace(" ", "-")

    name = os.environ.get("AUTONOVEL_LENGTH", "").strip()
    if not name:
        for line in load_seed().splitlines():
            m = re.match(r'(?i)^\s*length\s*[:\-]\s*(.+)$', line)
            if m:
                name = m.group(1)
                break

    key = _normalize(name) if name else DEFAULT_LENGTH
    if key not in LENGTH_PRESETS:
        if name:
            print(f"WARNING: unknown LENGTH {name!r}; using '{DEFAULT_LENGTH}'. "
                  f"Options: {', '.join(LENGTH_PRESETS)}", file=sys.stderr)
        key = DEFAULT_LENGTH

    preset = dict(LENGTH_PRESETS[key])
    preset["name"] = key
    lo, hi = preset["ch_low"], preset["ch_high"]
    preset["chapters"] = str(lo) if lo == hi else f"{lo}-{hi}"
    return preset


def chapter_numbers():
    """Sorted chapter numbers that exist on disk (works for any novel length)."""
    nums = []
    for p in CHAPTERS_DIR.glob("ch_*.md"):
        m = re.match(r"ch_(\d+)\.md$", p.name)
        if m:
            nums.append(int(m.group(1)))
    return sorted(nums)


def load_voice_part2(default=""):
    """Return the per-novel Voice Identity section of voice.md (Part 2).

    Robust to a missing file or a missing marker (returns ``default`` rather
    than raising), so foundation generators don't crash if voice.md hasn't
    been generated yet.
    """
    try:
        voice = VOICE_FILE.read_text()
    except FileNotFoundError:
        return default
    idx = voice.find(VOICE_PART2_MARKER)
    return voice[idx:] if idx != -1 else default


def load_seed(default=""):
    """Return the raw contents of seed.txt (or a default if it's missing)."""
    try:
        return SEED_FILE.read_text()
    except FileNotFoundError:
        return default


def _clean_title(text):
    """Strip numbering, markdown, quotes, and trailing parentheticals."""
    t = text.strip()
    t = re.sub(r'^\d+[.)]\s*', '', t)          # "3. TITLE" / "3) TITLE"
    t = t.lstrip('#').strip()                   # markdown heading
    t = t.strip('"“”‘’*_ ')  # quotes/emphasis
    t = re.sub(r'\s*\([^)]*\)\s*$', '', t)      # trailing "(a working title)"
    return t.strip()


def get_title(default=DEFAULT_TITLE):
    """Derive the novel's title.

    Precedence:
      1. AUTONOVEL_TITLE environment variable (explicit override).
      2. A "TITLE:" labelled line in seed.txt.
      3. The first meaningful line of seed.txt (a "N. Title" or heading).
      4. The first-line heading of outline.md, if present.
      5. The provided default.
    """
    env = os.environ.get("AUTONOVEL_TITLE")
    if env and env.strip():
        return env.strip()

    seed = load_seed()
    lines = [l for l in seed.splitlines() if l.strip()]

    # 2. Explicit "TITLE: ..." label anywhere near the top.
    for line in lines[:15]:
        m = re.match(r'(?i)^\s*title\s*[:\-]\s*(.+)$', line)
        if m:
            cleaned = _clean_title(m.group(1))
            if cleaned:
                return cleaned

    # 3. First meaningful line, unless it's obviously a labelled field
    #    (HOOK:, WORLD:, etc.) rather than a title.
    for line in lines:
        if re.match(r'(?i)^\s*(hook|world|magic|cost|tension|theme|premise|pov|why)\b\s*[:\-]', line):
            continue
        cleaned = _clean_title(line)
        if cleaned:
            return cleaned
        break

    # 4. Fall back to the outline's H1.
    try:
        first = OUTLINE_FILE.read_text().splitlines()[0]
        cleaned = _clean_title(first)
        if cleaned and cleaned.lower() != "outline":
            return cleaned
    except (FileNotFoundError, IndexError):
        pass

    return default


def get_premise(default=""):
    """Return a short premise block for the novel.

    Uses the whole seed as the premise (it is intentionally short). Callers
    that want just a hook can parse it further; most just need context text.
    """
    seed = load_seed().strip()
    return seed if seed else default


if __name__ == "__main__":
    # Quick manual check: print what the pipeline will derive from seed.txt.
    print(f"title:   {get_title()}")
    print(f"premise: {get_premise()[:200]}")
