#!/usr/bin/env python3
"""Generate outline.md from seed + world + characters + mystery + craft."""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

from api_client import call_model, get_api_key_var

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

WRITER_MODEL = os.environ.get("AUTONOVEL_WRITER_MODEL", "claude-sonnet-4-6")
API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
API_BASE = os.environ.get("AUTONOVEL_API_BASE_URL", "https://api.anthropic.com")

seed = (BASE_DIR / "seed.txt").read_text()
world = (BASE_DIR / "world.md").read_text()
characters = (BASE_DIR / "characters.md").read_text()
mystery = (BASE_DIR / "MYSTERY.md").read_text()
craft = (BASE_DIR / "CRAFT.md").read_text()

# Voice Part 2 only
voice = (BASE_DIR / "voice.md").read_text()
voice_lines = voice.split('\n')
part2_start = next(i for i, l in enumerate(voice_lines) if 'Part 2' in l)
voice_part2 = '\n'.join(voice_lines[part2_start:])

prompt = f"""Build a complete chapter outline for this fantasy novel. Target: 22-26 chapters,
~80,000 words total (~3,000-4,000 words per chapter).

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
- **POV:** (always Gabriel, third-person limited)
- **Location:** Where in France (city, campaign trail, data center, free zone)
- **Save the Cat beat:** Which beat this chapter serves
- **% mark:** Where this falls in the novel
- **Emotional arc:** Starting emotion → ending emotion
- **Try-fail cycle:** Yes-but / No-and / No-but / Yes-and
- **Beats:** 3-5 specific scene beats that must happen
- **Plants:** Foreshadowing elements planted in this chapter
- **Payoffs:** Foreshadowing elements that pay off here
- **Character movement:** What changes for Gabriel (or other characters) by chapter's end
- **The lie:** How Gabriel's lie ("if I play by the system's rules, I can change it from inside") is
  reinforced or challenged in this chapter
- **~Word count target:** for pacing

## Foreshadowing Ledger

A table tracking every planted thread:
| Thread | Planted (Ch) | Reinforced (Ch) | Payoff (Ch) | Type |

Include at LEAST 15 threads. Types: object, dialogue, action, symbolic, structural.

KEY PLOT ARCHITECTURE (rough guide — adapt to story):

Act I (Ch 1-6ish): Establish the campaign, the illusion of democratic process,
Gabriel's awakening to the Diléviathan's influence. Plant the mystery early
(the distorted speech, the algorithms that predict his moves, the contact from
the underground). Catalyst: an event that proves the election is rigged.

Act II Part 1 (Ch 7-12ish): Gabriel investigates. Connects with the hackers
communards. He straddles two worlds: the campaign trail and the underground.
Midpoint: Gabriel makes a public move that can't be reversed — a speech or
action that marks him as a threat to the Diléviathan.

Act II Part 2 (Ch 13-18ish): The system strikes back. Gaslighting intensifies.
Gabriel's allies are picked off. The pressure on his personal life becomes
unbearable. All Is Lost: Gabriel hits rock bottom — his campaign in ruins,
his mind fractured by the cognitive assault.

Act III (Ch 19-24ish): Gabriel must choose: continue the farce of the election
or become the spark for something beyond it. The climax is not a battle but a
choice. The resolution shows the aftermath — the cost of resistance.

CONSTRAINTS:
- The climax must feel earned, not deus ex machina
- Gabriel's investigation should feel like a conspiracy thriller
- Real stakes: bad things must stay bad. Not everything resolves cleanly.
- The hackers communards must appear in person (not just as a concept)
- At least 3 chapters should be "quiet" -- character-focused, low-action, emotionally rich
- Vary the try-fail types: 60%+ should be "yes-but" or "no-and"
- The foreshadowing ledger must have plant-to-payoff distances of at least 3 chapters
"""

print("Calling writer model...", file=sys.stderr)
result = call_model(prompt, role="writer")
print(result)
