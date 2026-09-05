#!/usr/bin/env python3
"""
Voice fingerprint: quantitative analysis of prose across all chapters.
Measures the things the voice doc says SHOULD be true and checks if they ARE.

Outputs: voice_fingerprint.json with per-chapter metrics.
"""
import re
import json
import statistics
from pathlib import Path
from collections import Counter

BASE_DIR = Path(__file__).parent
CHAPTERS_DIR = BASE_DIR / "chapters"

# Vocabulary "wells" are the novel-specific semantic fields whose balance this
# tool tracks across chapters. They are NOT hardcoded to any one novel: define
# them per-novel in voice_wells.json (next to this script), e.g.
#
#   {
#     "domain1": {"label": "magic",  "words": ["pitch", "tone", ...]},
#     "domain2": {"label": "trade",  "words": ["bronze", "forge", ...]},
#     "body":    {"label": "body",   "words": ["hand", "eyes", ...]}
#   }
#
# If the file is absent, the two domain wells are empty (their metrics read 0)
# and BODY falls back to the universal physical/sensory set below -- so the
# tool still runs and reports its structural metrics for any novel.

WELL_BODY_DEFAULT = {
    "eye", "eyes", "hand", "hands", "chest", "ribs", "jaw", "teeth",
    "tongue", "mouth", "throat", "shoulder", "shoulders", "back", "spine",
    "bone", "bones", "skin", "palm", "finger", "fingers", "thigh",
    "knee", "feet", "foot", "breath", "breathing", "pulse", "heart",
    "stomach", "gut", "temple", "temples", "skull", "wrist", "arm",
    "neck", "pain", "ache", "pressure", "tremor", "shaking",
    "shake", "shook", "steady", "still", "flinch", "tense", "tight",
    "cold", "warm", "heat", "sweat",
}


def _load_wells():
    """Load per-novel vocabulary wells from voice_wells.json if present."""
    cfg_path = BASE_DIR / "voice_wells.json"
    domain1_label, domain2_label = "domain1", "domain2"
    domain1, domain2 = set(), set()
    body = set(WELL_BODY_DEFAULT)
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text())
            d1 = cfg.get("domain1", {})
            d2 = cfg.get("domain2", {})
            bd = cfg.get("body", {})
            domain1 = {w.lower() for w in d1.get("words", [])}
            domain2 = {w.lower() for w in d2.get("words", [])}
            domain1_label = d1.get("label", domain1_label)
            domain2_label = d2.get("label", domain2_label)
            if bd.get("words"):
                body = {w.lower() for w in bd["words"]}
        except (json.JSONDecodeError, AttributeError) as e:
            print(f"WARNING: could not parse voice_wells.json ({e}); using defaults")
    return domain1, domain2, body, domain1_label, domain2_label


WELL_DOMAIN1, WELL_DOMAIN2, WELL_BODY, WELL_D1_LABEL, WELL_D2_LABEL = _load_wells()

# Abstract vs concrete noun indicators
ABSTRACT_INDICATORS = {
    "sense", "feeling", "notion", "concept", "idea", "quality",
    "nature", "essence", "aspect", "element", "factor", "presence",
    "absence", "weight", "gravity", "meaning", "significance",
    "implication", "possibility", "certainty", "uncertainty",
    "awareness", "consciousness", "realization", "understanding",
}

def analyze_chapter(path):
    text = path.read_text()
    words = text.split()
    word_count = len(words)
    lower_words = [w.lower().strip(".,;:!?\"'()—-–") for w in words]
    
    # Sentence analysis
    sentences = re.split(r'[.!?]+', text)
    sentences = [s.strip() for s in sentences if len(s.strip().split()) > 2]
    sent_lengths = [len(s.split()) for s in sentences]
    
    # Paragraph analysis
    paragraphs = [p.strip() for p in text.split('\n\n') if p.strip() and not p.strip().startswith('#') and p.strip() != '---']
    para_lengths = [len(p.split()) for p in paragraphs]
    
    # Vocabulary well counts
    domain1_count = sum(1 for w in lower_words if w in WELL_DOMAIN1)
    domain2_count = sum(1 for w in lower_words if w in WELL_DOMAIN2)
    body_count = sum(1 for w in lower_words if w in WELL_BODY)
    total_well = domain1_count + domain2_count + body_count or 1
    
    # Abstract noun density
    abstract_count = sum(1 for w in lower_words if w in ABSTRACT_INDICATORS)
    
    # Dialogue analysis
    dialogue_matches = re.findall(r'["""][^"""]*["""]|[\'"][^\'"]*[\'"]', text)
    # Better: count lines with speech marks
    dialogue_words = sum(len(m.split()) for m in dialogue_matches)
    dialogue_ratio = dialogue_words / word_count if word_count > 0 else 0
    
    # Em-dash count
    em_dashes = text.count('—') + text.count('--')
    em_per_1k = (em_dashes / word_count) * 1000 if word_count > 0 else 0
    
    # Section breaks
    section_breaks = text.count('\n---\n') + text.count('\n\n---\n\n')
    
    # Sentence starters (check for repetitive He/She/The)
    starters = []
    for s in sentences:
        first = s.strip().split()[0] if s.strip().split() else ""
        starters.append(first)
    starter_counts = Counter(starters)
    he_starts = starter_counts.get("He", 0) + starter_counts.get("he", 0)
    he_start_pct = he_starts / len(sentences) * 100 if sentences else 0
    
    # "the way" simile count
    the_way_count = len(re.findall(r'\bthe way\b', text, re.IGNORECASE))
    
    # Fragment count (sentences under 5 words)
    fragments = sum(1 for l in sent_lengths if l < 5)
    long_sents = sum(1 for l in sent_lengths if l > 30)
    
    # Metaphor/simile density (rough: count "like" and "as" comparisons)
    like_count = len(re.findall(r'\blike\s+(?:a|an|the)\b', text))
    as_count = len(re.findall(r'\bas\s+(?:a|an|the|if|though)\b', text))
    
    return {
        "word_count": word_count,
        "sentence_count": len(sentences),
        "paragraph_count": len(paragraphs),
        "avg_sentence_length": round(statistics.mean(sent_lengths), 1) if sent_lengths else 0,
        "sentence_length_std": round(statistics.stdev(sent_lengths), 1) if len(sent_lengths) > 1 else 0,
        "sentence_length_cv": round(statistics.stdev(sent_lengths) / statistics.mean(sent_lengths), 3) if sent_lengths and statistics.mean(sent_lengths) > 0 else 0,
        "min_sentence": min(sent_lengths) if sent_lengths else 0,
        "max_sentence": max(sent_lengths) if sent_lengths else 0,
        "fragments_pct": round(fragments / len(sentences) * 100, 1) if sentences else 0,
        "long_sentences_pct": round(long_sents / len(sentences) * 100, 1) if sentences else 0,
        "avg_paragraph_length": round(statistics.mean(para_lengths), 1) if para_lengths else 0,
        "paragraph_length_std": round(statistics.stdev(para_lengths), 1) if len(para_lengths) > 1 else 0,
        "well_domain1_pct": round(domain1_count / total_well * 100, 1),
        "well_domain2_pct": round(domain2_count / total_well * 100, 1),
        "well_body_pct": round(body_count / total_well * 100, 1),
        "well_total_per_1k": round(total_well / word_count * 1000, 1) if word_count > 0 else 0,
        "abstract_per_1k": round(abstract_count / word_count * 1000, 1) if word_count > 0 else 0,
        "dialogue_ratio": round(dialogue_ratio, 3),
        "em_dash_per_1k": round(em_per_1k, 1),
        "section_breaks": section_breaks,
        "he_start_pct": round(he_start_pct, 1),
        "the_way_count": the_way_count,
        "simile_density": round((like_count + as_count) / (word_count / 1000), 1) if word_count > 0 else 0,
    }

def chapter_numbers():
    """Sorted chapter numbers that exist on disk (any novel length)."""
    nums = []
    for p in CHAPTERS_DIR.glob("ch_*.md"):
        m = re.match(r"ch_(\d+)\.md$", p.name)
        if m:
            nums.append(int(m.group(1)))
    return sorted(nums)


def main():
    results = {}
    chapters = chapter_numbers()
    for ch in chapters:
        path = CHAPTERS_DIR / f"ch_{ch:02d}.md"
        if path.exists():
            results[f"ch_{ch:02d}"] = analyze_chapter(path)

    if not results:
        print("No chapters found in", CHAPTERS_DIR)
        return

    # Compute novel-wide averages
    all_vals = list(results.values())
    avg = {}
    for key in all_vals[0]:
        vals = [r[key] for r in all_vals]
        avg[key] = round(statistics.mean(vals), 2)
    results["novel_average"] = avg
    
    # Find outliers (>1.5 std from mean)
    outliers = {}
    for key in all_vals[0]:
        vals = [r[key] for r in all_vals]
        if len(vals) > 2:
            m = statistics.mean(vals)
            s = statistics.stdev(vals)
            if s > 0:
                for ch_key, r in results.items():
                    if ch_key == "novel_average":
                        continue
                    z = (r[key] - m) / s
                    if abs(z) > 1.5:
                        if ch_key not in outliers:
                            outliers[ch_key] = []
                        direction = "HIGH" if z > 0 else "LOW"
                        outliers[ch_key].append(f"{key}: {r[key]} ({direction}, z={z:.1f})")
    
    # Print summary
    d1 = f"{WELL_D1_LABEL[:4]}%"
    d2 = f"{WELL_D2_LABEL[:4]}%"
    print("VOICE FINGERPRINT")
    print("=" * 70)
    print(f"{'Ch':<8} {'Words':<7} {'AvgSnt':<7} {'CV':<6} {'Frag%':<7} {'Long%':<7} {'Dial%':<7} {d1:<6} {d2:<6} {'Bod%':<6} {'AbsPK':<6} {'HeStrt':<7}")
    for ch in chapters:
        key = f"ch_{ch:02d}"
        r = results[key]
        print(f"  {ch:<6} {r['word_count']:<7} {r['avg_sentence_length']:<7} {r['sentence_length_cv']:<6} {r['fragments_pct']:<7} {r['long_sentences_pct']:<7} {r['dialogue_ratio']:<7} {r['well_domain1_pct']:<6} {r['well_domain2_pct']:<6} {r['well_body_pct']:<6} {r['abstract_per_1k']:<6} {r['he_start_pct']:<7}")

    r = results["novel_average"]
    print(f"  {'AVG':<6} {r['word_count']:<7} {r['avg_sentence_length']:<7} {r['sentence_length_cv']:<6} {r['fragments_pct']:<7} {r['long_sentences_pct']:<7} {r['dialogue_ratio']:<7} {r['well_domain1_pct']:<6} {r['well_domain2_pct']:<6} {r['well_body_pct']:<6} {r['abstract_per_1k']:<6} {r['he_start_pct']:<7}")
    
    print(f"\n\nOUTLIERS (>1.5σ from mean):")
    for ch_key in sorted(outliers.keys()):
        print(f"  {ch_key}:")
        for o in outliers[ch_key]:
            print(f"    {o}")
    
    # Save full results
    out_path = BASE_DIR / "edit_logs" / "voice_fingerprint.json"
    with open(out_path, "w") as f:
        json.dump({"chapters": results, "outliers": outliers}, f, indent=2)
    print(f"\nSaved to {out_path}")

if __name__ == "__main__":
    main()
