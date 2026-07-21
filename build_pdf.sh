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
---

\newpage
HEADER

# Process each chapter
for num in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24; do
    f="ch_0${num}_fr.md"
    
    echo "Ajout ch $num..."
    fpath="chapters/$f"
    if [ ! -f "$fpath" ]; then
        echo "  fichier $fpath non trouve"
        continue
    fi
    
    # Add page break
    printf '\n\n\\newpage\n\n' >> "$BUILD/novel.md"
    
    # Remove [^1] footnote markers and add chapter content
    sed 's/\[^1\]//g' "$fpath" >> "$BUILD/novel.md"
done

# Add footnotes section at end + annexes
{
  printf '\n\n\\newpage\n'
  echo "# Notes de l'auteur"
  echo ""
  for num in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24; do
      f="ch_0${num}_fr.md"
      fpath="chapters/$f"
      if [ ! -f "$fpath" ]; then continue; fi
      note_line=$(sed -n '2,5p' "$fpath" | grep "Note de l'auteur" | head -1 || true)
      if [ -n "$note_line" ]; then
          title=$(head -1 "$fpath" | sed 's/^# //')
          note=$(echo "$note_line" | sed 's/^> //')
          printf "**%s** — %s\n\n" "$title" "$note"
      fi
  done
  printf '\n\\newpage\n'
  cat /root/autonovel/annexes.md
} >> "$BUILD/novel.md"

echo "Markdown: $(wc -c < "$BUILD/novel.md") octets"

# Generate PDF
cd "$BUILD"
echo "Generation PDF..."
pandoc novel.md -o "0.92_Le_Dileviathan.pdf" \
    --pdf-engine=pdflatex \
    --toc \
    -V toc-title:"Table des matieres" \
    -V colorlinks=true \
    2>&1

cp "0.92_Le_Dileviathan.pdf" /root/autonovel/
echo "PDF genere: /root/autonovel/0.92_Le_Dileviathan.pdf"
ls -lh /root/autonovel/0.92_Le_Dileviathan.pdf
