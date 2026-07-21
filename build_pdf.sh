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
figureTitle: " "
figCapLocation: ""
---

HEADER

# Cover page
echo '![Cover](/root/autonovel/covers/cover.png){ width=100% }' >> "$BUILD/novel.md"
echo '' >> "$BUILD/novel.md"
echo '\newpage' >> "$BUILD/novel.md"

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
    echo '' >> "$BUILD/novel.md"
    echo '\newpage' >> "$BUILD/novel.md"
    echo '' >> "$BUILD/novel.md"
    
    # Add act illustration and title before first chapter of each act
    case "$num" in
        1)  echo "# ACTE I : L'ILLUSION" >> "$BUILD/novel.md"
            echo '' >> "$BUILD/novel.md"
            echo '![Acte I](/root/autonovel/covers/act1_illusion.png){ width=70% }' >> "$BUILD/novel.md"
            echo '' >> "$BUILD/novel.md" ;;\
        7)  echo '# ACTE II, 1RE PARTIE : LES FISSURES' >> "$BUILD/novel.md"
            echo '' >> "$BUILD/novel.md"
            echo '![Acte II-1](/root/autonovel/covers/cathedrale_verre.png){ width=70% }' >> "$BUILD/novel.md"
            echo '' >> "$BUILD/novel.md" ;;\
        13) echo "# ACTE II, 2E PARTIE : L'ÉCRASEMENT" >> "$BUILD/novel.md"
            echo '' >> "$BUILD/novel.md"
            echo '![Acte II-2](/root/autonovel/covers/dileviathan.png){ width=70% }' >> "$BUILD/novel.md"
            echo '' >> "$BUILD/novel.md" ;;\
        19) echo '# ACTE III : LE CHOIX' >> "$BUILD/novel.md"
            echo '' >> "$BUILD/novel.md"
            echo '![Acte III](/root/autonovel/covers/bouton_noir.png){ width=70% }' >> "$BUILD/novel.md"
            echo '' >> "$BUILD/novel.md" ;;\
    esac
    
    # Make footnote references unique per chapter (Ch4 -> [^4-1], Ch5 -> [^5-1], etc.)
    sed "s/\[^1\]/[^${num}-1]/g; s/\[^1\]:/[^${num}-1]:/g" "$fpath" >> "$BUILD/novel.md"
done

# Add annexes
{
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
