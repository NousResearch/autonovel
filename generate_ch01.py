#!/usr/bin/env python3
"""
Génération multi-voix du Chapitre 1 — version chunkée
Découpe chaque personnage en segments < 1400 caractères pour respecter la limite session
"""

import asyncio
import os
import re
from pathlib import Path
from collections import Counter

import gradium

# ─── Configuration ───────────────────────────────────────────────
API_KEY = "gsk_eae066101f50324fc348fd8d7a05a6bd6ebd422a84380a950a07f0be4915796b"
OUTPUT_DIR = Path("/root/autonovel/audio/ch01")
CHAPTER_FILE = Path("/root/autonovel/chapters/ch_01_fr.md")
CHUNK_MAX = 1400  # caractères max par appel TTS

VOICES = {
    "narrateur": {
        "voice_id": "iEu63s1rhn_kegTr",
        "json_config": {"temp": 0.4, "padding_bonus": 0.0, "cfg_coef": 2.0},
        "desc": "Gaspard — narrateur"
    },
    "gabriel": {
        "voice_id": "hx1RAC4Lqd9xyTAr",
        "json_config": {"temp": 0.7, "padding_bonus": 0.0, "cfg_coef": 2.0},
        "desc": "Antoine — Gabriel"
    },
    "marianne": {
        "voice_id": "J8c9KBRYAGGYwjns",
        "json_config": {"temp": 0.6, "padding_bonus": 0.0, "cfg_coef": 2.0},
        "desc": "Margaux — Marianne"
    },
    "roussel": {
        "voice_id": "iEu63s1rhn_kegTr",
        "json_config": {"temp": 0.5, "padding_bonus": 0.5, "cfg_coef": 2.0},
        "desc": "Gaspard (modifié) — Roussel"
    },
}


def decouper_en_chunks(textes: list, max_car: int) -> list:
    """Découpe une liste de textes en chunks de max_car caractères."""
    chunks = []
    current = []
    current_len = 0
    
    for t in textes:
        if current_len + len(t) > max_car and current:
            chunks.append(" ".join(current))
            current = []
            current_len = 0
        current.append(t)
        current_len += len(t)
    
    if current:
        chunks.append(" ".join(current))
    
    return chunks


def parse_chapter(text: str):
    """Découpe le chapitre en segments (personnage, texte)."""
    lines = text.split("\n")
    segments = []
    current_narration = []
    
    for line in lines:
        if line.startswith("— "):
            if current_narration:
                t = " ".join(current_narration).strip()
                if t:
                    segments.append(("narrateur", t))
                current_narration = []
            dialogue = re.sub(r'^—\s*', '', line).strip()
            perso = detecter_personnage(dialogue, segments)
            segments.append((perso, dialogue))
        else:
            if line.startswith("#") or line.startswith("*") or line.startswith("|"):
                if current_narration:
                    t = " ".join(current_narration).strip()
                    if t:
                        segments.append(("narrateur", t))
                    current_narration = []
                continue
            if line.strip():
                current_narration.append(line.strip())
    
    if current_narration:
        t = " ".join(current_narration).strip()
        if t:
            segments.append(("narrateur", t))
    
    return segments


def detecter_personnage(dialogue: str, segments: list) -> str:
    if segments:
        last_text = segments[-1][1].lower()
        if any(x in last_text for x in ["dit gabriel", "dit-il", "demanda gabriel", "reprit gabriel", "demanda-t-il"]):
            return "gabriel"
        if any(x in last_text for x in ["dit marianne", "demanda marianne", "répéta marianne"]):
            return "marianne"
        if any(x in last_text for x in ["dit roussel", "secoua la tête", "le boulanger"]) and "gabriel" not in last_text:
            return "roussel"
        last_char = segments[-1][0]
        if last_char != "narrateur":
            return last_char
    return "gabriel"


def nettoyer(texte: str) -> str:
    texte = re.sub(r'\*(.*?)\*', r'\1', texte)
    texte = re.sub(r'\*\*(.*?)\*\*', r'\1', texte)
    return texte


async def generer_chunks(personnage: str, textes: list, output_dir: Path):
    """Génère un fichier audio par chunk pour un personnage."""
    if not textes:
        return []
    
    config = VOICES.get(personnage, VOICES["narrateur"])
    chunks = decouper_en_chunks(textes, CHUNK_MAX)
    
    fichiers = []
    for i, chunk in enumerate(chunks):
        chunk = nettoyer(chunk)
        if not chunk.strip():
            continue
        
        tag = "" if len(chunks) == 1 else f"_part{i+1:02d}"
        output_file = output_dir / f"ch01_{personnage}{tag}.wav"
        
        print(f"  🎤 {personnage} [#{i+1}/{len(chunks)}] — {len(chunk)} car.")
        
        try:
            client = gradium.client.GradiumClient(api_key=API_KEY)
            result = await client.tts(
                setup={
                    "voice_id": config["voice_id"],
                    "output_format": "wav",
                    "json_config": config["json_config"],
                },
                text=chunk,
            )
            with open(output_file, "wb") as f:
                f.write(result.raw_data)
            duree = len(result.raw_data) / 48000 / 2
            print(f"    ✅ {output_file.name} — {duree:.1f}s, {len(result.raw_data)//1024} KB")
            fichiers.append(str(output_file))
        except Exception as e:
            print(f"    ❌ {e}")
    
    return fichiers


async def main():
    with open(CHAPTER_FILE, "r", encoding="utf-8") as f:
        contenu = f.read()
    
    print(f"📖 Chapitre 1 — {len(contenu)} car.\n")
    
    segments = parse_chapter(contenu)
    stats = Counter(s[0] for s in segments)
    
    perso_textes = {}
    for perso, texte in segments:
        perso_textes.setdefault(perso, []).append(texte)
    
    total_car = sum(len(t) for _, t in segments)
    print("📊 RÉPARTITION\n")
    for perso, count in stats.most_common():
        chars = sum(len(t) for t in perso_textes[perso])
        print(f"  {perso:12s} : {count:2d} seg., {chars:5d} car. ({chars/total_car*100:4.1f}%)")
    print(f"  {'TOTAL':12s} : {len(segments):2d} seg., {total_car:5d} car.\n")
    
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    
    print("🎬 GÉNÉRATION\n")
    for perso in sorted(perso_textes.keys()):
        nom = perso.capitalize()
        config = VOICES.get(perso, VOICES["narrateur"])
        print(f"▶ {nom} — {config['desc']}")
        await generer_chunks(perso, perso_textes[perso], OUTPUT_DIR)
        print()
    
    fichiers = sorted(OUTPUT_DIR.glob("ch01_*.wav"))
    credits_est = sum(f.stat().st_size for f in fichiers) // 48000 * 2
    print(f"✅ {len(fichiers)} fichiers dans {OUTPUT_DIR}")
    print(f"💾 Taille totale: ~{sum(f.stat().st_size for f in fichiers)//1024} KB")
    for f in fichiers:
        print(f"   🟢 {f.name}")


if __name__ == "__main__":
    asyncio.run(main())
