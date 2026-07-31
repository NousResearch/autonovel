#!/usr/bin/env python3
"""Generate chapter header illustrations for 0.92 using Gemini."""
import os, sys
from google import genai

KEY = os.environ.get('GOOGLE_API_KEY', '')
if not KEY:
    # Try reading from the config
    import subprocess
    KEY = subprocess.run(['bash', '-c', 'echo $GOOGLE_API_KEY'], capture_output=True, text=True).stdout.strip()
client = genai.Client(api_key=KEY)
OUT = "/root/autonovel/covers"
os.makedirs(OUT, exist_ok=True)

ILLUSTRATIONS = [
    ("cover", "Book cover for 'Diléviathan — Nous sommes les gardiens' (Tome 1). Dark blue-black background, the number 0.92 in cold white digital font slightly glitching. Below it: 'Diléviathan — Nous sommes les gardiens' in thin sans-serif. A faint silhouette of the La Défense skyline. Neon blue highlights. Surveillance atmosphere. No people. 3:4 ratio. Professional quality."),
    
    ("act1_illusion", "Chapter header illustration: a campaign rally, empty chairs, a microphone stand, blue and red bunting. Abandoned market square at dawn. Political atmosphere. Dark teal and muted red tones. Wide shot. No people."),
    
    ("cathedrale_verre", "Chapter header: a glass skyscraper at La Défense, Paris, reflecting a distorted grey sky. The building looms, cold and smooth. Monochromatic blue-grey tones. Minimalist. From ground level looking up."),
    
    ("dileviathan", "Chapter header: an abstract network of glowing data lines connecting points across a map of France. Like a neural network superimposed on a map. Dark background, cold blue and cyan lights. Surveillance infrastructure aesthetic."),
    
    ("archipel", "Chapter header: a hidden basement filled with computer servers, cables hanging from the ceiling, one monitor glowing with a map of France covered in data points. Warm light from the screen illuminating dust in the air. Underground resistance hideout."),
    
    ("bouton_noir", "Chapter header: close-up of a hand holding a small black box, no visible buttons or seams. Plain dark background, dramatic side lighting. The object looks dense, heavy, mysterious."),
    
    ("act3_choix", "Chapter header: a prison cell with a narrow window, morning light streaming in through bars, casting long shadows on the floor. A notebook on the bed. Hopeful but somber. Muted dawn colors."),
]

for name, prompt in ILLUSTRATIONS:
    print(f"\n=== {name} ===")
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash-image",
            contents=prompt,
            config=genai.types.GenerateContentConfig(
                response_modalities=["IMAGE", "TEXT"]
            )
        )
        
        for part in response.candidates[0].content.parts:
            if hasattr(part, 'inline_data') and part.inline_data:
                fname = f"{OUT}/{name}.png"
                with open(fname, "wb") as f:
                    f.write(part.inline_data.data)
                print(f"  IMAGE: {fname} ({len(part.inline_data.data)} bytes)")
            elif hasattr(part, 'text') and part.text:
                print(f"  TEXT: {part.text[:80]}")
    except Exception as e:
        print(f"  ERROR: {str(e)[:120]}")

print(f"\n✅ Done. {len(ILLUSTRATIONS)} illustrations in {OUT}/")
print(files := os.listdir(OUT))
