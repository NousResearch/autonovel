#!/usr/bin/env python3
"""Génère le narrateur Ch1 avec découpage par phrase pour éviter toute limite."""

import asyncio, re
from pathlib import Path
import gradium

API_KEY = "gsk_eae066101f50324fc348fd8d7a05a6bd6ebd422a84380a950a07f0be4915796b"
CHAPTER_FILE = Path("/root/autonovel/chapters/ch_01_fr.md")
OUTPUT_DIR = Path("/root/autonovel/audio/ch01")
MAX_CAR = 1200  # safe margin

VOICE = {"voice_id": "iEu63s1rhn_kegTr", "json_config": {"temp": 0.4, "padding_bonus": 0.0, "cfg_coef": 2.0}}

def parse_chapter(text):
    lines = text.split("\n")
    narr_paragraphs = []
    current = []
    for line in lines:
        if line.startswith("— "):
            if current:
                p = " ".join(current).strip()
                if p: narr_paragraphs.append(p)
                current = []
            continue
        if line.startswith("#") or line.startswith("|"):
            if current:
                p = " ".join(current).strip()
                if p: narr_paragraphs.append(p)
                current = []
            continue
        if line.strip():
            current.append(line.strip())
    if current:
        p = " ".join(current).strip()
        if p: narr_paragraphs.append(p)
    return narr_paragraphs

def split_sentences(text):
    """Découpe un texte en phrases, en respectant les abréviations."""
    # On split sur . ? ! suivis d'une majuscule ou d'un saut
    parts = re.split(r'(?<=[.?!])\s+(?=[A-Z"\'(«\-])', text)
    return [p.strip() for p in parts if p.strip()]

def split_paragraphs_into_chunks(paragraphs, max_car):
    """Découpe les paragraphes en chunks, avec split de phrases si nécessaire."""
    chunks = []
    current = []
    current_len = 0
    
    for para in paragraphs:
        if current_len + len(para) <= max_car:
            current.append(para)
            current_len += len(para)
        else:
            if current:
                chunks.append(" ".join(current))
            # Le paragraphe seul est trop long → split par phrases
            if len(para) > max_car:
                sentences = split_sentences(para)
                sub_chunk = []
                sub_len = 0
                for sent in sentences:
                    if sub_len + len(sent) > max_car and sub_chunk:
                        chunks.append(" ".join(sub_chunk))
                        sub_chunk, sub_len = [], 0
                    sub_chunk.append(sent)
                    sub_len += len(sent)
                if sub_chunk:
                    chunks.append(" ".join(sub_chunk))
                current, current_len = [], 0
            else:
                current, current_len = [para], len(para)
    
    if current:
        chunks.append(" ".join(current))
    
    return chunks

def nettoyer(t):
    return re.sub(r'[\*\_]', '', t)

async def main():
    with open(CHAPTER_FILE) as f:
        content = f.read()
    
    paragraphs = parse_chapter(content)
    chunks = split_paragraphs_into_chunks(paragraphs, MAX_CAR)
    
    print(f"📊 {len(paragraphs)} paragraphes → {len(chunks)} chunks (max {MAX_CAR} car.)\n")
    
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    client = gradium.client.GradiumClient(api_key=API_KEY)
    credits = 0
    
    for i, chunk in enumerate(chunks):
        chunk = nettoyer(chunk)
        output_file = OUTPUT_DIR / f"ch01_narrateur_part{i+1:02d}.wav"
        
        print(f"[{i+1:02d}/{len(chunks)}] {len(chunk):4d} car.", end=" ", flush=True)
        
        try:
            result = await client.tts(setup=VOICE, text=chunk)
            with open(output_file, "wb") as f:
                f.write(result.raw_data)
            dur = len(result.raw_data) / 48000 / 2
            credits += len(chunk)
            print(f"✅ {dur:.0f}s, {len(result.raw_data)//1024} KB")
        except Exception as e:
            print(f"❌ {e}")
    
    print(f"\n✅ {len(chunks)} fichiers — ~{credits} crédits utilisés")
    
    # Vérifier les fichiers existants et lister
    existing = sorted(OUTPUT_DIR.glob("ch01_narrateur_part*.wav"))
    print(f"\n📁 Fichiers narrateur disponibles :")
    for f in existing:
        kb = f.stat().st_size // 1024
        print(f"   🟢 {f.name} ({kb} KB)")

asyncio.run(main())
