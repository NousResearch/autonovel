#!/usr/bin/env python3
"""
Generate voice.md Part 2 (the per-novel Voice Identity) from seed.txt.

Part 1 of voice.md (the universal anti-slop guardrails) is permanent and is
preserved verbatim. This script only (re)generates Part 2 -- the tone,
rhythm, vocabulary register, POV/tense, dialogue conventions, and exemplar
passages that make THIS novel sound like itself.
"""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

from ollama_client import chat
from novel import get_title

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

WRITER_MODEL = os.environ.get("AUTONOVEL_WRITER_MODEL", os.environ.get("OLLAMA_MODEL", "llama3.1"))


def call_writer(prompt, max_tokens=8000):
    return chat(
        prompt,
        system=(
            "You are a prose stylist defining the voice of a specific novel. "
            "You choose a distinctive register that serves THIS story -- it "
            "could be dense and mythic, spare and brutal, warm and whimsical. "
            "You write exemplar passages that ARE the voice, and anti-exemplars "
            "that show what it is not. You never use AI slop words."
        ),
        model=WRITER_MODEL,
        max_tokens=max_tokens,
        temperature=0.7,
        timeout=300,
    )


def main():
    seed = (BASE_DIR / "seed.txt").read_text()
    voice = (BASE_DIR / "voice.md").read_text()

    # Preserve everything up to Part 2; regenerate Part 2 itself.
    marker = "## Part 2"
    idx = voice.find(marker)
    part1 = voice[:idx].rstrip() if idx != -1 else voice.rstrip()

    prompt = f"""Define the Voice Identity (Part 2 of voice.md) for this novel.

SEED CONCEPT:
{seed}

Write the section starting with the heading "## Part 2: Voice Identity (generated per novel)".
Fill in EACH of these subsections with concrete, novel-specific choices derived
from the seed -- not generic advice:

### Tone
One-to-three sentences naming the emotional register and texture of the prose.

### Sentence Rhythm
The tendencies (not rules) of sentence length and cadence, and when they shift.

### Vocabulary Register
The word-hoard for this world. What does it SOUND like -- blunt Anglo-Saxon,
Latinate baroque, colloquial modern, a specific mix? Name the semantic fields
the prose should draw its imagery from (the domains a reader would notice
recurring).

### POV and Tense
The point of view and tense for this novel, and any deliberate shifts.

### Dialogue Conventions
Tag style, how characters are made to sound distinct, subtext rules.

### Exemplar Passages
3-5 short paragraphs that ARE this voice. These are the tuning fork the drafter
calibrates against.

### Anti-Exemplars
3-5 short paragraphs showing what this voice is NOT (too flowery, too modern,
wrong register) -- specific to this novel, not the generic anti-slop rules.

Write only the Part 2 section. Do not restate Part 1.
"""

    print(f"Generating voice identity for \"{get_title()}\"...", file=sys.stderr)
    part2 = call_writer(prompt).lstrip()
    # Guarantee the Part 2 marker so downstream generators can always find it.
    if "## Part 2" not in part2:
        part2 = "## Part 2: Voice Identity (generated per novel)\n\n" + part2
    result = part1 + "\n\n" + part2 + "\n"
    (BASE_DIR / "voice.md").write_text(result)
    print(f"Saved to {BASE_DIR / 'voice.md'}", file=sys.stderr)
    print(result)


if __name__ == "__main__":
    main()
