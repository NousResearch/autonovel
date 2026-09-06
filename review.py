#!/usr/bin/env python3
"""
Deep manuscript review via Opus.

Sends the full novel to Claude Opus for dual-persona review:
  1. Literary critic (newspaper book review style)
  2. Professor of fiction (specific, actionable craft suggestions)

Usage:
  python review.py                    # Review, save to edit_logs/
  python review.py --output reviews.md  # Also save human-readable copy
  python review.py --parse            # Parse last review into actionable items
"""
import os
import sys
import json
import re
import argparse
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

from llm_client import chat, default_model
from novel import get_title

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env", override=True)

# The "Professor" (review) step. Assign it a more powerful model -- and even a
# different provider -- than the writer/judge, since deep craft review benefits
# most from the strongest model available:
#   AUTONOVEL_REVIEW_PROVIDER  ollama | openai | openrouter | anthropic (optional)
#   AUTONOVEL_REVIEW_MODEL     model name for that provider
REVIEW_PROVIDER = os.environ.get("AUTONOVEL_REVIEW_PROVIDER") or None
REVIEW_MODEL = os.environ.get("AUTONOVEL_REVIEW_MODEL") or default_model(REVIEW_PROVIDER)

CHAPTERS_DIR = BASE_DIR / "chapters"
LOGS_DIR = BASE_DIR / "edit_logs"

REVIEW_PROMPT = """Read the below novel, "{title}". Review it as (1) a literary
critic writing a fair, newspaper-style verdict, and (2) a professor of fiction
giving specific, actionable craft suggestions. Be honest but fair -- you do NOT
have to invent defects.

Respond with a SINGLE JSON object, no markdown fences and no preamble:
{{
  "stars": <number 0-5, the critic's overall rating; half-steps like 4.5 allowed>,
  "critic_summary": "<2-4 sentence verdict>",
  "items": [
    {{
      "title": "<short name of the issue>",
      "severity": "major" | "moderate" | "minor",
      "type": "compression" | "addition" | "mechanical" | "structural" | "revision",
      "qualified": <true if this is a hedged nitpick rather than a real defect>,
      "chapter": <chapter number this applies to, or null>,
      "suggestion": "<one concrete, actionable revision>"
    }}
  ]
}}

Only list genuine, actionable craft defects in "items", most important first.
If the novel has none worth fixing, return "items": [].

NOVEL:
{manuscript}"""


def call_review(prompt, max_tokens=8000):
    """Call the review model (JSON mode) with the full manuscript."""
    where = f"{REVIEW_PROVIDER}:{REVIEW_MODEL}" if REVIEW_PROVIDER else REVIEW_MODEL
    print(f"Sending to {where} ({len(prompt):,} chars)...", file=sys.stderr)
    return chat(
        prompt,
        model=REVIEW_MODEL,
        provider=REVIEW_PROVIDER,
        max_tokens=max_tokens,
        temperature=0.3,
        json_mode=True,
        timeout=600,
    )


def build_manuscript():
    """Concatenate all chapters into a single text."""
    chapters = sorted(CHAPTERS_DIR.glob("ch_*.md"))
    if not chapters:
        print("ERROR: No chapters found.", file=sys.stderr)
        sys.exit(1)
    
    parts = []
    for ch in chapters:
        parts.append(ch.read_text())
    
    manuscript = "\n\n---\n\n".join(parts)
    wc = len(manuscript.split())
    print(f"Manuscript: {len(chapters)} chapters, {wc:,} words", file=sys.stderr)
    return manuscript


def _extract_json(text):
    """Pull the JSON object out of a model response (tolerates fences/prose)."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r'^```\w*\n?', '', text)
        text = re.sub(r'\n?```$', '', text)
    start = text.find('{')
    if start == -1:
        raise ValueError("No JSON object found in review")
    depth, in_str, esc = 0, False, False
    for i in range(start, len(text)):
        c = text[i]
        if esc:
            esc = False
            continue
        if c == '\\' and in_str:
            esc = True
            continue
        if c == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return json.loads(text[start:i + 1], strict=False)
    return json.loads(text[start:], strict=False)


_VALID_SEVERITY = {"major", "moderate", "minor"}


def parse_review(review_text):
    """Parse a JSON review into the internal structured shape.

    Robust to a model that wraps the JSON in prose or fails to return valid
    JSON -- in that case it degrades to zero items (the human-readable copy is
    still saved) rather than crashing the pipeline.
    """
    try:
        data = _extract_json(review_text)
    except (ValueError, json.JSONDecodeError) as e:
        print(f"WARNING: could not parse review as JSON ({e}); treating as 0 items.",
              file=sys.stderr)
        data = {}

    items = []
    for idx, it in enumerate(data.get("items") or [], 1):
        if not isinstance(it, dict):
            continue
        sev = str(it.get("severity", "moderate")).lower()
        items.append({
            "number": idx,
            "title": (str(it.get("title", "")).strip() or f"Item {idx}"),
            "severity": sev if sev in _VALID_SEVERITY else "moderate",
            "type": str(it.get("type", "revision")).lower(),
            "qualified": bool(it.get("qualified", False)),
            "chapter": it.get("chapter"),
            "suggestion": str(it.get("suggestion", "")).strip()[:500],
            "full_text": json.dumps(it)[:1000],
        })

    stars = data.get("stars")
    try:
        stars = float(stars) if stars is not None else None
    except (TypeError, ValueError):
        stars = None

    return {
        "stars": stars,
        "critic_summary": str(data.get("critic_summary", "")).strip()[:500],
        "professor_items": items,
        "total_items": len(items),
        "major_items": sum(1 for i in items if i["severity"] == "major"),
        "qualified_items": sum(1 for i in items if i["qualified"]),
        "raw_text": review_text,
    }


def should_stop(parsed_review):
    """Determine if the novel is done being revised.
    
    Stopping conditions:
    - Stars >= 4
    - No major unqualified items
    - More than half the items are qualified/hedged
    """
    stars = parsed_review.get("stars", 0) or 0
    total = parsed_review["total_items"]
    major = parsed_review["major_items"]
    qualified = parsed_review["qualified_items"]
    
    if stars >= 4.5 and major == 0:
        return True, "★★★★½ with no major items"
    if stars >= 4 and total > 0 and qualified / total > 0.5:
        return True, f"★{'★' * int(stars)} with {qualified}/{total} items qualified"
    if total <= 2:
        return True, f"Only {total} items found"
    
    return False, f"{major} major items, {total - qualified} unqualified"


def cmd_review(args):
    """Generate a review."""
    title = get_title()
    manuscript = build_manuscript()
    
    prompt = REVIEW_PROMPT.format(title=title, manuscript=manuscript)
    
    review_text = call_review(prompt)
    
    # Save raw review
    LOGS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = LOGS_DIR / f"{timestamp}_review.json"
    
    parsed = parse_review(review_text)
    parsed["timestamp"] = timestamp
    parsed["title"] = title
    parsed["word_count"] = len(manuscript.split())
    
    log_path.write_text(json.dumps(parsed, indent=2, default=str))
    print(f"\nReview saved to {log_path}", file=sys.stderr)
    
    # Save human-readable copy
    if args.output:
        Path(args.output).write_text(review_text)
        print(f"Human-readable copy: {args.output}", file=sys.stderr)
    
    # Print summary
    stop, reason = should_stop(parsed)
    print(f"\n{'='*50}")
    print(f"REVIEW SUMMARY")
    print(f"  Stars: {parsed['stars']}")
    print(f"  Items: {parsed['total_items']} ({parsed['major_items']} major)")
    print(f"  Qualified: {parsed['qualified_items']}/{parsed['total_items']}")
    print(f"  Stop revising? {'YES — ' + reason if stop else 'NO — ' + reason}")
    print(f"{'='*50}")
    
    return parsed


def cmd_parse(args):
    """Parse the most recent review into actionable items."""
    LOGS_DIR.mkdir(exist_ok=True)
    reviews = sorted(LOGS_DIR.glob("*_review.json"), reverse=True)
    if not reviews:
        print("No reviews found. Run: review.py first")
        sys.exit(1)
    
    latest = json.loads(reviews[0].read_text())
    
    print(f"Latest review: {latest.get('timestamp', 'unknown')}")
    print(f"Stars: {latest.get('stars', '?')}")
    print(f"\nACTIONABLE ITEMS ({latest['total_items']}):")
    
    for item in latest.get("professor_items", []):
        qual = " [QUALIFIED]" if item["qualified"] else ""
        print(f"\n  {item['number']}. [{item['severity'].upper()}] [{item['type']}]{qual}")
        print(f"     {item['title']}")
        if item["suggestion"]:
            print(f"     Suggestion: {item['suggestion'][:120]}...")
    
    stop, reason = should_stop(latest)
    print(f"\n{'='*50}")
    print(f"Stop revising? {'YES — ' + reason if stop else 'NO — ' + reason}")
    print(f"{'='*50}")


def main():
    parser = argparse.ArgumentParser(description="Deep manuscript review via Opus")
    parser.add_argument("--output", "-o", default=None, help="Save human-readable review to file")
    parser.add_argument("--parse", action="store_true", help="Parse most recent review")
    
    args = parser.parse_args()

    if args.parse:
        cmd_parse(args)
    else:
        cmd_review(args)


if __name__ == "__main__":
    main()
