#!/usr/bin/env python3
"""
Build a condensed arc summary for full-novel evaluation.
Works with DeepSeek. Reuses existing chapter files (ch_0*_fr.md).
"""
import os, re, json, subprocess, glob
from pathlib import Path

BASE_DIR = Path(__file__).parent
CHAPTERS_DIR = BASE_DIR / "chapters"
out_path = BASE_DIR / "arc_summary.md"

# Collect chapters in order
chapter_files = sorted(glob.glob(str(CHAPTERS_DIR / "ch_0*_fr.md")) +
                       glob.glob(str(CHAPTERS_DIR / "ch_010_fr.md")) +
                       glob.glob(str(CHAPTERS_DIR / "ch_0*_fr.md")))
# Deduplicate and sort properly
chapters = {}
for f in chapter_files:
    m = re.search(r'ch_(\d+)_fr\.md', f)
    if m:
        chapters[int(m.group(1))] = Path(f)

# Extract title from first chapter
first_ch = list(chapters.values())[0].read_text()
title_match = re.search(r'# (.+)', first_ch)
novel_title = title_match.group(1) if title_match else "Untitled Novel"

total_wc = 0
entries = []

for num in sorted(chapters):
    text = chapters[num].read_text()
    words = text.split()
    wc = len(words)
    total_wc += wc
    
    # Opening (first 150 words)
    opening = ' '.join(words[:150])
    
    # Closing (last 150 words)
    closing = ' '.join(words[-150:])
    
    # Extract dialogue lines (between quotes or after em dashes)
    dialogue = re.findall(r'["""]([^"""]{30,})["""]', text)
    dialogue.sort(key=len, reverse=True)
    top_dialogue = dialogue[:3]
    
    entry = f"""### Chapter {num} ({wc} words)
**Summary:**

**Opening:** {opening}...

**Closing:** ...{closing}

**Key dialogue:"""
    for d in top_dialogue:
        entry += f'\n> "{d}"\n'
    
    entries.append(entry)

# Read premise from global_brief.md if it exists
premise = ""
brief_path = BASE_DIR / "global_brief.md"
if brief_path.exists():
    brief_text = brief_path.read_text()
    premise = brief_text[:500].replace('\n', ' ')

full = f"""# {novel_title}
## Full-Arc Summary for Reader Panel

This document contains chapter summaries, opening/closing passages,
and key dialogue for all {len(chapters)} chapters. Total novel: {total_wc:,} words.

{'PREMISE: ' + premise if premise else ''}

---

"""
full += '\n---\n\n'.join(entries)

out_path.write_text(full)
print(f"Generated arc_summary.md ({total_wc:,} words, {len(chapters)} chapters)")
