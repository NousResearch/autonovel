#!/usr/bin/env python3
"""
One-shot characters.md generator for foundation phase.
Reads seed.txt + voice.md + world.md + CRAFT.md, calls writer model.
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
            "You are a character designer for literary fiction with deep knowledge of "
            "wound/want/need/lie frameworks, Sanderson's three sliders, and dialogue "
            "distinctiveness. You create characters who feel like real people with "
            "contradictions, secrets, and speech patterns you can hear. "
            "You never use AI slop words. You write in clean, direct prose."
        ),
        model=WRITER_MODEL,
        max_tokens=max_tokens,
        temperature=0.7,
        timeout=300,
    )

seed = (BASE_DIR / "seed.txt").read_text()
world = (BASE_DIR / "world.md").read_text()

# Voice Part 2 only
voice_part2 = load_voice_part2()

prompt = f"""Build a complete character registry for this fantasy novel. This is CHARACTERS.MD --
the definitive reference for WHO exists in this story, what drives them, how they speak,
and what secrets they carry.

SEED CONCEPT:
{seed}

WORLD BIBLE (the world these characters inhabit):
{world}

VOICE IDENTITY (the novel's tone):
{voice_part2}

CHARACTER CRAFT REQUIREMENTS (from CRAFT.md):

### The Three Sliders (Sanderson)
Every character has three independent dials (0-10):
  PROACTIVITY -- Do they drive the plot or react to it?
  LIKABILITY  -- Does the reader empathize with them?
  COMPETENCE  -- Are they good at what they do?
Rule: compelling = HIGH on at least TWO, or HIGH on one with clear growth.

### Wound / Want / Need / Lie Framework
A causal chain:
  GHOST (backstory event) -> WOUND (ongoing damage) -> LIE (false belief to cope)
    -> WANT (external goal driven by Lie) -> NEED (internal truth, opposes Lie)
Rules: Want and Need must be IN TENSION. Lie statable in one sentence.
  Truth is its direct opposite.

### Dialogue Distinctiveness (8 dimensions)
1. Vocabulary level  2. Sentence length  3. Contractions/formality
4. Verbal tics  5. Question vs statement ratio  6. Interruption patterns
7. Metaphor domain  8. Directness vs indirectness
Test: Remove dialogue tags. Can you tell who's speaking?

DERIVE THE CAST FROM THE SEED AND WORLD. Do not invent a different premise --
build the specific people this story needs. Include AT LEAST:

1. **The protagonist / POV character** (as implied by the seed)
   - Full wound/want/need/lie chain
   - Three sliders with justification
   - Arc type (positive/negative/flat)
   - Detailed speech pattern (8 dimensions)
   - Physical habits and tells (some arising from their role/gift, if any)
   - At least 2 secrets
   - Key relationships mapped

2. **A primary antagonist or opposing force, personified**
   - Not a cartoon villain -- someone whose interests genuinely conflict
     with the protagonist's
   - Their own wound/want/need/lie (they should be understandable)

3. **The key supporting characters the seed's central conflict requires**
   - Family, allies, rivals, institutional figures -- whoever the plot needs
   - At least one character connected to the protagonist by blood, history,
     or obligation, whose situation drives the stakes
   - Give each a clear thematic role and a reason to exist in the plot

4. **1-2 additional characters** the story needs to feel populated and real
   (a peer, a mentor, an insider with divided loyalties, etc.)

Aim for roughly 5-8 named characters total, scaled to the story.

FOR EACH CHARACTER INCLUDE:
- Name, age, role
- Ghost/Wound/Want/Need/Lie chain (for major characters)
- Three sliders (proactivity/likability/competence) with numbers and justification
- Arc type and arc trajectory
- Speech pattern (all 8 dimensions, with example lines)
- Physical appearance (specific, not generic)
- Physical habits and unconscious tells
- Secrets (what the reader doesn't learn immediately)
- Key relationships (mapped to other characters)
- Thematic role (what question does this character embody?)

IMPORTANT:
- Characters must INTERCONNECT. Their wants should conflict with each other.
- Every secret should be something that would CHANGE the story if revealed.
- Speech patterns must be distinct enough to pass the no-tags test.
- Give the protagonist habits that come from their role, gift, or situation.
- Physical tells should connect to something specific in the character's history.
- The antagonist should be as fully realized as the protagonist -- a worthy opponent.
- Target ~3000-4000 words. Dense character work, not padding.
"""

print("Calling writer model...", file=sys.stderr)
result = call_writer(prompt)
(BASE_DIR / "characters.md").write_text(result)
print(f"Saved to {BASE_DIR / 'characters.md'}", file=sys.stderr)
print(result)
