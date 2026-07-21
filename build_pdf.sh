#!/bin/bash
set -e
cd /root/autonovel
BUILD="/tmp/novel_build"
rm -rf "$BUILD"
mkdir -p "$BUILD"

# Build markdown header
cat > "$BUILD/novel.md" << 'HEADER'
---
title: "0.92"
subtitle: "Le Diléviathan"
author: "Christophe Wiest"
date: "Juillet 2026"
geometry: margin=2.5cm
fontsize: 11pt
toc: true
toc-depth: 1
numbersections: true
---

\newpage
HEADER

# Process each chapter
for num in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24; do
    if [ "$num" -lt 10 ]; then
        f="ch_0${num}_fr.md"
    else
        f="ch_0${num}_fr.md"
    fi
    
    echo "Ajout ch $num..."
    fpath="chapters/$f"
    if [ ! -f "$fpath" ]; then
        echo "  fichier $fpath non trouve"
        continue
    fi
    
    title=$(head -1 "$fpath" | sed 's/^# //')
    
    # Check for author note in lines 2-5
    note_line=$(sed -n '2,5p' "$fpath" | grep "Note de l'auteur" | head -1 || true)
    
    # Add page break
    printf "\n\\\\newpage\n\n" >> "$BUILD/novel.md"
    
    if [ -n "$note_line" ]; then
        printf "# %s\n\n" "$title" >> "$BUILD/novel.md"
        # Skip title line and note lines, write the rest
        sed '1,/^---/d' "$fpath" 2>/dev/null | tail -n +2 >> "$BUILD/novel.md"
        # Actually simpler: skip line 1, remove note lines
        tail -n +2 "$fpath" | grep -v "^> \*\*Note" >> "$BUILD/novel.md"
    else
        tail -n +2 "$fpath" >> "$BUILD/novel.md"
    fi
done

# Add footnotes section at end
printf "\n\\\\newpage\n# Notes de l\\\\''auteur\n\n" >> "$BUILD/novel.md"

for num in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24; do
    if [ "$num" -lt 10 ]; then
        f="ch_0${num}_fr.md"
    else
        f="ch_0${num}_fr.md"
    fi
    fpath="chapters/$f"
    if [ ! -f "$fpath" ]; then continue; fi
    
    note_line=$(sed -n '2,5p' "$fpath" | grep "Note de l'auteur" | head -1 || true)
    if [ -n "$note_line" ]; then
        title=$(head -1 "$fpath" | sed 's/^# //')
        note=$(echo "$note_line" | sed 's/^> //')
        printf "**%s** — %s\n\n" "$title" "$note" >> "$BUILD/novel.md"
    fi
done

echo "Markdown: $(wc -c < "$BUILD/novel.md") octets"

# Generate PDF
cd "$BUILD"
echo "Generation PDF..."
pandoc novel.md -o "0.92_Le_Dileviathan.pdf" \
    --pdf-engine=lualatex \
    --toc \
    -V toc-title:"Table des matieres" \
    -V colorlinks=true \
    2>&1

cp "0.92_Le_Dileviathan.pdf" /root/autonovel/
echo "PDF genere: /root/autonovel/0.92_Le_Dileviathan.pdf"
ls -lh /root/autonovel/0.92_Le_Dileviathan.pdf