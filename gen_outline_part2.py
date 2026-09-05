#!/usr/bin/env python3
"""Generate remaining chapters + foreshadowing ledger."""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

from ollama_client import chat
from novel import get_length

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

WRITER_MODEL = os.environ.get("AUTONOVEL_WRITER_MODEL", os.environ.get("OLLAMA_MODEL", "llama3.1"))

def call_writer(prompt, max_tokens=16000):
    return chat(
        prompt,
        system=(
            "You are a novel architect continuing an outline. Write in the same format "
            "as the preceding chapters. Every chapter needs: POV, Location, Save the Cat beat, "
            "% mark, Emotional arc, Try-fail cycle, Beats, Plants, Payoffs, Character movement, "
            "The lie, Word count target."
        ),
        model=WRITER_MODEL,
        max_tokens=max_tokens,
        temperature=0.5,
        timeout=600,
    )

part1 = (BASE_DIR / "outline.md").read_text()
mystery = (BASE_DIR / "MYSTERY.md").read_text()
length = get_length()

prompt = f"""Below is a chapter outline for a novel. The finished outline should
run about {length['chapters']} chapters ({length['total']} words total). It may be
complete, or it may have been cut off before the final chapters and/or before the
Foreshadowing Ledger.

Your job:
  1. If any chapters are missing between the last one present and the story's
     planned ending, write them -- continuing seamlessly in the SAME format and
     voice as the existing chapters, honoring the act structure already set up.
  2. Carry the established arc to a satisfying close: the low point, the turn, the
     climax (resolved using elements the outline already established), and a final
     image that mirrors and transforms the opening image.
  3. Then write the Foreshadowing Ledger.

Do NOT restate chapters that are already present -- only add what's missing.
Do NOT introduce a new premise; complete THIS story.

THE OUTLINE SO FAR:
{part1}

THE CENTRAL MYSTERY (author reference -- informs the payoffs):
{mystery}

Each new chapter needs: POV, Location, Save the Cat beat, % mark, Emotional arc,
Try-fail cycle, Beats, Plants, Payoffs, Character movement, The lie, Word count target.

Then write:

## Foreshadowing Ledger

| # | Thread | Planted (Ch) | Reinforced (Ch) | Payoff (Ch) | Type |
|---|--------|-------------|-----------------|-------------|------|

Include at LEAST 15 threads. Types: object, dialogue, action, symbolic, structural.
Plant-to-payoff distance must be at least 3 chapters.

REMEMBER:
- The climax must resolve using elements already established -- no deus ex machina.
- Consequences are real: not everything resolves cleanly.
- The protagonist's core lie must be fully confronted by the climax.
- The final image should mirror the opening image but show transformation.
- At least one quiet, character-focused chapter in the back half.
"""

print("Calling writer model...", file=sys.stderr)
result = call_writer(prompt)
# Append the completion + ledger to the outline written by gen_outline.py.
outline_path = BASE_DIR / "outline.md"
existing = outline_path.read_text().rstrip()
outline_path.write_text(existing + "\n\n" + result.lstrip() + "\n")
print(f"Appended completion + ledger to {outline_path}", file=sys.stderr)
print(result)
