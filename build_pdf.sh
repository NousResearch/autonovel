#!/bin/bash
set -e
cd /root/autonovel
BUILD="/tmp/novel_build"
rm -rf "$BUILD"
mkdir -p "$BUILD"

# Build markdown header
cat > "$BUILD/novel.md" << 'HEADER'
---
author: "Christophe Wiest"
date: "Juillet 2026"
geometry: margin=2.5cm
fontsize: 11pt
mainfont: "DejaVu Serif"
sansfont: "DejaVu Sans"
monofont: "DejaVu Sans Mono"
toc-depth: 1
figureTitle: " "
figCapLocation: ""
header-includes:
  - \usepackage{graphicx}
  - \usepackage{fancyhdr}
  - \pagestyle{fancy}
  - \fancyhead[L]{}
  - \fancyhead[R]{}
  - \fancyfoot[C]{\thepage}
---

HEADER

# Cover page
echo '\begin{titlepage}' >> "$BUILD/novel.md"
echo '\begin{center}' >> "$BUILD/novel.md"
echo '\includegraphics[width=\textwidth,height=\textheight,keepaspectratio]{/root/autonovel/covers/cover.png}' >> "$BUILD/novel.md"
echo '\end{center}' >> "$BUILD/novel.md"
echo '\end{titlepage}' >> "$BUILD/novel.md"

# Table of contents
echo '\tableofcontents' >> "$BUILD/novel.md"
echo '\newpage' >> "$BUILD/novel.md"

# Partie I - title only, no illustration
echo "# Partie I : Le Miroir" >> "$BUILD/novel.md"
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
    
    # Add part titles before first chapter of each part
    case "$num" in
        6)  echo '# Partie II : L'\''Archipel' >> "$BUILD/novel.md"
            echo '' >> "$BUILD/novel.md"
            echo '\newpage' >> "$BUILD/novel.md" ;;\
        13) echo '# Partie III : Les Graines' >> "$BUILD/novel.md"
            echo '' >> "$BUILD/novel.md"
            echo '\newpage' >> "$BUILD/novel.md" ;;\
        20) echo '# Partie IV : La Cathédrale' >> "$BUILD/novel.md"
            echo '' >> "$BUILD/novel.md"
            echo '\newpage' >> "$BUILD/novel.md" ;;\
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
    --from markdown+raw_tex \
    -V toc-title:"Table des matieres" \
    -V colorlinks=true \
    2>&1

cp "0.92_Le_Dileviathan.pdf" /root/autonovel/
echo "PDF genere: /root/autonovel/0.92_Le_Dileviathan.pdf"
ls -lh /root/autonovel/0.92_Le_Dileviathan.pdf
