#!/bin/bash
# Batch rewrite all 24 chapters
cd /root/autonovel
for ch in $(seq 1 24); do
    echo "=== Ch $ch ==="
    NO_PROXY="api.deepseek.com" uv run python3 gen_revision.py "$ch" "briefs/ch$(printf '%02d' $ch)_cuts.md" 2>&1 | tail -3
    sleep 2
done
echo "=== ALL REWRITES DONE ==="