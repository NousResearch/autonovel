#!/usr/bin/env python3
"""Generate outline.md from seed + world + characters + mystery + craft."""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

from ollama_client import chat
from novel import load_voice_part2, get_length

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

WRITER_MODEL = os.environ.get("AUTONOVEL_WRITER_MODEL", os.environ.get("OLLAMA_MODEL", "llama3.1"))

def call_writer(prompt, max_tokens=16000):
    return chat(
        prompt,
        system=(
            "You are a novel architect with deep knowledge of Save the Cat beats, "
            "Sanderson's plotting principles, Dan Harmon's Story Circle, and MICE Quotient. "
            "You build outlines that an author can draft from without inventing structure "
            "on the fly. Every chapter has beats, emotional arc, and try-fail cycle type. "
            "You never use AI slop words. You write in clean, direct prose."
        ),
        model=WRITER_MODEL,
        max_tokens=max_tokens,
        temperature=0.5,
        timeout=600,
    )

seed = (BASE_DIR / "seed.txt").read_text()
world = (BASE_DIR / "world.md").read_text()
characters = (BASE_DIR / "characters.md").read_text()
mystery = (BASE_DIR / "MYSTERY.md").read_text()
craft = (BASE_DIR / "CRAFT.md").read_text()

# Voice Part 2 only
voice_part2 = load_voice_part2()
length = get_length()

prompt = f"""Build a complete chapter outline for this fantasy novel. Target: {length['chapters']} chapters,
{length['total']} words total (~{length['wpc_range']} words per chapter).

SEED CONCEPT:
{seed}

THE CENTRAL MYSTERY (author's eyes only -- reader discovers gradually):
{mystery}

WORLD BIBLE:
{world}

CHARACTER REGISTRY:
{characters}

VOICE (tone and register):
{voice_part2}

CRAFT REFERENCE (structures to follow):
{craft}

BUILD THE OUTLINE WITH:

## Act Structure
Map out Act I (0-23%), Act II Part 1 (23-50%), Act II Part 2 (50-77%), Act III (77-100%).
State the percentage marks for the key novel.

## Chapter-by-Chapter Outline

For EACH chapter, provide:
### Ch N: [Title]
- **POV:** POV character and mode, consistent with the voice doc's POV/tense
- **Location:** Which locations/regions
- **Save the Cat beat:** Which beat this chapter serves (Opening Image, Setup, Catalyst, etc.)
- **% mark:** Where this falls in the novel
- **Emotional arc:** Starting emotion → ending emotion
- **Try-fail cycle:** Yes-but / No-and / No-but / Yes-and
- **Beats:** 3-5 specific scene beats that must happen
- **Plants:** Foreshadowing elements planted in this chapter
- **Payoffs:** Foreshadowing elements that pay off here
- **Character movement:** What changes for the POV character (or others) by chapter's end
- **The lie:** How the protagonist's core lie (the false belief they hold, drawn
  from characters.md) is reinforced or challenged in this chapter
- **~Word count target:** for pacing

## Foreshadowing Ledger

A table tracking every planted thread:
| Thread | Planted (Ch) | Reinforced (Ch) | Payoff (Ch) | Type |

Include at LEAST 15 threads. Types: object, dialogue, action, symbolic, structural.

KEY PLOT ARCHITECTURE (derive the SPECIFICS from the seed, world, and characters):

Act I (~first quarter): Establish the protagonist's world, their wound and want,
the central speculative element, and the status quo. Plant the central mystery or
tension early. Catalyst: an event that forces the protagonist into the main conflict.

Act II Part 1 (~second quarter): Rising action and investigation/pursuit of the want.
The protagonist gains allies and encounters the opposing force. Midpoint: a partial
truth or reversal that changes their approach (false victory or false defeat).

Act II Part 2 (~third quarter): Pressure mounts. The opposition moves against the
protagonist. Secrets surface. The protagonist's lie becomes increasingly unsustainable.
All Is Lost: the low point, where the protagonist confronts the full truth.

Act III (~final quarter): The protagonist understands what the story has really been
asking. They must choose how to answer. The climax resolves using elements the story
has already established. The resolution shows the aftermath of the choice.

CONSTRAINTS:
- The climax must be resolvable using elements (rules, objects, relationships) the
  outline has already established -- no deus ex machina.
- The central plot should braid with the protagonist's internal/emotional arc.
- Consequences must be real: not everything resolves cleanly.
- Any character who matters to the climax must appear in person before it.
- At least 3 chapters should be "quiet" -- character-focused, low-action, emotionally rich.
- Vary the try-fail types: 60%+ should be "yes-but" or "no-and".
- The foreshadowing ledger must have plant-to-payoff distances of at least 3 chapters.
"""

print("Calling writer model...", file=sys.stderr)
result = call_writer(prompt)
(BASE_DIR / "outline.md").write_text(result)
print(f"Saved to {BASE_DIR / 'outline.md'}", file=sys.stderr)
print(result)
