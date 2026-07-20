#!/usr/bin/env python3
"""
One-shot world.md generator for foundation phase.
Reads seed.txt + voice.md, calls the writer model, outputs world.md content.
"""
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
voice = (BASE_DIR / "voice.md").read_text()
craft = (BASE_DIR / "CRAFT.md").read_text()

# Extract voice Part 2 only (the novel-specific voice)
voice_lines = voice.split('\n')
part2_start = next(i for i, l in enumerate(voice_lines) if 'Part 2' in l)
voice_part2 = '\n'.join(voice_lines[part2_start:])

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

## Historical Context & The Rise of the Diléviathan
A timeline from ~2015 to 2027 showing the gradual fusion of state power and Big Tech.
Focus on events that create PRESENT-DAY tensions: surveillance laws, social credit experiments,
platform capture of democratic processes, the hollowing out of institutions.
Include the key turning point where France crossed the line.

## The Diléviathan: Structure & Architecture
How the system actually works:
- The fusion of state authority with algorithmic governance
- Key institutions and their real function (not their stated function)
- The chain of control: who owns what, who reports to whom
- The feedback loops: how data collection → behavior modification → consent manufacturing
- Weaknesses: what the system can't see, what it can't control

## Fascisme Simulacre: The Political Operating System
How the illusion of democracy is maintained:
- The scripting of elections: how outcomes are pre-determined
- The management of political discourse: what can and can't be said
- The role of media as an interface layer between population and power
- The gaslighting infrastructure: real-time narrative correction
- Cognitive saturation: how attention is weaponized

## Geography of Control
France 2027 — not just physical but informational geography:
- Urban centers vs. rural zones: different regimes of control
- The "archipels libres": where dissidents hide, how they survive
- The data layer: how territories are classified by surveillance density
- Key locations: campaign trail, party headquarters, data centers,
  underground networks, the "dead zones"

## Factions & Power Structures
Who holds power, who wants it, who's being crushed by it.
At least 4-5 factions with opposing interests:
- The formal political system (all parties — complicit to varying degrees)
- The tech cartel (platform companies, data brokers, AI labs)
- The security state (DGSE, DGSI, police — divided loyalties)
- The resistance (hackers communards, free zones)
- The population (fragmented, exhausted, manipulated)

## Technology & Control Mechanisms
The specific systems of control:
- Social credit / trust scoring
- Real-time sentiment manipulation algorithms
- Predictive policing of political activity
- Information quarantine zones
- "Feature" state: what services the Diléviathan provides, what it withholds

## Daily Life Under the System
What does it FEEL like to live in this France?
- The texture of everyday life: friction points, workarounds, compliance costs
- Customs of resistance: small acts, quiet sabotage, coded communication
- What people talk about; what they don't talk about
- The sensory signatures of control: what you see, hear, smell in different zones
- Class divisions: who benefits, who is crushed, who is invisible

## Cultural Details
Media, art, education, family life under cognitive totalitarianism:
- What entertainment looks like when attention is a battlefield
- How relationships form when trust is monitored
- Education as indoctrination vs. education as resistance
- The language of power: euphemisms, newspeak, forbidden words
- Subcultures: gaming communities holding encrypted debates, 
  book clubs that are actually strategy cells

## Internal Consistency Rules
Hard constraints the writer must not violate:
- What the Diléviathan CAN do (with evidence from existing tech)
- What it CANNOT do (technical limits, human limits, blind spots)
- Rules of data, surveillance, algorithmic control
- The physics of the information world

IMPORTANT:
- Be SPECIFIC. Not "the government surveils" but how, through which
  legal mechanisms, with what technical infrastructure.
- Every control mechanism should have a LIMITATION or WORKAROUND stated
  alongside it (the system is powerful but not omniscient).
- Include 2-3 facts per section that are unexplained, hinting at deeper
  systems (iceberg depth: what does the Diléviathan REALLY want?).
- Facts should INTERCONNECT: the tech should shape the politics, the
  surveillance should shape daily behavior, the history should explain
  who trusts whom and why.
- Write in clean, direct prose. Think Naomi Klein meets Don DeLillo.
  No AI slop. No "rich tapestry." No "delving."
- The world should feel lived-in and SPECIFIC. What does a campaign
  rally feel like vs. a data center control room vs. a free zone?
- Target ~3000-4000 words. Dense, not padded.
"""

print("Calling writer model...", file=sys.stderr)
result = call_model(prompt, role="writer")
print(result)
