#!/usr/bin/env python3
"""
One-shot world.md generator for foundation phase.
Reads seed.txt + voice.md, calls the writer model, outputs world.md content.
"""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

from ollama_client import chat
from novel import load_voice_part2

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

WRITER_MODEL = os.environ.get("AUTONOVEL_WRITER_MODEL", os.environ.get("OLLAMA_MODEL", "llama3.1"))

def call_writer(prompt, max_tokens=16000):
    return chat(
        prompt,
        system=(
            "You are a fantasy worldbuilder with deep knowledge of Sanderson's Laws, "
            "Le Guin's prose philosophy, and TTRPG-quality lore design. "
            "You write world bibles that are specific, interconnected, and imply depth "
            "beyond what's stated. You never use AI slop words (delve, tapestry, myriad, etc). "
            "You write in clean, direct prose. Every rule has a cost. Every cultural detail "
            "implies a history. Every location has a sensory signature."
        ),
        model=WRITER_MODEL,
        max_tokens=max_tokens,
        temperature=0.7,
        timeout=300,
    )

seed = (BASE_DIR / "seed.txt").read_text()
craft = (BASE_DIR / "CRAFT.md").read_text()

# Extract voice Part 2 only (the novel-specific voice)
voice_part2 = load_voice_part2()

prompt = f"""Build a complete world bible for this fantasy novel. This is the WORLD.MD file -- 
the definitive reference for everything that EXISTS in this world. A writer should be able 
to resolve any worldbuilding question from this document alone.

SEED CONCEPT:
{seed}

VOICE IDENTITY (the tone and register of this novel):
{voice_part2}

CRAFT REQUIREMENTS (from CRAFT.md -- follow these):
- Magic system needs HARD RULES with COSTS and LIMITATIONS per Sanderson's Second Law
- Limitations >= powers in narrative prominence
- Trace implications of magic through society, economy, law, religion
- At least 2-3 societal implications of magic explored in depth
- History must create PRESENT-DAY TENSIONS that drive the plot (not just backdrop)
- Geography must be specific and sensory (not generic fantasy)
- Iceberg principle: imply more than you state
- Interconnection: pulling one thread should move everything

STRUCTURE THE DOCUMENT WITH THESE SECTIONS:

## Cosmology & History
A timeline of major events. Focus on events that create PRESENT-DAY tensions.
Include the founding myth, key turning points, and recent events that matter to the plot.

## Magic System
### Hard Rules
The core speculative system from the seed, stated as specific, testable rules.
What it does, what binds or triggers it, what happens when the rules are broken.
Include COSTS and LIMITATIONS prominently.

### Soft Magic / Special Perception (if any)
Any less-systematized abilities or perceptions central characters have: what
is perceived, how it works, what it costs the perceiver specifically.
Mysterious but with consistent internal logic. Omit if the story has none.

### Societal Implications
How does the magic/speculative system shape: governance, commerce, education,
class structure, crime, family life, childhood, aging, disability?

## Geography
The primary setting's physical layout and districts/regions, with the specific
physical and sensory properties that define it. Neighboring places (at least
2-3). A sensory signature for each location.

## Factions & Politics
Who holds power, who wants it, who's being crushed by it.
At least 3-4 factions with opposing interests.

## Bestiary / Flora / Natural World
What's unique about the natural world in and around the primary setting?

## Cultural Details
Customs, taboos, festivals, food, clothing, coming-of-age rituals.
Things that make daily life feel SPECIFIC.

## Internal Consistency Rules
Hard constraints a writer must not violate. The governing physics/logic of
this world's core system. What's possible and what's not.

IMPORTANT:
- Be SPECIFIC. Not "the city has districts" but name them, describe them, 
  give them sensory signatures.
- Every rule should have a COST or LIMITATION stated alongside it.
- Include 2-3 facts per section that are unexplained, hinting at deeper systems 
  (iceberg depth).
- Facts should INTERCONNECT: the magic should shape the politics, the geography 
  should shape the culture, the history should explain current faction conflicts.
- Write in clean, direct prose. No AI slop. No "rich tapestry." No "delving."
- The world should feel grounded and LIVED-IN, not imagined. Think: what does 
  breakfast smell like? What do children play? How do old people complain?
- Target ~3000-4000 words. Dense, not padded.
"""

print("Calling writer model...", file=sys.stderr)
result = call_writer(prompt)
(BASE_DIR / "world.md").write_text(result)
print(f"Saved to {BASE_DIR / 'world.md'}", file=sys.stderr)
print(result)
