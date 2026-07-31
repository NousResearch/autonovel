#!/usr/bin/env python3
"""Generate book cover for Diléviathan — T1 : Nous sommes les gardiens using Gemini / Imagen."""
import os, sys
from google import genai

KEY = (os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY') or '').strip()
print(f"DEBUG: KEY='{KEY[:10]}...' len={len(KEY)} GEMINI_API_KEY={'GEMINI_API_KEY' in os.environ} GOOGLE_API_KEY={'GOOGLE_API_KEY' in os.environ}", file=sys.stderr)

PROMPTS = [
    # Cover 1: Minimalist — the score
    "Book cover for a French political thriller titled '0.92'. Minimalist design. A dark blue-black background. The number 0.92 in cold white digital font, slightly glitching. Below it, smaller: 'LE DILÉVIATHAN'. A faint silhouette of the La Défense skyline in glass and steel. Neon blue highlights. Atmosphere of surveillance, data, control. No people. Cinematic lighting. High contrast. 3:4 aspect ratio. Professional book cover quality.",
    
    # Cover 2: The Cathedral of Glass
    "Book cover for 'Diléviathan — Nous sommes les gardiens' (Tome 1). A skyscraper of mirrored glass at dusk, La Défense, Paris. The building reflects a distorted cityscape. In the glass, the faint ghostly reflection of a man's face. The number 0.92 appears as a glitch in the reflection. Dark blue, cyan, steel grey. Political thriller atmosphere. Surveillance state. 3:4 aspect ratio. Professional book cover.",
    
    # Cover 3: The hand and the screen
    "Book cover. Close-up of a man's hand reaching toward a glowing screen. The screen shows 0.92 in red digital numbers. The hand casts a long shadow. Dark background. Cold blue and red lighting. French political thriller. Dystopian. 'LE DILÉVIATHAN' in small sharp font at bottom. 3:4 aspect ratio. Professional book cover quality.",
    
    # Cover 4: The eyes of the machine
    "Book cover abstract. A city seen through a surveillance camera lens. Multiple overlapping data streams, facial recognition grids, the number 0.92 floats in the center like a verdict. Dark teal and electric blue. Cold, clinical, dystopian. 'LE DILÉVIATHAN' in thin sans-serif font. French political thriller. 3:4 aspect ratio.",
]

COVERS_DIR = "/root/autonovel/covers"
os.makedirs(COVERS_DIR, exist_ok=True)

client = genai.Client(api_key=KEY)

for i, prompt in enumerate(PROMPTS):
    print(f"\n=== Cover {i+1}/{len(PROMPTS)} ===")
    print(f"Prompt: {prompt[:80]}...")
    
    try:
        response = client.models.generate_images(
            model="imagen-4.0-fast-generate-001",
            prompt=prompt,
            config=genai.types.GenerateImagesConfig(
                number_of_images=1,
                aspect_ratio="3:4",
            )
        )
        
        for j, image in enumerate(response.generated_images):
            path = f"{COVERS_DIR}/cover_v{i+1}.png"
            with open(path, "wb") as f:
                f.write(image.image.image_bytes)
            print(f"  ✓ Saved: {path}")
            
    except Exception as e:
        print(f"  ✗ Error: {e}")

print(f"\nDone! Covers saved to {COVERS_DIR}/")
