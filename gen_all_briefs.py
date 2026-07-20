#!/usr/bin/env python3
"""Generate revision briefs for all chapters that don't have one yet."""
import os, subprocess

BASE = "/root/autonovel"

done = {4, 7, 12}

for ch in range(1, 25):
    ch_str = f"ch{ch:02d}"
    brief_path = f"{BASE}/briefs/{ch_str}_cuts.md"
    
    if ch in done:
        print(f"  Ch {ch}: done, skip")
        continue
    if os.path.exists(brief_path):
        print(f"  Ch {ch}: exists, skip")
        continue
    
    print(f"  Ch {ch}: generating...")
    r = subprocess.run(
        ["uv", "run", "python3", "gen_brief.py", "--cuts", str(ch)],
        capture_output=True, text=True, cwd=BASE
    )
    if r.returncode == 0:
        print(f"    OK")
    else:
        err = r.stderr.strip()[-200:] if r.stderr else "no stderr"
        print(f"    ERROR: {err}")
PYEOF